"""Local whisper.cpp Vulkan source ASR. Verify the backend actually selected by the CLI."""
from pathlib import Path
import os, re, wave, tempfile, subprocess, hashlib, json, time
from config import check_cancelled, run_cancellable_subprocess

RATE = 16000
ROOT = Path(__file__).resolve().parent

def log(msg):
    print("[1A] " + msg, flush=True)

def settings():
    env = os.environ
    home = Path(env.get("REVIEW_VULKAN_HOME") or r"D:\whisper-vulkan")
    roots = [ROOT/"whisper-vulkan", ROOT.parent/"whisper-vulkan", home]
    def find(name, patterns):
        if env.get(name):
            return Path(env[name].strip('"'))
        return next((r/p for r in roots for p in patterns if (r/p).is_file()), Path())
    exe = find("REVIEW_VULKAN_EXE", ["build-vulkan/bin/Release/whisper-cli.exe", "build/bin/Release/whisper-cli.exe", "whisper-cli.exe"])
    model = find("REVIEW_VULKAN_MODEL", ["models/ggml-large-v3-turbo-q5_0.bin","models/ggml-large-v3-turbo.bin","models/ggml-small.bin"])
    vad = Path(env.get("REVIEW_VULKAN_VAD_MODEL") or "")
    reason = ""
    if env.get("REVIEW_VULKAN_ASR","auto").lower() in ("0","off","false"):
        reason = "đã tắt Vulkan"
    elif not exe.is_file():
        reason = "thiếu whisper-cli"
    elif not model.is_file():
        reason = "thiếu model GGML"
    elif env.get("REVIEW_VULKAN_VAD_MODEL") and not vad.is_file():
        reason = "thiếu model VAD đã chọn"
    return exe, model, vad, env.get("REVIEW_VULKAN_GPU_NAME","").strip(), reason

_probe_status = None

def status():
    exe,model,_,gpu,why=settings()
    if why:
        return "Faster Whisper CPU · "+why
    if _probe_status and _probe_status[0]==signature():
        return _probe_status[1]
    return f"Vulkan · {model.name} · {gpu or 'tự chọn'} · chờ xác minh"

def signature():
    exe,model,vad,gpu,why=settings()
    if why:
        return ["CPU"]
    def stamp(p):
        return [str(p),p.stat().st_size,p.stat().st_mtime_ns] if p.is_file() else None
    return ["vk773.1",stamp(exe),stamp(model),stamp(vad),gpu,os.getenv("GGML_VK_VISIBLE_DEVICES"),window()]

def window():
    try:
        return min(600,max(30,int(os.environ.get("REVIEW_ASR_WINDOW","120"))))
    except ValueError:
        return 120

class DeviceError(ValueError):
    pass

def verify(logtext, expected):
    ids = dict(re.findall(r"ggml_vulkan:\s*(\d+)\s*=\s*([^|\r\n]+)",logtext))
    m=re.search(r"using Vulkan(\d+) backend",logtext,re.I)
    actual=ids.get(m[1],"").strip() if m else ""
    if not actual or re.search(r"dozen|microsoft direct3d|llvmpipe|software rasterizer",actual,re.I):
        raise DeviceError("Không xác nhận được GPU Vulkan gốc · "+(actual or "thiếu log backend"))
    if expected and expected.casefold() not in actual.casefold():
        raise DeviceError("GPU khác cấu hình · "+actual)
    return actual

def invoke(audio,language,quality,stop,probe=False):
    import numpy as np
    from script_generator import parse_srt_file
    exe,model,vad,expected,why=settings()
    if why: raise DeviceError(why)
    with tempfile.TemporaryDirectory(prefix="ar773_") as folder:
        wav=Path(folder)/"a.wav"
        prefix=Path(folder)/"out"
        with wave.open(str(wav),"wb") as f:
            f.setparams((1,2,RATE,0,"NONE","NONE"))
            f.writeframes((np.clip(audio,-1,1)*32767).astype("<i2").tobytes())
        lang={"zh-tw":"zh"}.get(language,language or "auto")
        beam="3" if quality=="accurate" else "1"
        cmd=[str(exe),"-m",str(model),"-f",str(wav),"-l",lang,"-t",str(max(1,(os.cpu_count() or 2)//2)),
             "-bs",beam,"-bo","1","-mc","0","-osrt","-of",str(prefix)]
        if vad.is_file() and not probe: cmd+=["--vad","-vm",str(vad)]
        res=run_cancellable_subprocess(cmd,cancel_event=stop,timeout=max(60,len(audio)/RATE*2))
        text=(res.stdout+b"\n"+res.stderr).decode("utf-8","replace")
        gpu=verify(text,expected)
        log("GPU: "+next((x.strip() for x in text.splitlines() if "ggml_vulkan:" in x and gpu in x),gpu))
        if probe:return gpu
        if lang=="auto":
            m=re.search(r"auto-detected language:\s*([\w-]+)\s*\(p\s*=\s*([0-9.]+)",text)
            if not m or float(m[2])<.75:raise ValueError("không chắc ngôn ngữ")
            lang=m[1]
        return parse_srt_file(prefix.with_suffix(".srt")),lang,gpu

def check(rows,lang,duration):
    if not rows:raise ValueError("không có câu thoại")
    prev=""; repeats=0
    for cue in rows:
        txt=cue["text"]
        norm=re.sub(r"[^\w]","",txt.casefold())
        repeats=repeats+1 if norm==prev else 0
        prev=norm
        if not 0<=cue["start"]<cue["end"]<=duration+.1:
            raise ValueError("mốc thời gian không hợp lệ")
        if (repeats>=2 or cue["end"]-cue["start"]>18 or
            (lang=="zh" and re.search(r"[a-z]{3,}",txt,re.I) and not re.search("[一-龥]{3}",txt)) or
            re.search("请不吝点赞|subscribe cho kênh ghiền mì gõ",txt,re.I)):
            raise ValueError("nghi lặp, nhiễu nhạc hoặc sai tiếng")

def _proof(key,rows,lang,gpu):
    return hashlib.sha256(json.dumps([key,rows,lang,gpu],sort_keys=True).encode()).hexdigest()

def listen(pcm,language,quality,stop,cb,checkpoint_dir,cpu,force=False):
    from subtitle732 import atomic_json,read_json
    from collections import Counter
    from script_generator import _cues_from_word_segments
    sig=signature()
    if sig==["CPU"]:
        log(status())
        return None
    root=Path(checkpoint_dir)
    size=window()*RATE
    rows=[]; languages=Counter(); events=[]; warnings=[]
    disabled=""
    def notify(x,msg):
        log(msg)
        if cb:cb(.45+.39*x,msg)
    for left in range(0,len(pcm),size):
        check_cancelled(stop)
        start=time.monotonic()
        right=min(len(pcm),left+size)
        a=max(0,left-RATE); b=min(len(pcm),right+RATE)
        part=pcm[a:b]
        h=hashlib.sha256(json.dumps([sig,quality,language,a,b],sort_keys=True).encode())
        h.update(memoryview(part).cast("B"))
        key=h.hexdigest()
        cache=root/"vk773"/(key+".json")
        saved=None if force else read_json(cache)
        gpu=""; lang=""; why=""; tag=f"{left/RATE:.0f}-{right/RATE:.0f}s"
        try:
            if isinstance(saved,dict) and saved.get("key")==key:
                try:
                    check(saved["rows"],saved["language"],len(part)/RATE)
                    if not saved["gpu"] or saved.get("proof")!=_proof(key,saved["rows"],saved["language"],saved["gpu"]):raise ValueError
                except (ValueError,TypeError,KeyError,AttributeError):
                    saved=None
            else:saved=None
            if saved:
                cues,lang,gpu=saved["rows"],saved["language"],saved["gpu"]
                engine="cache Vulkan"
            else:
                if disabled:raise DeviceError(disabled)
                notify(left/len(pcm),"Thu Vulkan "+tag)
                cues,lang,gpu=invoke(part,language,quality,stop)
                check(cues,lang,len(part)/RATE)
                check_cancelled(stop)
                atomic_json(cache,dict(key=key,rows=cues,language=lang,gpu=gpu,proof=_proof(key,cues,lang,gpu)))
                engine="Vulkan"
        except (ValueError,subprocess.SubprocessError,OSError) as exc:
            check_cancelled(stop)
            why=str(exc)[:240]
            if isinstance(exc,(DeviceError,subprocess.CalledProcessError,PermissionError)):disabled=why
            notify(left/len(pcm),f"{tag} · CPU dự phòng · {why}")
            sub=root/"cpu773"/key
            segs,lang=cpu(part,sub,key)
            cues=_cues_from_word_segments(segs)
            engine="CPU"
            warnings.append(dict(start=left/RATE,end=right/RATE,status="cpu_fallback",detail=why))
            for warning in (read_json(sub/"latest_report.json",{}) or {}).get("warnings",[]):
                warnings.append(dict(warning,start=warning["start"]+a/RATE,end=warning["end"]+a/RATE))
        for cue in cues:
            t0=max(a/RATE+cue["start"],rows[-1]["end"] if rows else 0)
            t1=min(a/RATE+cue["end"],len(pcm)/RATE)
            mid=(cue["start"]+cue["end"])*.5+a/RATE
            if not left/RATE<=mid<right/RATE or t1<=t0:continue
            if rows and rows[-1]["text"].strip()==cue["text"].strip() and cue["start"]+a/RATE<rows[-1]["end"]-.1:continue
            rows.append(dict(start=round(t0,3),end=round(t1,3),text=cue["text"]))
            if lang:languages[lang]+=t1-t0
        events.append(dict(start=left/RATE,end=right/RATE,engine=engine,gpu=gpu,reason=why,seconds=round(time.monotonic()-start,2)))
        notify(right/len(pcm),f"{engine} · {tag} · {len(rows)} câu")
    actual=sorted(set("Vulkan" if "Vulkan" in e["engine"] else "CPU" for e in events))
    label=" + ".join(actual)
    lang=languages.most_common(1)[0][0] if languages else language or ""
    report=dict(language=lang,languages=list(languages),quality=quality,warnings=warnings,engine=label,windows=events,timestamp_precision="segment")
    atomic_json(root/"latest_report.json",report)
    if not rows:raise ValueError("Không phát hiện thoại ở rãnh tiếng đã chọn.")
    log(f"Xong · {label} · {len(rows)} câu")
    return rows,lang,"Whisper "+label+" · mốc đoạn"

def choose_device():
    """Use native discrete Vulkan by default on Windows. Never replace explicit user settings."""
    if os.name!="nt" or "GGML_VK_VISIBLE_DEVICES" in os.environ or settings()[-1]:
        return
    import shutil
    tool=shutil.which("vulkaninfo")
    if not tool:return
    try:
        result=subprocess.run([tool,"--summary"],capture_output=True,timeout=10)
    except (OSError,subprocess.SubprocessError):
        return
    devices=re.findall(r"(?ms)^GPU(\d+):\s*(.*?)(?=^GPU\d+:|\Z)",result.stdout.decode("utf-8","replace"))
    name=settings()[3].casefold()
    for index,block in devices:
        match=re.search(r"deviceName\s*=\s*([^\r\n]+)",block)
        if not match or "Microsoft Direct3D" in block or "MESA_DOZEN" in block:continue
        if name and name not in match[1].casefold():continue
        if not name and "DISCRETE_GPU" not in block:continue
        os.environ["GGML_VK_VISIBLE_DEVICES"]=index
        os.environ.setdefault("REVIEW_VULKAN_GPU_NAME",match[1].strip())
        log(f"Vulkan đề xuất GPU{index} · {match[1].strip()}")
        break

def probe():
    import numpy as np
    global _probe_status
    _probe_status=None
    log(status())
    if settings()[-1]:return False
    try:
        gpu=invoke(np.zeros(RATE,dtype="float32"),"en","fast",None,True)
        _probe_status=(signature(),"Đã thử Vulkan thành công · "+gpu)
        log("Vulkan OK · thử khởi tạo thành công, chưa đo tốc độ phim")
        return True
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        _probe_status=(signature(),"Thử GPU thất bại · "+str(exc)[:240])
        log(_probe_status[1])
        return False

if __name__=="__main__":
    choose_device()
    raise SystemExit(0 if probe() else 1)
