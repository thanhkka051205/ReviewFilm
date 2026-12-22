"""Explicit cloud actions only. No URL overrides, no secrets in response bodies or logs."""

import json, os, re
import requests
from config import split_api_keys, check_cancelled
from urllib.parse import urlparse


def parse_object(raw):
    raw = raw.strip()
    if not raw:
        raise ValueError("Dịch vụ trả trống.")
    try:
        pos = raw.index("{")
        snippet = raw[pos:]
    except ValueError:
        raise ValueError("AI trả JSON không hợp lệ. Chưa áp dụng thay đổi.") from None
    try:
        data, _ = json.JSONDecoder().raw_decode(snippet)
        return data
    except ValueError:
        repaired = re.sub(r",\s*([}\]])", r"\1", snippet)
        try:
            data, _ = json.JSONDecoder().raw_decode(repaired)
            return data
        except ValueError:
            raise ValueError("AI trả JSON không hợp lệ. Chưa áp dụng thay đổi.") from None


import math, threading, time, random, hashlib

_GATE743 = threading.Lock()
_NEXT743 = 0.0
_next_by_model773 = {}
_PAUSE743 = 0.0
_SCOPE_MAP = {}
_PAUSE_MAP = {}  # (project candidate, canonical model) -> monotonic deadline


def _pause_key(key,name):
    return hashlib.sha256(key.encode()).digest(), name


def _sleep768(seconds):
    stop=_stop768.get()
    if stop is not None and hasattr(stop,"wait"):
        stop.wait(seconds)
        check_cancelled(stop)
    else:
        time.sleep(seconds)


def retry_after768(response, default=60):
    value=str(getattr(response,"headers",{}).get("Retry-After","")).strip()
    delays=[]
    if value:
        try:
            delays.append(math.ceil(float(value)))
        except (ValueError,OverflowError):
            from email.utils import parsedate_to_datetime
            try:
                delays.append(math.ceil(parsedate_to_datetime(value).timestamp()-time.time()))
            except (TypeError,ValueError,OverflowError,OSError):
                pass
    try:
        for d in response.json()["error"]["details"]:
            if isinstance(d,dict) and "retryDelay" in d:
                delays.append(math.ceil(float(str(d["retryDelay"]).rstrip("s"))))
    except (ValueError, OverflowError, KeyError, TypeError, AttributeError):
        pass
    return max(1,max(delays,default=default))
_KEY_RR = 0


class Limit743(ValueError):
    def __init__(self, message, *, scope="unknown", retry_after=None):
        super().__init__(message)
        self.scope = scope
        self.retry_after = retry_after


_SESSION_KEY = ""


def configured():
    return bool(_SESSION_KEY or os.environ.get("GEMINI_API_KEY", "").strip())


def _model_from_url(url):
    m = re.search(r"/models/([^/:]+)", str(url))
    return m.group(1) if m else "default"


from contextlib import contextmanager
_lanes773 = {}


@contextmanager
def _model_lane(name,stop):
    # Check the cooldown and record the outcome inside the same lane as the
    # HTTP post. A second episode queued on a busy model must see its failure.
    with _GATE743:
        lock=_lanes773.setdefault(name,threading.RLock())
    while not lock.acquire(timeout=.2):
        check_cancelled(stop)
    try:
        check_cancelled(stop)
        yield
    finally:
        lock.release()


def post(url, env, header, payload):
    if env != "GEMINI_API_KEY":
        return _post(url,env,header,payload)
    with _model_lane(_model_from_url(url),_stop768.get()):
        return _scheduled773(url,env,header,payload)


def _scheduled773(url, env, header, payload):
    if env != "GEMINI_API_KEY" or not configured():
        return _post(url, env, header, payload)
    global _NEXT743
    pool=batch_key_pool.get()
    name=_model_from_url(url)
    if pool:
        remaining=min(_PAUSE_MAP.get(_pause_key(k,name),0.0) for k in pool)-time.monotonic()
        if remaining>0:
            raise Limit743(f"Gemini HTTP 429 · đợi thêm {math.ceil(remaining)} giây.",scope=_SCOPE_MAP.get(_pause_key(min(pool,key=lambda k:_PAUSE_MAP.get(_pause_key(k,name),0)),name),"unknown"),retry_after=math.ceil(remaining))
    with _GATE743:
        now = time.monotonic()
        shared = bool(os.getenv("REVIEW_AI_RPM"))
        due = _NEXT743 if shared else _next_by_model773.get(name,0.0)
        wait = max(0.0,due-now)
        try:
            rpm = int(os.getenv("REVIEW_AI_RPM", "6"))
        except ValueError:
            rpm = 6
        due=max(now,due)+60.0/max(1,min(60,rpm or 6))
        if shared:_NEXT743=due
        else:_next_by_model773[name]=due
    if wait > 0:
        if wait >= 1:
            _notify773(f"{name} · giãn cách yêu cầu {math.ceil(wait)}s")
        _sleep768(wait)
    check_cancelled(_stop768.get())
    return _post(url, env, header, payload)


def _post(url, env, header, payload):
    global _PAUSE743, _KEY_RR
    keys = split_api_keys((_SESSION_KEY if env == "GEMINI_API_KEY" else "") or os.environ.get(env, ""))
    selected_keys = batch_key_pool.get() if env == "GEMINI_API_KEY" else None
    if selected_keys is not None:
        keys = [k for k in keys if k in selected_keys]
    if not keys:
        if env == "GEMINI_API_KEY":
            raise ValueError(
                "Chưa có GEMINI_API_KEY. Mở Dịch & AI → Dùng khóa tạm hoặc điền khóa trong .env."
            )
        raise ValueError("Chưa có " + env + " trong .env. Lưu khóa rồi mở lại Studio hoặc dùng nguồn cục bộ.")
    mname = _model_from_url(url)
    now = time.monotonic()
    with _GATE743:
        start_idx = _KEY_RR % len(keys)
        _KEY_RR += 1
    ordered = keys[start_idx:] + keys[:start_idx]
    active_keys = [k for k in ordered if _PAUSE_MAP.get(_pause_key(k,mname), 0.0) <= now] if env == "GEMINI_API_KEY" else ordered
    if not active_keys:
        rem = min(_PAUSE_MAP.get(_pause_key(k,mname), now) - now for k in ordered)
        raise Limit743(
            f"Gemini HTTP 429 · đợi ít nhất {max(1, math.ceil(rem))} giây hoặc kiểm tra hạn mức ngày. Đã giữ phần hoàn tất.", scope=_SCOPE_MAP.get(_pause_key(min(ordered,key=lambda k:_PAUSE_MAP.get(_pause_key(k,mname),0)),mname),"unknown"), retry_after=max(1, math.ceil(rem))
        )
    r = None
    last_429 = 60
    last_scope = "unknown"
    for key in active_keys:
        try:
            r = requests.post(
                url,
                headers={header: ("Bearer " if header == "Authorization" else "") + key},
                json=payload,
                timeout=(8,45) if env=="GEMINI_API_KEY" and (batch_options.get() or {}).get("_stage766")==1 else (10,160),
                allow_redirects=False,
            )
        except requests.ReadTimeout:
            raise ValueError("Quá hạn đọc phản hồi (timeout).") from None
        except requests.RequestException:
            if env=="GEMINI_API_KEY":
                # Same host for every Gemini model. Let the dispatcher wait once.
                raise Limit743("Mất kết nối đến Gemini. Đã giữ phần hoàn tất.",scope="offline",retry_after=15) from None
            raise ValueError("Mất kết nối hoặc quá hạn dịch vụ. Nguồn và phần đã xong vẫn được giữ.") from None
        if r.status_code == 429 and env == "GEMINI_API_KEY":
            seconds = max(5,retry_after768(r))
            last_429 = seconds
            try:
                details = r.json().get("error", {}).get("details") or []
            except (ValueError, AttributeError):
                details = []
            if isinstance(details, list):
                for detail in details:
                    if not isinstance(detail, dict):
                        continue
                    for violation in detail.get("violations", []) or []:
                        quota_id = str(violation.get("quotaId", "")).casefold() if isinstance(violation, dict) else ""
                        if "perday" in quota_id:
                            last_scope = "daily"
                        elif "perminute" in quota_id and last_scope != "daily":
                            last_scope = "minute"
            try:
                body = json.dumps(r.json().get("error",{}),ensure_ascii=False).casefold()
            except (TypeError,ValueError,AttributeError):
                body=""
            if re.search(r'(?:limit|quotavalue)[" ]*[:=]\s*"?0(?:\D|$)',body):
                last_scope="disabled"
            elif "perday" in body or "per day" in body or "daily" in body:
                last_scope="daily"
            if last_scope in ("disabled","daily"):
                seconds=max(seconds,3600 if last_scope=="disabled" else 900)
            with _GATE743:
                ident=_pause_key(key,mname)
                _PAUSE_MAP[ident]=max(_PAUSE_MAP.get(ident,0),time.monotonic()+seconds)
                _SCOPE_MAP[ident]=last_scope
            r = None
            continue
        break
    if r is None:
        _PAUSE743 = time.monotonic() + min(last_429, 120)
        raise Limit743(
            f"Gemini HTTP 429 · hạn mức {last_scope}; tạm dừng ít nhất {last_429} giây. Đã giữ phần xong.",
            scope=last_scope, retry_after=last_429
        )
    if r.status_code != 200:
        note = {
            400: "Kiểm tra mô hình và dung lượng yêu cầu",
            401: "Kiểm tra khóa",
            403: "Kiểm tra quyền truy cập",
            404: "Kiểm tra tên mô hình trong .env",
            429: "Hết hạn mức hoặc quá nhiều yêu cầu",
        }.get(r.status_code, "Hãy thử lại phần lỗi")
        error=ValueError(f"{env.split('_')[0]} · HTTP {r.status_code} · {note}.")
        if r.status_code in (408,500,502,503,504):
            error.delay768=retry_after768(r,30)
        raise error
    try:
        return r.json()
    except ValueError:
        raise ValueError("Dịch vụ trả dữ liệu không đọc được.") from None


from contextvars import ContextVar

_stop768=ContextVar("stop768",default=None)
batch_model = ContextVar("batch_model", default="")
batch_options = ContextVar("batch_options", default=None)
batch_key_pool = ContextVar("batch_key_pool", default=None)
actual_model = ContextVar("actual_gemini_model", default="")
_preferred774 = {}
_model_cooldown774 = {}
notify773 = ContextVar("model_progress773", default=None)

def _notify773(msg):
    print("[Gemini] "+msg,flush=True)
    fn=notify773.get()
    if fn:fn(msg)


def model():
    from config import studio_gemini_allowed
    from model_access import GEMINI_DUAL, GEMINI_PAID

    value = (batch_model.get() or os.getenv("GEMINI_SUB_MODEL", "").strip() or "auto").removeprefix("models/")
    opts = batch_options.get() or {}
    if value == "auto":
        return value
    recognized = value in GEMINI_DUAL or (value in GEMINI_PAID and opts.get("gemini_billing_mode") == "paid")
    if not recognized or not studio_gemini_allowed(value, google_only=True, review=True):
        return "auto"
    return value


def listed_candidates764(requested, opts, keys):
    from model_access import combined, per_key, google_price, allowed, GEMINI_URL
    from config import studio_gemini_allowed
    tier = opts.get("gemini_billing_mode", "free")
    if tier not in ("paid","free"): raise ValueError("Cần chọn nhóm chi phí Gemini.")
    if tier == "paid" and opts.get("gemini_paid_confirmed764") is not True:
        raise ValueError("Chưa xác nhận chi phí Gemini trả phí cho lô này.")
    if tier == "free" and opts.get("gemini_free_confirmed764") is not True:
        raise ValueError("Chưa xác nhận khóa Gemini thuộc dự án Free Tier.")
    pools, failures = per_key("gemini", GEMINI_URL, keys)
    if not pools and failures:
        from model_access import list_failure768
        message=list_failure768.get() or "Chưa lấy được danh sách Gemini của dự án."
        if re.search("429|503|Kiểm tra mạng",message):
            raise Limit743(message,scope="network",retry_after=30)
        raise ValueError(message)
    result = []
    for row in combined("gemini", GEMINI_URL, pools):
        mid = row["id"]
        price = google_price(mid)
        if (not studio_gemini_allowed(mid,google_only=True,review=True)
                or price == "unknown" or not allowed(tier, price) or not allowed(tier, row["price"])):
            continue
        pool = {k for k, rows in pools.items() if any(x["id"] == mid and (not opts.get("_need_vision") or x.get("vision") is True) for x in rows)}
        if pool:
            result.append((mid, pool))
    if not result:
        raise ValueError("Không có Gemini phù hợp đến 3.6 cho khóa, quyền ảnh và nhóm phí đã chọn. Kiểm tra danh sách trong Phụ đề & AI.")
    result.sort(key=lambda item:item[0] != requested)
    return result


def _route_failure(exc):
    """Return a safe diagnostic, retry scope and seconds. No response body in logs."""
    msg=str(exc)
    status=re.search(r"HTTP (\d{3})\b",msg)
    code=int(status[1]) if status else None
    if isinstance(exc,Limit743) and exc.scope in ("network","offline"):
        return "Mất kết nối", "offline", max(10,exc.retry_after or 15)
    if code in (400,401,402,403):
        return None
    if isinstance(exc,Limit743) or code==429 or re.search(r"\b429\b|RESOURCE_EXHAUSTED",msg):
        scope=getattr(exc,"scope","unknown")
        label={"minute":"giới hạn phút","daily":"hết hạn mức ngày","disabled":"hạn mức bằng 0"}.get(scope,"giới hạn yêu cầu")
        return "HTTP 429 · "+label,scope,max(5,getattr(exc,"retry_after",None) or 60)
    if code==404:
        return "HTTP 404 · không tìm thấy model","missing",1800
    if code in (408,500,502,503,504):
        return "HTTP "+str(code),"network",max(30,getattr(exc,"delay768",None) or 30)
    if isinstance(exc,(TimeoutError,requests.Timeout)) or "timeout" in msg.casefold() or "quá hạn" in msg.casefold():
        return "timeout · quá hạn đọc phản hồi","network",60
    if isinstance(exc,(ConnectionError,requests.ConnectionError)) or "Mất kết nối" in msg:
        return "Mất kết nối","offline",15
    return None


def _available_keys(name, pool):
    # A model cooldown is shared by text / vision and manual / Auto routes,
    # but never crosses to an unrelated API key.
    now=time.monotonic()
    active=set()
    reasons=[]
    for key in pool:
        identity=_pause_key(key,name)
        item=_model_cooldown774.get(identity)
        if item and item[0]>now:
            reasons.append(item)
        else:
            _model_cooldown774.pop(identity,None)
            active.add(key)
    if active:
        return active,None
    return set(),min(reasons,default=None)


def _deferred(name,item):
    until,scope,label=item
    remaining=max(1,math.ceil(until-time.monotonic()))
    return Limit743(f"Gemini · {name} · {label} · chờ {remaining}s",scope=scope,retry_after=remaining)


class Overflow(ValueError):
    pass


def gemini(prompt, document=None, search=False, stop=None, schema=None, images=None, *, _subtitle770=False, _bundle768=False, _visual774=False, system_instruction=None):
    check_cancelled(stop)
    routing = batch_options.get() or {}
    text_only = not (images or document is not None or search)
    if _visual774:
        if routing.get("mode")!="review" or routing.get("_stage766") not in (2,7,8) or not routing.get("cloud_sub") or not routing.get("bundle_images768") or not schema or not images or len(images)>12 or search or document is not None or len(prompt.encode())>1500000:
            raise ValueError("Visual review requires stage 2 and image consent")
    elif _bundle768:
        if images and (not routing.get("bundle_images768") or len(images)>12):
            images = None  # Force text-only Step 4 script generation cleanly
        if (routing.get("mode")!="review" or routing.get("_stage766") not in (4,6) or routing.get("_part766") not in ("4","6")
                or not routing.get("cloud_sub") or not schema
                or _subtitle770 or search or document is not None or len(prompt.encode())>1_500_000):
            raise ValueError("Chưa cho phép gói phụ đề và kịch bản này ở bước 4.")
    elif _subtitle770:
        if (routing.get("mode")!="review" or routing.get("_stage766")!=1 or routing.get("_part766")!="1" or
            routing.get("gemini_sub770") is not True or not routing.get("cloud_sub") or not text_only or not schema or len(prompt)>48000):
            raise ValueError("Chỉ gửi các nhóm văn bản phụ đề ở bước 1B khi đã bật quyền.")
    elif routing.get("mode") == "review" and (
        routing.get("_stage766") != 4 or not routing.get("cloud_sub") or not text_only
    ):
        raise ValueError("Chế độ Review chỉ cho phép Gemini xử lý kịch bản ở bước 4 khi đã bật quyền.")
    parts = [{"text": prompt}]
    if images:
        opts = batch_options.get() or {}
        if not opts.get("cloud_sub") or not (opts.get("gemini_frames765") or ((_bundle768 or _visual774) and opts.get("bundle_images768"))):
            raise ValueError("Chưa có quyền gửi ảnh đến Gemini.")
        parts.extend({"inlineData": {"mimeType": "image/jpeg", "data": im}} for im in images)
    if document is not None:
        if len(document.encode("utf8")) > 1_500_000:
            raise ValueError("Tệp vượt 1,5 MB. Đã giữ toàn bộ nguồn, không tự cắt tệp.")
        parts.append({"text": document})
    try:
        _max_tok = max(1024, min(65536, int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))))
    except ValueError:
        _max_tok = 8192
    if _bundle768 and not os.getenv("GEMINI_MAX_OUTPUT_TOKENS"):
        _max_tok=32768
    payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0.5 if _bundle768 else 0.1, "maxOutputTokens": _max_tok}}
    if system_instruction:
        if not _subtitle770 or not isinstance(system_instruction,str) or len(system_instruction)>16000:
            raise ValueError("Chỉ nhận hướng dẫn phụ đề hợp lệ ở bước 1B.")
        payload["systemInstruction"]={"parts":[{"text":system_instruction}]}
    if search:
        payload["tools"] = [{"google_search": {}}]
    else:
        payload["generationConfig"].update(responseMimeType="application/json")
    if schema:
        payload["generationConfig"]["responseJsonSchema"] = schema
    if document is not None and not search and not schema:
        payload["generationConfig"]["responseJsonSchema"] = {
            "type": "object",
            "required": ["translations"],
            "properties": {
                "translations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["id", "text"],
                        "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
                    },
                }
            },
        }
    primary = model()
    opts = batch_options.get()
    keys = split_api_keys(_SESSION_KEY or os.getenv("GEMINI_API_KEY", ""))
    if not keys:
        raise ValueError("Chưa có GEMINI_API_KEY.")
    candidates = listed_candidates764(primary, dict(opts or {}, _need_vision=bool(images)), keys)
    route_key = (tuple(sorted(hashlib.sha256(k.encode()).hexdigest() for k in keys)), (opts or {}).get("gemini_billing_mode"), bool(images), primary)
    preferred = _preferred774.get(route_key)
    candidates.sort(key=lambda item: item[0]!=preferred)
    actual_model.set("")
    ans=None
    last_err=None
    limited=[]
    visited=set()
    max_tries=max(1,min(8,int((opts or {}).get("max_model_tries774",8))))
    attempts=0
    read_timeouts=0
    for cand_model,eligible_keys in candidates:
        if cand_model in visited:
            continue
        if attempts>=max_tries:
            break
        visited.add(cand_model)
        with _model_lane(cand_model,stop):
            available,blocked=_available_keys(cand_model,eligible_keys)
            if not available:
                if blocked:
                    if blocked[1]=="missing":
                        last_err=ValueError(f"Gemini HTTP 404 · {cand_model} không khả dụng trong phiên.")
                    else:
                        limited.append((cand_model,blocked))
                continue
            attempts+=1
            _notify773(f"Đang thử {cand_model} · {attempts}/{min(max_tries,len(candidates))}")
            url="https://generativelanguage.googleapis.com/v1beta/models/"+cand_model+":generateContent"
            cancel_token=_stop768.set(stop)
            token_keys=batch_key_pool.set(available)
            try:
                ans=post(url,"GEMINI_API_KEY","x-goog-api-key",payload)
                if ans is None:
                    raise ValueError("Gemini trả phản hồi trống.")
                break
            except (ValueError,TimeoutError,ConnectionError,requests.RequestException) as exc:
                failure=_route_failure(exc)
                if failure is None:
                    status=re.search(r"HTTP \d{3}",str(exc))
                    _notify773(f"{cand_model} · {status[0] if status else 'Lỗi yêu cầu'} · dừng đổi model")
                    raise
                label,scope,delay=failure
                if scope=="offline":
                    _notify773(f"{label} · chờ {delay}s trước khi kết nối lại")
                    raise Limit743(label,scope=scope,retry_after=delay) from None
                last_err=exc
                item=(time.monotonic()+delay,scope,label)
                for k in available:
                    _model_cooldown774[_pause_key(k,cand_model)]=item
                if scope!="missing":
                    limited.append((cand_model,item))
                _notify773(f"{cand_model} · {label} · tạm bỏ qua {delay}s")
                if label.startswith("timeout"):
                    read_timeouts+=1
                    if _subtitle770 and read_timeouts>=2:
                        break
            finally:
                _stop768.reset(cancel_token)
                batch_key_pool.reset(token_keys)
    if ans is None:
        # Wire real multi-provider free-first failover directly into the production pipeline.
        if (opts or {}).get("enable_multi_provider_fallback774", False) and not search and not system_instruction:
            try:
                import free_ai_router774 as _router774
                _free_only = (opts or {}).get("gemini_billing_mode", "free") == "free"
                _confirmed = set((opts or {}).get("free_confirmed_providers774") or ())
                if (opts or {}).get("gemini_free_confirmed764"):
                    _confirmed.add("gemini")
                _routed = _router774.call_auto(
                    prompt,
                    images_b64=images or None,
                    free_only=_free_only,
                    confirmed_free_providers=_confirmed,
                    preferred_providers=["openrouter", "nvidia_nim", "groq", "siliconflow", "deepseek"],
                    json_mode=True,
                    max_tokens=_max_tok,
                    temperature=0.5 if _bundle768 else 0.1,
                    on_event=_notify773,
                )
                actual_model.set(f"{_routed['provider']}:{_routed['model']}")
                _raw_text = _routed["text"]
                if schema:
                    from vendor.acs743.clip_intelligence import parse_llm_json
                    return parse_llm_json(_raw_text), []
                return parse_object(_raw_text), []
            except Exception as _r_exc:
                _notify773(f"Multi-provider fallback không khả dụng: {_r_exc}")
        if limited:
            timed=[pair for pair in limited if pair[1][1] not in ("daily","disabled")]
            name,item=min(timed or limited,key=lambda pair:pair[1][0])
            raise _deferred(name,item)
        raise last_err or ValueError("Không còn model Gemini phù hợp.")
    check_cancelled(stop)
    if (
        not isinstance(ans, dict)
        or not isinstance(ans.get("candidates"), list)
        or not ans["candidates"]
        or not isinstance(ans["candidates"][0], dict)
    ):
        raise ValueError("Gemini chưa trả nội dung. Đã giữ bản nguồn.")
    cand = ans["candidates"][0]
    if cand.get("finishReason") == "MAX_TOKENS":
        raise Overflow("Gemini trả thiếu do giới hạn độ dài.")
    if cand.get("finishReason") not in ("STOP", None):
        raise ValueError("Gemini chưa hoàn tất. Không dùng kết quả dở dang.")
    text = "".join(
        part.get("text", "") for part in cand.get("content", {}).get("parts", []) if not part.get("thought")
    )
    refs = [c.get("web", {}).get("uri") for c in cand.get("groundingMetadata", {}).get("groundingChunks", [])]
    if schema:
        from vendor.acs743.clip_intelligence import parse_llm_json

        result=parse_llm_json(text)
    else:
        result=parse_object(text)
    actual_model.set(str(ans.get("modelVersion") or cand_model))
    _preferred774[route_key]=cand_model
    _notify773(f"OK · {cand_model} · đã đọc JSON")
    return result,links(refs)


def links(refs):
    return list(
        dict.fromkeys(
            x
            for x in refs
            if isinstance(x, str) and x.startswith("https://") and urlparse(x).hostname and len(x) < 3000
        )
    )[:10]


def openai_search(prompt):
    out = post(
        "https://api.openai.com/v1/responses",
        "OPENAI_API_KEY",
        "Authorization",
        dict(
            model=os.environ.get("OPENAI_LOOKUP_MODEL") or "gpt-5.4-mini",
            tools=[{"type": "web_search"}],
            tool_choice="required",
            input=prompt,
            store=False,
        ),
    )
    refs = []
    texts = []
    for item in out.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") != "output_text":
                continue
            texts.append(part["text"])
            refs.extend(c.get("url") for c in part.get("annotations", []) if c.get("type") == "url_citation")
    return parse_object("".join(texts)), links(refs)


def generate(prompt, model_id, mode, stop):
    if mode == "gemini":
        return gemini(prompt, stop=stop)[0]
    from offline736 import chat

    return parse_object(
        chat(
            model_id,
            prompt,
            stop=stop,
            num_predict=1600,
            timeout=180,
            schema={
                "type": "object",
                "required": ["lines"],
                "properties": {"lines": {"type": "array", "items": {"type": "string"}}},
            },
        )
    )


def classify_api_error(status_code=None, body_text="", exc=None):
    """Classify Gemini/LLM HTTP & transport errors into structured codes without leaking keys (v7.56)."""
    txt = f"{body_text or ''} {exc or ''}".casefold()
    if status_code == 401 or "api_key_invalid" in txt or "invalid api key" in txt:
        return {"code": "API_KEY_INVALID", "retryable": False, "switch_model": False, "message": "API key không hợp lệ. Kiểm tra lại khóa Gemini."}
    if status_code == 403:
        return {"code": "API_FORBIDDEN", "retryable": False, "switch_model": False, "message": "Không có quyền truy cập model hoặc vùng này."}
    if status_code == 404 or "not found" in txt:
        return {"code": "MODEL_UNAVAILABLE", "retryable": False, "switch_model": True, "message": "Model không tồn tại hoặc đã ngừng hỗ trợ."}
    if status_code == 429:
        if "quota" in txt or "billing" in txt or "resource_exhausted" in txt:
            return {"code": "API_QUOTA_EXHAUSTED", "retryable": True, "switch_model": True, "message": "Đã hết hạn mức quota của model/key này."}
        return {"code": "API_RATE_LIMIT", "retryable": True, "switch_model": True, "message": "HTTP 429. Đổi model và giữ thời gian chờ cho model cũ."}
    if status_code == 400 and ("schema" in txt or "response_schema" in txt or "json" in txt):
        return {"code": "API_SCHEMA_UNSUPPORTED", "retryable": False, "switch_model": False, "message": "Model không hỗ trợ JSON Schema yêu cầu."}
    if status_code in (500, 502, 503, 504):
        return {"code": f"HTTP_{status_code}", "retryable": True, "switch_model": False, "message": f"Lỗi máy chủ Gemini ({status_code}). Thử lại có giới hạn."}
    if "timeout" in txt or "quá hạn" in txt:
        return {"code": "API_TIMEOUT", "retryable": True, "switch_model": False, "message": "Quá thời gian chờ phản hồi từ Gemini."}
    if "max_tokens" in txt:
        return {"code": "MAX_TOKENS", "retryable": True, "switch_model": False, "message": "Phản hồi bị cắt do chạm trần output token."}
    if "safety" in txt or "blocked" in txt:
        return {"code": "SAFETY_BLOCKED", "retryable": False, "switch_model": False, "message": "Nội dung bị bộ lọc an toàn chặn."}
    return {"code": "API_ERROR", "retryable": False, "switch_model": False, "message": "Lỗi gọi API không xác định."}
