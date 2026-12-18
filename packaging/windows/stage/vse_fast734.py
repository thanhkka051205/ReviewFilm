"""Local VideoSubFinder timing + upstream PaddleOCR, with restartable cue cache.
Runs inside the isolated VSE interpreter. No API and no multiprocessing OCR queue.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import shutil
import time
import unicodedata
from uuid import uuid4

VERSION = 'vsf734-v1'
STAMP = r'(\d+):(\d{2}):(\d{2})[,.](\d{3})'
RANGE = re.compile(STAMP + r'\s*-->\s*' + STAMP)


def atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.' + uuid4().hex + '.part')
    try:
        tmp.write_text(text, encoding='utf-8')
        # Windows readers can briefly hold the target open.
        for n in range(20):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if n == 19:
                    raise
                time.sleep(.05)
    finally:
        tmp.unlink(missing_ok=True)


def save_json(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, indent=2))


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def seconds(values):
    h, m, s, ms = map(int, values)
    return h*3600 + m*60 + s + ms/1000


def read_timing_text(path):
    raw=Path(path).read_bytes()
    return raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')


def timing_cues(path, duration):
    data = read_timing_text(path)
    result = []
    for match in RANGE.finditer(data):
        a, b = seconds(match.groups()[:4]), seconds(match.groups()[4:])
        if not 0 <= a < b or a >= duration or b > duration + 2:
            raise ValueError(f'VideoSubFinder invalid time range {a}-{b}s')
        result.append((a, min(b, duration)))
    if not result:
        raise ValueError('VideoSubFinder found no subtitle time ranges; check source and selected region.')
    return sorted(set(result))


def format_stamp(t):
    ms = max(0, round(t*1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'


def save_srt(path, rows):
    lines = []
    for a,b,text in rows:
        if text and b>a:
            lines.append(f'{len(lines)+1}\n{format_stamp(a)} --> {format_stamp(b)}\n{text}')
    if not lines:
        raise ValueError('OCR did not recognize any subtitle text; check language and region.')
    atomic(path, '\n\n'.join(lines)+'\n')


def candidate_progress(folder, duration):
    latest = 0.0
    for p in folder.glob('*'):
        m = re.match(r'^(\d+)_(\d+)_(\d+)_(\d+)__', p.name)
        if m:
            latest = max(latest, seconds(m.groups()))
    return min(99.0, latest/max(duration,.01)*100)


def detect(cmd, folder, raw, log, duration, report):
    """Never wait on undrained stdout/stderr pipes (upstream Windows issue)."""
    folder.mkdir(parents=True, exist_ok=True)
    raw.parent.mkdir(parents=True, exist_ok=True)
    with Path(log).open('wb') as out:
        # Child inherits the bridge's process group; parent can cancel the tree.
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:
            best=-1;changed=time.monotonic()
            while proc.poll() is None:
                p = candidate_progress(folder/'RGBImages', duration)
                if p>best:best=p;changed=time.monotonic()
                if time.monotonic()-changed>110:raise RuntimeError("VideoSubFinder không tiến triển 110 giây")
                report(p/3, 'detect', 0, 0, f'VideoSubFinder: {p:.0f}% theo mốc hình đã tìm')
                time.sleep(.5)
            if proc.returncode:
                raise RuntimeError(f'VideoSubFinder exit {proc.returncode}: {log_tail(log)}')
        finally:
            if proc.poll() is None:
                proc.kill(); proc.wait()
    if not raw.is_file():
        raise RuntimeError(f'VideoSubFinder did not create timing SRT: {log_tail(log)}')
    cues = timing_cues(raw, duration)
    report(100/3, 'detect_done', 0, len(cues), f'Đã dò {len(cues)} khoảng chữ')
    return cues


def log_tail(path):
    try:
        with Path(path).open('rb') as f:
            f.seek(max(0,Path(path).stat().st_size-8192))
            text=f.read().decode('utf-8','replace')
        lines=[line.strip() for line in text.splitlines() if line.strip()]
        # Keep actual decoder errors, not thousands of progress lines.
        errors=[line for line in lines if re.search(r'error|fail|invalid|cannot|exception|not found|corrupt',line,re.I)]
        return ' | '.join((errors or lines)[-5:])[-1200:] or 'no decoder output'
    except OSError:
        return 'no decoder log'


def detect_recover(cmd, folder, raw, log, duration, report):
    """Retry the other supported VSF video backend, preserving attempt logs.
    Fall back to local OCR sampling only when neither can provide valid timing.
    A nonzero exit never publishes the possibly partial timing file.
    """
    decoders=('opencv','ffmpeg')
    preferred=next((x.removeprefix('--open_video_') for x in cmd if x.startswith('--open_video_')),'opencv')
    if preferred not in decoders:preferred='opencv'
    other=next(x for x in decoders if x!=preferred)
    errors=[]
    for n,decoder in enumerate((preferred,other)):
        attempt_log=Path(log) if n==0 else Path(log).with_name(Path(log).stem+'_retry.log')
        # New output directory prevents mixing files from the failed attempt.
        dest=folder if n==0 else folder.with_name(folder.name+'_retry')
        out=raw if n==0 else dest/raw.name
        attempt=[x for x in cmd if not x.startswith('--open_video_')]
        attempt[attempt.index('-o')+1]=str(dest);attempt[attempt.index('-ces')+1]=str(out)
        attempt.append('--open_video_'+decoder)
        if n:report(5,'detect_retry',0,0,f'VideoSubFinder lỗi; thử decoder {decoder.upper()}')
        try:
            cues=detect(attempt,dest,out,attempt_log,duration,report)
            if n:atomic(raw,read_timing_text(out))
            return cues,errors
        except (OSError,RuntimeError,ValueError) as exc:
            errors.append(f'{decoder}: {exc}')
            report(5,'detect_retry',0,0,f'Decoder {decoder.upper()} chưa hoàn tất; '+str(exc)[:200])
    return None,errors


def sample_intervals(duration,mode):
    # Sampling is a last resort; never pretend these are exact VSF boundaries.
    step={'fast':1.0,'auto':.5,'accurate':1/3}[mode]
    return [(i*step,min((i+1)*step,duration)) for i in range(math.ceil(duration/step)) if i*step<duration]


def merge_sample_rows(rows):
    # Only merge adjacent identical strings; don't bridge a blank gap or merge near-spellings.
    out=[]
    for a,b,text in rows:
        if not text:continue
        if out and out[-1][2]==text and abs(a-out[-1][1])<.001:
            out[-1]=(out[-1][0],b,text)
        else:out.append((a,b,text))
    return out


def recognize_candidates(cues, cache, read, mode, report):
    """Read one center frame; re-read weak/empty results, or 3 samples in accurate.
    Cache only completed candidates. Failed frame decoding raises, never becomes blank.
    """
    cache = Path(cache); cache.mkdir(parents=True, exist_ok=True)
    rows=[]; warnings=[]; reused=0
    for i,(a,b) in enumerate(cues):
        key=hashlib.sha256(f'{VERSION}:{a:.6f}:{b:.6f}:{mode}'.encode()).hexdigest()
        p=cache/(key+'.json'); hit=read_json(p)
        if isinstance(hit,dict) and isinstance(hit.get('text'),str) and isinstance(hit.get('score'),(int,float)) and math.isfinite(hit['score']):
            best=hit; reused+=1
        else:
            report(100/3 + (i/max(1,len(cues)))*100/3, 'ocr', i, len(cues), f'Đọc ảnh {i+1}/{len(cues)} tại {a:.1f}s')
            samples=[read(a+(b-a)*.5)]
            if mode=='accurate' or (mode=='auto' and (not samples[0][0] or samples[0][1]<.82)):
                samples.append(read(a+(b-a)*.2))
                if mode=='accurate' or not any(s[0] and s[1]>=.82 for s in samples):
                    samples.append(read(a+(b-a)*.8))
            # Prefer actual repeated text and then model score; never synthesize text.
            choices=[(unicodedata.normalize('NFC',t).strip(),float(score)) for t,score in samples if t.strip() and math.isfinite(score)]
            text,score=max(choices,key=lambda x:(sum(t==x[0] for t,_ in choices),x[1])) if choices else ('',0.0)
            best={'text':text,'score':score,'samples':len(samples),'disagree':len({t for t,_ in choices})>1}
            save_json(p,best)
        if not best['text'] or best['score']<.82 or best.get('disagree'):
            warnings.append({'start':a,'end':b,'text':best['text'],'score':best['score'],'disagree':best.get('disagree',False)})
        rows.append((a,b,best['text']))
        report(100/3 + ((i+1)/max(1,len(cues)))*100/3, 'ocr', i+1, len(cues), f'Đã OCR {i+1}/{len(cues)} khoảng chữ · cache {reused}')
    return rows, warnings, reused


def strict_video_probe(video, seconds=30):
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-err_detect','ignore_err','-threads','2','-i',str(video),'-map','0:v:0','-an','-sn','-dn','-t',str(seconds),'-f','null','-']
    try:
        subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=max(45,seconds*2))
    except subprocess.CalledProcessError as exc:
        err=(exc.stderr or b'').decode('utf-8','replace') if isinstance(exc.stderr,bytes) else str(exc.stderr)
        raise RuntimeError('Source video cannot be decoded strictly; replace damaged source or recover a separate copy. FFmpeg: '+err[-2000:]) from exc


class SampleReader:
    """Strict one-pass extraction on a regular grid. Approximate times, never
    publish incomplete frames. Instantiate lazily so fully cached OCR needs no scan.
    """
    def __init__(self,video,timing,y,width,height):
        self.video=video;self.timing=timing;self.y=y;self.width=width;self.height=height;self.tmp=None
        self.step=timing[0][1]-timing[0][0] if timing else 1.0
    def close(self):
        if self.tmp:self.tmp.cleanup();self.tmp=None
    def get(self,ts):
        import cv2
        if self.tmp is None:
            self.tmp=tempfile.TemporaryDirectory(prefix='studio_ocr737_')
            root=Path(self.tmp.name)
            vf=f'fps=1/{self.step:.9f}:start_time=0:eof_action=pass,format=yuvj444p,crop={self.width}:{self.height-self.y}:0:{self.y}:exact=1'
            cmd=['ffmpeg','-y','-hide_banner','-loglevel','error','-nostdin','-err_detect','ignore_err','-threads','2','-i',str(self.video),'-map','0:v:0','-an','-sn','-dn','-filter_threads','1','-vf',vf,'-c:v','mjpeg','-threads:v','1','-q:v','2','-start_number','0',str(root/'f_%06d.jpg')]
            try:subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=max(120,self.timing[-1][1]*2))
            except subprocess.CalledProcessError as exc:
                raise RuntimeError('Strict sampled decode failed: '+str(exc.stderr.decode('utf-8','replace') if isinstance(exc.stderr,bytes) else exc.stderr)[-2000:]) from exc
            files=sorted(root.glob('f_*.jpg'))
            if len(files)==len(self.timing)-1:
                # Durations of audio and video can differ. Only backfill with an
                # independently decoded frame from the actual final interval.
                seek=max(0.,self.timing[-1][0]-.055)
                vf=f'format=yuvj444p,crop={self.width}:{self.height-self.y}:0:{self.y}:exact=1'
                last=root/f'f_{len(files):06d}.jpg'
                subprocess.run(['ffmpeg','-y','-loglevel','error','-nostdin','-ss',str(seek),'-i',str(self.video),'-map','0:v:0','-frames:v','1','-filter_threads','1','-vf',vf,'-threads:v','1','-q:v','2',str(last)],check=True,timeout=45,stderr=subprocess.PIPE)
                if last.is_file() and last.stat().st_size>100:files.append(last)
            if len(files)<len(self.timing):raise RuntimeError(f'Incomplete sampled frames: {len(files)}/{len(self.timing)}; no complete SRT.')
        i=min(len(self.timing)-1,max(0,int(ts/self.step)))
        frame=cv2.imread(str(Path(self.tmp.name)/f'f_{i:06d}.jpg'))
        if frame is None:raise RuntimeError(f'Cannot read sampled frame {i} at {ts:.3f}s')
        return frame


def run(args, report):
    import cv2
    from backend.config import config, qconfig
    from backend.tools.hardware_accelerator import HardwareAccelerator
    from backend.tools.ocr import OcrRecogniser
    repo=Path(args.repo);video=Path(args.video);cache=Path(args.cache);cache.mkdir(parents=True,exist_ok=True)
    cap=cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError('VSE cannot open video')
    try:
        width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps=cap.get(cv2.CAP_PROP_FPS);count=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if width<=0 or height<=0 or not math.isfinite(fps) or fps<=0 or count<=0:
            raise RuntimeError('Invalid video dimensions or timing')
        duration=float(args.duration) if args.duration>0 else count/fps
        accel=HardwareAccelerator.instance();accel.set_enabled(config.hardwareAcceleration.value and not __import__("cpu738").enabled())
        cuda=bool(accel.has_cuda()) and not __import__("cpu738").enabled()
        # Upstream auto uses a large detector even when OCR is CPU-only.
        actual='fast' if args.mode=='auto' and not cuda else args.mode
        qconfig.set(config.mode, actual, save=True)
        model_key=f'{actual}-{int(cuda)}'
        cache=cache/model_key;cache.mkdir(parents=True,exist_ok=True)
        y=int(height*.64) if args.region=='bottom' else 0
        raw=cache/'timing.srt';timing=None;detect_errors=[];sampled=False
        if getattr(args,"direct",False):
            sampled=True
            timing=sample_intervals(duration,args.mode)
            report(100/3,'detect_done',0,len(timing),f'Paddle trực tiếp · {len(timing)} ảnh, bỏ qua VSF')
        elif raw.is_file():
            try:timing=timing_cues(raw,duration)
            except (OSError,ValueError):raw.unlink(missing_ok=True)
        if timing is None:
            folder=video.parent/'vsf734';generated=folder/'raw_vsf.srt';folder.mkdir(exist_ok=True)
            import platform
            osname=platform.system();relative={'Windows':('windows','VideoSubFinderWXW.exe'),'Linux':('linux','VideoSubFinderCli.run'),'Darwin':('macos','VideoSubFinderCli')}[osname]
            binary=repo/'backend'/'subfinder'/relative[0]/relative[1]
            if osname!='Windows':binary.chmod(0o775)
            if not binary.is_file():raise RuntimeError('VideoSubFinder binary missing; reinstall VSE.')
            cores=max(1,min(8,(os.cpu_count() or 4)-2))
            if __import__("cpu738").enabled():cores=__import__("cpu738").inference_threads()
            cmd=[str(binary),'-c','-r','-i',str(video),'-o',str(folder),'-ces',str(generated),'-te',str(1-y/height),'-be','0','-le','0','-re','1','-nthr',str(cores)]
            if cuda:cmd+=['--use_cuda']
            if osname=='Windows':cmd+=['-nocrthr',str(cores)]
            else:cmd+=['-dsi']
            cmd+=[f'--open_video_{config.videoSubFinderDecoder.value.value.lower()}']
            timing,detect_errors=detect_recover(cmd,folder,generated,Path(args.vsf_log),duration,report)
            if timing is not None:
                atomic(raw,read_timing_text(generated))
            else:
                # Both VSF backends failed. Check the first source interval with
                # strict video-only decoding before thousands of OCR attempts.
                # A broken audio track alone does not block screen OCR.
                strict_video_probe(video, min(duration,60.0))
                sampled=True
                timing=sample_intervals(duration,args.mode)
                report(100/3,'detect_done',0,len(timing),f'Dò VSF thất bại; OCR lấy mẫu {len(timing)} ảnh. Mốc gần đúng, có thể thiếu câu ngắn.')
        elif not sampled:
            report(100/3,'detect_done',0,len(timing),f'Dùng {len(timing)} khoảng chữ đã lưu')
        report(100/3,'model',0,len(timing),f'Nạp PaddleOCR {actual} · '+('CUDA' if cuda else 'CPU'))
        recognizer=OcrRecogniser();recognizer.hardware_accelerator=accel
        from ocr_compat737 import configure, explain
        configure(recognizer,accel)
        sampler=SampleReader(video,timing,y,width,height) if sampled else None
        image_cache={}
        def read(ts):
            if sampler is not None:
                cropped=sampler.get(ts)
            else:
                cropped=seek_crop(ts)
            ident=hashlib.sha256(cropped.tobytes()).digest()
            if ident in image_cache:return image_cache[ident]
            try:
                _, texts=recognizer.predict(cropped)
            except Exception as exc:
                err=explain(exc)
                if err is exc:raise
                raise err from exc
            parts=[(str(t).strip(),float(score)) for t,score in texts if str(t).strip() and math.isfinite(float(score)) and float(score)>=.45]
            result=(' '.join(t for t,_ in parts),min(s for _,s in parts)) if parts else ('',0.0)
            if len(image_cache)>=2048:image_cache.clear()
            image_cache[ident]=result
            return result
        def seek_crop(ts):
            if not cap.set(cv2.CAP_PROP_POS_MSEC,ts*1000):raise RuntimeError(f'Cannot seek video at {ts:.3f}s')
            ok,frame=cap.read()
            if not ok or frame is None:raise RuntimeError(f'Cannot decode image at {ts:.3f}s')
            got=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
            if got>0 and abs(got-ts)>max(.25,2/fps):raise RuntimeError(f'Unexpected decoded timestamp {got:.3f}s for {ts:.3f}s')
            return frame[y:height,:width]
        try:
            rows,warnings,reused=recognize_candidates(timing,cache/('sample_cues737' if sampled else 'cues'),read,'fast' if sampled else args.mode,report)
        except Exception as exc:
            save_json(Path(args.quality_report),{'engine':VERSION,'timing_mode':'sampled_approximate' if sampled else 'vsf','detector_errors':detect_errors,'error':str(exc),'complete':False})
            raise RuntimeError(f'OCR không đọc được ảnh nguồn: {exc}. '+('VSF: '+' | '.join(detect_errors) if detect_errors else '')) from exc
        finally:
            if sampler:sampler.close()
        recognized=sum(bool(t) for _,_,t in rows)
        if sampled:rows=merge_sample_rows(rows)
        report(85,'write',len(timing),len(timing),'Đang tạo SRT và báo cáo OCR')
        # Preserve the actual timing intervals, including gaps. No fuzzy merge of different words.
        save_json(Path(args.quality_report),{'engine':VERSION,'requested_mode':args.mode,'model_mode':actual,'device':'cuda' if cuda else 'cpu','candidates':len(timing),'recognized':recognized,'output_cues':sum(bool(t) for _,_,t in rows),'cached':reused,'uncertain':warnings,'timing_mode':'sampled_approximate' if sampled else 'vsf','detector_errors':detect_errors,'note':('Local OCR sampling; short subtitles may be missed and timings are approximate.' if sampled else 'VSF timing candidates + OCR; not word-perfect. Blank/low confidence cues are reported.')})
        save_srt(video.with_suffix('.srt'),rows)
        report(100,'done',len(timing),len(timing),'Hoàn tất OCR lấy mẫu (mốc gần đúng)' if sampled else 'Hoàn tất VSE OCR')
    finally:
        cap.release()
