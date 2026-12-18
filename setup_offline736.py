"""Explicit first-run download only. Do not replace Studio or system Python."""
import os, shutil, subprocess, sys, time
from pathlib import Path


def locate():
    candidates=[shutil.which('ollama'), str(Path(os.environ.get('LOCALAPPDATA',''))/'Programs'/'Ollama'/'ollama.exe')]
    return next((x for x in candidates if x and Path(x).is_file()),None)


def run(cmd,env=None):
    print('>>',' '.join(map(str,cmd)),flush=True)
    subprocess.run(cmd,check=True,env=env)


def install(model='qwen2.5vl:3b'):
    from offline736 import MODELS,installed,_request
    if model not in MODELS:raise ValueError('Unsupported local model')
    env=os.environ.copy();env.update(OLLAMA_HOST='127.0.0.1:11434',OLLAMA_NO_CLOUD='1')
    exe=locate()
    if not exe:
        if os.name!='nt' or not shutil.which('winget'):
            raise RuntimeError('Install Ollama from https://ollama.com/download/windows then rerun.')
        run(['winget','install','--id','Ollama.Ollama','-e','--source','winget','--accept-package-agreements','--accept-source-agreements','--disable-interactivity'],env)
        exe=locate()
    if not exe:raise RuntimeError('Ollama not found. Restart CMD after installation or install from the official site.')
    try:_request('/api/tags')
    except Exception:
        path=Path(__file__).resolve().parent/'ollama736_setup.log'
        with path.open('ab') as log:
            kwargs={'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.DETACHED_PROCESS} if os.name=='nt' else {'start_new_session':True}
            subprocess.Popen([exe,'serve'],env=env,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,**kwargs)
        for _ in range(40):
            try:_request('/api/tags');break
            except Exception:time.sleep(1)
        else:raise RuntimeError('Cannot start local Ollama. Open Ollama and check port 11434; see ollama736_setup.log.')
    run([exe,'pull',model],env)
    if not installed(model):raise RuntimeError('Model download not validated by local Ollama.')
    print(f'OK: {model} downloaded and recognized locally.',flush=True)


def prefetch_whisper(model):
    if model not in ('small','medium','large-v3','large-v3-turbo'):raise ValueError('Unsupported Whisper size')
    from faster_whisper.utils import download_model
    print('Whisper cache:',download_model(model),flush=True)


def prefetch_voice():
    import tempfile
    import studio_voice7 as v
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)/'sample.wav'
        _,sec=v.synthesize('Xin chào. Đây là bài kiểm tra giọng đọc cục bộ.', 'Thiện Minh',None,out,None)
        print(f'VieNeu Turbo test: {sec:.2f}s',flush=True)

def preflight(model='qwen2.5vl:3b', whisper='large-v3-turbo'):
    """Real local smoke tests, without downloading or calling the writer."""
    import tempfile
    from PIL import Image
    from offline736 import chat
    from subtitle732 import local_status
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True')
    failed=[]
    def check(label, fn):
        try:print('OK:',label,fn(),flush=True)
        except Exception as e:
            failed.append(label);print('FAIL:',label,str(e)[:350],flush=True)
    def ff():
        for binary in ('ffmpeg','ffprobe'):
            subprocess.run([binary,'-version'],check=True,capture_output=True,timeout=10)
        return 'FFmpeg/FFprobe'
    def visual():
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'red.jpg';Image.new('RGB',(224,160),'red').save(p)
            answer=chat(model,'What is the dominant color? Answer with one English word.',images=[p],timeout=180)
            if 'red' not in answer.lower():raise RuntimeError('Unexpected image answer: '+answer[:100])
            return answer
    def asr():
        from faster_whisper.utils import download_model
        return download_model(whisper,local_files_only=True)
    def ocr():
        status=local_status()
        if not any(status.values()):raise RuntimeError('Install VSE or Tesseract first.')
        return str(status)+' (installation check only; run OCR on your actual movie)'
    check('FFmpeg',ff);check('OCR availability',ocr);check('Whisper cache',asr);check('Local vision inference',visual);check('VieNeu voice inference',prefetch_voice)
    print('Local checks:', 'FAILED '+', '.join(failed) if failed else 'PASS (not a full movie test)',flush=True)
    return not failed

if __name__=='__main__':
    try:
        args=sys.argv[1:]
        if args and args[0]=='check':sys.exit(0 if preflight(args[1] if len(args)>1 else 'qwen2.5vl:3b',args[2] if len(args)>2 else 'large-v3-turbo') else 1)
        elif args and args[0]=='whisper':prefetch_whisper(args[1] if len(args)>1 else 'large-v3-turbo')
        elif args and args[0]=='voice':prefetch_voice()
        else:install(args[0] if args else 'qwen2.5vl:3b')
    except Exception as e:
        print('Installation/preflight failed:',e,file=sys.stderr,flush=True);sys.exit(1)
