"""Story profile and explicitly opted-in text/vision fallback endpoints."""
import os, json, re, time, hashlib, threading
from pathlib import Path

PROFILE = Path(__file__).with_name('story769_reference')
STYLE = '''\nPHONG CÁCH KỂ NỐI CẢNH YOUTUBE V2: Viết như lời nói của người kể chuyện Việt Nam, không phải bản mô tả từng khung hình. Mở đúng một lần bằng sự việc có thật. Nối mục tiêu, trở ngại, hành động, phản ứng, lựa chọn và hệ quả. Đọc cả đoạn liền nhau để sửa đại từ, nhịp, lặp từ và câu cụt. Không ép mỗi câu 12–26 tiếng; ngân sách của cả đoạn vẫn phải phù hợp hình. Không thêm nội tâm, tên, chiêu thức hoặc kết quả chưa có căn cứ. Không bỏ cảnh hành động chỉ vì không có thoại. Không nhắc lại hook khi sửa một nhóm. Dùng các ảnh có cùng ID để kiểm tra diễn biến, không suy ra chuyển động chỉ từ ảnh tĩnh. Giữ thời điểm tiết lộ. Không kéo dài bằng lời sáo rỗng. Mục tiêu thời lượng là ngân sách biên tập, không phải lý do bịa.\n'''

_pause773={}
_gate773=threading.Lock()

def fallback(prompt, schema, images, stop, check, parse, *, allow_paid=False):
    import requests
    # Explicit opt-in per provider; no paid endpoint is selected by default.
    providers = [('GROQ','https://api.groq.com/openai/v1/chat/completions'),('OPENROUTER','https://openrouter.ai/api/v1/chat/completions'),('DEEPSEEK','https://api.deepseek.com/chat/completions')]
    for name,url in providers:
        if os.getenv('REVIEW_'+name+'_OPT_IN') != '1': continue
        key=os.getenv(name+'_API_KEY','').strip()
        if not key: continue
        if images and os.getenv('REVIEW_'+name+'_VISION')!='1': continue
        paid = allow_paid and os.getenv('REVIEW_ALLOW_PAID_FALLBACK')=='1'
        if name=='DEEPSEEK' and not paid: continue
        candidates = re.split(r"[,;\s]+",os.getenv('REVIEW_'+name+'_MODEL','').strip())
        for model in dict.fromkeys(candidates):
            if not model: continue
            if name=='OPENROUTER' and model!='openrouter/free' and not model.endswith(':free') and not paid: continue
            ident=(name,model,hashlib.sha256(key.encode()).digest())
            with _gate773:
                if _pause773.get(ident,0)>time.monotonic(): continue
            check(stop)
            content=prompt+'\nJSON schema: '+json.dumps(schema,ensure_ascii=False)
            if images:
                content=[{'type':'text','text':content}]+[{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+im}} for im in images]
            try:
                r=requests.post(url,headers={'Authorization':'Bearer '+key},json={'model':model,'messages':[{'role':'user','content':content}],'temperature':0.5,'response_format':{'type':'json_object'}},timeout=(10,90),allow_redirects=False)
                if r.status_code==429:
                    from providers742 import retry_after768
                    with _gate773:
                        _pause773[ident]=time.monotonic()+max(5,retry_after768(r))
                    print(f"[{name}] 429 · {model} · thử model khác",flush=True)
                    continue
                if r.status_code in (401,403): break
                if r.status_code!=200: continue
                data=r.json(); choice=data['choices'][0]
                if choice.get('finish_reason')!='stop': continue
                result=parse(choice['message']['content'])
                if not isinstance(result,dict) or not isinstance(result.get('segments'),list) or not isinstance(result.get('corrections'),list): continue
                check(stop)
                return result,name+':'+model
            except (requests.RequestException,ValueError,KeyError,IndexError,TypeError): continue
    return None
