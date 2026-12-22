"""7.25: discovery-only catalog and shared cost gate for generation routes.
Listing a model is not proof of entitlement, quota, or billing plan.
Unknown prices never qualify for a restricted cost mode.
"""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
import hashlib
import os
import re
import time
import threading
import requests

AS_OF = '2026-12-21'
# Exact published model families. Unknown suffixes/previews are not assumed free.
GEMINI_DUAL = frozenset('gemini-4-hydrogen gemini-3.8-flash gemini-3.6-flash gemini-3.5-flash-lite gemini-3.1-flash-lite gemini-3-flash-preview gemini-2.5-flash-lite'.split())
GEMINI_PAID = frozenset('gemini-4-carbon gemini-4-argon gemini-4-neon gemini-3.1-pro-preview gemini-3.1-pro-preview-customtools'.split())
# Optional user-classified additions. Discovery, project consent and version cap still apply.
def _extra_models(var):
    from config import studio_gemini_allowed, GEMINI_EXCLUDE_RE
    return frozenset(x for x in re.split(r"[,\s]+", os.getenv(var,"").lower())
                     if re.fullmatch(r"gemini-[a-z0-9._-]{1,95}",x)
                     and studio_gemini_allowed(x,google_only=True)
                     and not re.search(GEMINI_EXCLUDE_RE,x))
GEMINI_PAID |= _extra_models("REVIEW_EXTRA_PAID_MODELS") - GEMINI_DUAL
GEMINI_DUAL |= _extra_models("REVIEW_EXTRA_DUAL_MODELS") - GEMINI_PAID
LABELS = {'dual': 'Free Tier / Paid Tier', 'free': 'Miễn phí', 'paid': 'Trả phí', 'local': 'Chạy trên PC', 'unknown': 'Chưa rõ giá'}
MODES = {'free': 'Miễn phí', 'paid': 'Trả phí', 'all': 'Tất cả'}
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta'
OPENAI_URL = 'https://api.openai.com/v1'
_cache = {}
_lock = threading.Lock()
# Unlike pricing, this is a known shutdown, not just a deprecation notice.
_RETIRED_GOOGLE = re.compile(r'^gemini-2\.5-(?:pro|flash)(?!-lite)(?:$|-)')
_RETIRED_OPENAI = re.compile(r'^gpt-5(?:-(?:mini|nano|pro))?(?:-20\d{2}-\d{2}-\d{2})?$|^gpt-5\.[123]-chat-latest$')
_SPECIAL = re.compile(r'(?:^|[/_-])(?:embed(?:ding|dings)?|rerank|moderation|tts|stt|whisper|transcribe|transcription|realtime|live|image|imagen|video-gen|audio-gen|guard|safety|cyber|healthcare|rosalind|decider|decisions|toolcall|computer-use|deep-research)(?:$|[/_.:-])', re.I)


def default_mode(kind):
    return {'gemini':'free','openrouter':'free','groq':'free','nvidia_nim':'free','siliconflow':'free','deepseek':'paid','openai':'paid'}.get(kind, 'all')


def kind_of(provider, base):
    if provider in ('gemini','openai'):
        return provider
    host = urlsplit(base or '').hostname or ''
    return {'openrouter.ai':'openrouter','api.groq.com':'groq','api.mistral.ai':'mistral','api.deepseek.com':'deepseek','integrate.api.nvidia.com':'nvidia_nim','api.siliconflow.cn':'siliconflow','api.siliconflow.com':'siliconflow'}.get(host, 'local' if host in ('localhost','127.0.0.1','::1') else 'custom')


def allowed(mode, price):
    return mode == 'all' or (mode == 'free' and price in ('dual','free','local')) or (mode == 'paid' and price in ('dual','paid'))


def google_price(name):
    if name in GEMINI_DUAL:
        return 'dual'
    if name in GEMINI_PAID:
        return 'paid'
    if re.fullmatch(r'gemma-4-(?:[a-z0-9]+-)*[a-z0-9]+', name):
        return 'free'
    return 'unknown'


def price_from_metadata(pricing):
    """No :free suffix shortcuts or absent-price assumptions."""
    if not isinstance(pricing, dict) or not {'prompt','completion'} <= pricing.keys():
        return 'unknown'
    vals = []
    try:
        for key,value in pricing.items():
            # Discounts are not charges. Ignore display-only currency metadata.
            if key in ('discount','currency'):
                continue
            d = Decimal(str(value))
            if not d.is_finite() or d < 0:
                return 'unknown'
            vals.append(d)
        return 'paid' if any(v > 0 for v in vals) else 'free'
    except (InvalidOperation, ValueError, TypeError):
        return 'unknown'


def _row(name, price, vision=None, created=0, status='listed'):
    try:
        created = max(0, int(created or 0))
    except (ValueError, TypeError, OverflowError):
        created = 0
    return dict(id=name, price=price, label=LABELS[price], vision=vision, created=created, status=status)


def _inactive(entry):
    return entry.get("active") is False or str(entry.get("status") or entry.get("state") or "").lower() in ("shutdown", "retired", "disabled", "inactive", "deleted")


def _google_rows(data):
    from config import GEMINI_EXCLUDE_RE, studio_gemini_allowed
    for entry in data.get('models', []):
        if _inactive(entry): continue
        name = str(entry.get('name','')).removeprefix('models/')
        if not re.fullmatch(r'(?:gemini|gemma)-[a-z0-9._-]{1,95}', name):
            continue
        if 'generateContent' not in (entry.get('supportedGenerationMethods') or []):
            continue
        if not studio_gemini_allowed(name, google_only=True, review=True) or re.search(GEMINI_EXCLUDE_RE, name) or _RETIRED_GOOGLE.match(name):
            continue
        # Gemini text-generation multimodal families; Gemma variants need a live vision check.
        yield _row(name, google_price(name), True if name.startswith('gemini-') else None,
                   status='restricted_legacy' if name.startswith('gemini-2.5-flash-lite') else 'listed')


def _other_rows(kind, data):
    from config import openai_model_eligible, studio_gemini_allowed
    for entry in data.get('data', []):
        if _inactive(entry): continue
        name = str(entry.get('id',''))
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/@-]{0,199}', name) or _SPECIAL.search(name) or not studio_gemini_allowed(name, review=True):
            continue
        if kind == 'openai':
            # This Studio uses Chat Completions, not Responses-only pro/specialized routes.
            if _RETIRED_OPENAI.match(name) or not (openai_model_eligible(name) or name == 'chat-latest'):
                continue
            vision = False if re.fullmatch(r'gpt-4(?:-\d{4}|-32k(?:-\d{4})?)?', name) else True if re.match(r'^gpt-(?:4o|4\.1|[5-9])',name) else None
            yield _row(name, 'paid', vision, entry.get('created'),
                       'deprecated' if re.match(r'^gpt-(?:4(?:[.o-]|$)|5\.1(?:-|$)|5\.4-nano)',name) else 'listed')
            continue
        arch = entry.get('architecture') or {}
        inputs = arch.get('input_modalities') or entry.get('input_modalities')
        outputs = arch.get('output_modalities') or entry.get('output_modalities')
        if inputs is not None and 'text' not in inputs or outputs is not None and 'text' not in outputs:
            continue
        if kind == 'openrouter':
            if not inputs or not outputs or ':batch' in name or name in ('openrouter/auto','openrouter/free'):
                continue
        vision = ('image' in inputs) if inputs is not None else None
        price = 'local' if kind == 'local' else price_from_metadata(entry.get('pricing'))
        yield _row(name, price, vision, entry.get('created'))


def _rank(kind, row):
    from config import gemini_model_sort_key, openai_model_sort_key
    if kind == 'gemini':
        return gemini_model_sort_key(row['id'])
    if kind == 'openai':
        return (row['id']=='chat-latest', -row['created'], openai_model_sort_key(row['id']))
    return (-row['created'], row['id'])


def catalog(provider, base, key, *, refresh=False):
    kind = kind_of(provider, base)
    if kind == 'gemini':
        endpoint = GEMINI_URL+'/models'
        headers = {'x-goog-api-key':key}
    else:
        endpoint = (base or OPENAI_URL).rstrip('/')+'/models'
        headers = {'Authorization':'Bearer '+key} if key else {}
    identity = (endpoint, hashlib.sha256(str(key or '').encode()).digest())
    with _lock:
        prior = _cache.get(identity)
        if refresh: _cache.pop(identity, None)
        if not refresh and prior and time.monotonic() < prior[0]:
            return [dict(r) for r in prior[1]]
    rows = {}
    if kind == 'gemini':
        params={'pageSize':1000}; seen=set()
        for _ in range(30):
            response=requests.get(endpoint,headers=headers,params=dict(params),timeout=(3,8),allow_redirects=False)
            response.raise_for_status(); data=response.json()
            rows.update((r['id'],r) for r in _google_rows(data))
            token=data.get('nextPageToken')
            if not token: break
            if token in seen: raise ValueError('Danh sách Gemini trả trùng trang.')
            seen.add(token); params['pageToken']=token
        else: raise ValueError('Danh sách Gemini vượt giới hạn trang; không dùng danh sách thiếu.')
    else:
        # OpenRouter /models returns the full catalog; OpenAI also returns a list.
        params={'output_modalities':'text'} if kind=='openrouter' else None
        response=requests.get(endpoint,headers=headers,params=params,timeout=(4,12))
        response.raise_for_status()
        rows.update((r['id'],r) for r in _other_rows(kind,response.json()))
    ordered=sorted(rows.values(),key=lambda r:_rank(kind,r))
    with _lock:
        _cache[identity]=(time.monotonic()+300,ordered)
    return [dict(r) for r in ordered]


from contextvars import ContextVar
list_failure768 = ContextVar("model_list_failure",default="")


def per_key(provider, base, keys, *, refresh=False):
    """Only successful fresh/TTL-valid list results; never guess IDs after network failure."""
    out={}; failures=0
    list_failure768.set("")
    for key in dict.fromkeys(keys):
        try: out[key]=catalog(provider,base,key,refresh=refresh)
        except (requests.RequestException,ValueError,TypeError,KeyError,AttributeError) as exc:
            failures+=1
            status=getattr(getattr(exc,"response",None),"status_code",None)
            note={400:"Kiểm tra khóa và dự án",401:"Khóa chưa hợp lệ",403:"Kiểm tra quyền truy cập",
                  429:"Kiểm tra hạn mức dự án",503:"Dịch vụ đang bận"}.get(status,"Kiểm tra mạng hoặc phản hồi API")
            list_failure768.set("Danh sách model · "+(f"HTTP {status} · " if status else "")+note)
    return out,failures


def combined(provider, base, pools):
    all_rows={}
    from config import studio_gemini_allowed
    for rows in pools.values():
        for r in rows:
            if not studio_gemini_allowed(r['id'], google_only=provider == 'gemini', review=True):
                continue
            if r['id'] not in all_rows:
                all_rows[r['id']]=dict(r, listed_keys=0)
            old=all_rows[r['id']]
            old['listed_keys']+=1
            if old['price']!=r['price']:
                old.update(price='unknown',label=LABELS['unknown'])
    return sorted(all_rows.values(),key=lambda r:_rank(kind_of(provider,base),r))


def discovery(cfg, *, refresh=True):
    from config import split_api_keys
    keys=split_api_keys(cfg.api_key) or ['']
    pools,failures=per_key(cfg.provider,cfg.base_url,keys,refresh=refresh)
    if not pools:
        raise ValueError('Không nạp được danh sách API. Kiểm tra kết nối và khóa; chưa thử gọi model.')
    rows=combined(cfg.provider,cfg.base_url,pools)
    selected=[r for r in rows if allowed(cfg.billing_mode,r['price'])]
    return dict(models=rows,items=([['auto','Auto · mới nhất trước, giữ model chạy tốt']] if selected else [])+[[r['id'],r['id']+' · '+r['label']] for r in selected],
        mode=cfg.billing_mode, as_of=AS_OF, failures=failures, keys=len(keys),
        counts={m:sum(allowed(m,r['price']) for r in rows) for m in MODES},
        message=f'API liệt kê {len(rows)} model; {len(selected)} phù hợp nhóm {MODES[cfg.billing_mode]}. {failures} khóa chưa nạp được. Chưa xác minh quota/quyền gọi.')


def routes(cfg, requested, stage, auto_fallback, prioritize):
    from config import split_api_keys
    mode=cfg.billing_mode
    vision=bool(re.search(r'đọc (?:lại cảnh|hình|ảnh)|quét hardsub',stage,re.I))
    kind=kind_of(cfg.provider,cfg.base_url)
    services={'gemini':'Google Gemini','openai':'OpenAI','openrouter':'OpenRouter','groq':'Groq','nvidia_nim':'NVIDIA NIM','siliconflow':'SiliconFlow','deepseek':'DeepSeek','mistral':'Mistral','local':'AI trên PC','custom':'API tương thích'}
    if mode=='free' and kind=='gemini' and not cfg.free_project_confirmed:
        raise ValueError('Chế độ miễn phí Gemini: xác nhận tất cả khóa thuộc dự án Free Tier chưa bật thanh toán trong Kết nối AI.')
    if mode=='free' and kind=='openai':
        raise ValueError('OpenAI API không có danh sách model Free Tier đã xác minh. Chọn Gemini Free Tier hoặc OpenRouter miễn phí.')
    primary=(cfg.provider,cfg.base_url,cfg.api_key,requested,False)
    sources=[primary]
    # Never cross to an unverified billing project in Free mode. Paid/All keep configured backup services.
    if mode!='free' and auto_fallback:
        if cfg.provider!='openai' and cfg.fallback_openai_key:
            sources.append(('openai',OPENAI_URL,cfg.fallback_openai_key,cfg.fallback_openai_model,True))
        if cfg.provider!='gemini' and cfg.fallback_gemini_key:
            sources.append(('gemini',GEMINI_URL,cfg.fallback_gemini_key,cfg.fallback_gemini_model,True))
    result=[]
    for provider,base,raw_keys,pref,backup in sources:
        knd=kind_of(provider,base)
        keys=split_api_keys(raw_keys) or ([''] if knd=='local' else [])
        if not keys: continue
        original_keys=list(keys)
        keys=prioritize(keys,'_GOOD_GEMINI_KEY' if provider=='gemini' else '_GOOD_OPENAI_KEY') if provider in ('gemini','openai') else keys
        pools,_=per_key(provider,base,keys)
        rows=combined(provider,base,pools)
        eligible=[r for r in rows if allowed(mode,r['price']) and (not vision or r['vision'] is not False)]
        explicit=str(pref or 'auto').removeprefix('models/')
        ranked=[r['id'] for r in eligible]
        if explicit!='auto':
            if explicit not in ranked:
                if not backup: raise ValueError('Model đã chọn không có trong danh sách API phù hợp nhóm giá / tác vụ. Nạp lại danh sách hoặc chọn Auto.')
                continue
            ranked.remove(explicit); ranked.insert(0,explicit)
            if not auto_fallback: ranked=ranked[:1]
        for model in ranked:
            for key in keys:
                if any(r['id']==model and allowed(mode,r['price']) and (not vision or r['vision'] is not False) for r in pools.get(key,[])):
                    label=('dự phòng ' if backup else '')+f'khóa {original_keys.index(key)+1}'
                    result.append((provider,services[knd],base,model,key,knd=='local',label))
    if not result:
        raise ValueError('Không có model khả dụng trong nhóm '+MODES[mode]+'. Nạp danh sách hoặc kiểm tra quyền API; không tự chuyển sang nhóm giá khác.')
    return result


def chat_cost_options(cfg, base):
    # OpenRouter provider routing otherwise may select a more expensive endpoint.
    if getattr(cfg,'billing_mode','legacy')=='free' and kind_of('openai_compatible',base)=='openrouter':
        return {'extra_body':{'provider':{'max_price':{'prompt':0,'completion':0,'request':0,'image':0}}}}
    return {}
