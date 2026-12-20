"""Local dual-track subtitle extraction. Keep screen text and speech separate.
VSE is a separately installed upstream engine; optional Tesseract is a local fallback.
"""
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import unicodedata

from config import check_cancelled, RenderCancelledError, run_cancellable_subprocess
from batch731 import atomic_copy, plain_text, valid_cues
from media733 import MediaReadError, inspect_media, stderr_text

BASE=Path(__file__).resolve().parent
VSE_LOCK=threading.Lock()
OCR_LOCK=threading.Semaphore(2)
TRACK_FILES={'screen':('source_screen.srt','source_screen.txt'), 'speech':('loi_thoai_goc.srt','loi_thoai_goc.txt'), 'embedded':('source_embedded.srt','source_embedded.txt')}
REPORT='subtitle_report732.json'
MODES={'auto','screen','speech','both'}
ENGINES={'auto','vse','tesseract','gemini','smart','paddle','raster'}
QUALITY={'fast','balanced','accurate'}


def atomic_json(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(uuid4().hex+'.part')
    try:
        tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
    finally:tmp.unlink(missing_ok=True)


def read_json(p,default=None):
    try:return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError,ValueError):return default


def fingerprint(video):
    v=Path(video);s=v.stat()
    # Source identity includes short byte samples; no expensive whole-video hash.
    h=hashlib.sha256()
    with v.open('rb') as f:
        h.update(f.read(65536));f.seek(max(0,s.st_size-65536));h.update(f.read(65536))
    return [s.st_size,s.st_mtime_ns,h.hexdigest()]


def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def normalized(text):return ' '.join(unicodedata.normalize('NFC',str(text)).split())


def write_srt(cues,path,duration):
    from script_generator import _format_srt_timestamp
    clean=[]
    for c in sorted(cues,key=lambda x:(x['start'],x['end'])):
        a,b=float(c['start']),float(c['end']);t=str(c['text']).strip()
        if not math.isfinite(a) or not math.isfinite(b) or not t or b<=0 or a>=duration:continue
        a=max(0,a);b=min(duration,b)
        if b-a<.02:continue
        clean.append({'start':a,'end':b,'text':t})
    if not clean:raise ValueError('Không tìm thấy phụ đề hợp lệ trong nguồn này.')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(uuid4().hex+'.part')
    try:
        tmp.write_text('\n\n'.join(f"{i}\n{_format_srt_timestamp(c['start'])} --> {_format_srt_timestamp(c['end'])}\n{c['text']}" for i,c in enumerate(clean,1))+'\n',encoding='utf-8')
        valid_cues(tmp,duration);tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
    return clean


def vse_paths():
    env=BASE/'.venv_vse';py=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python');repo=BASE/'vendor'/'vse732'
    from setup_subtitles732 import VSE_COMMIT
    try:ready=py.is_file() and (repo/'backend/main.py').is_file() and (env/'studio_vse.ready').read_text(encoding="utf-8").strip()==VSE_COMMIT
    except OSError:ready=False
    return py,repo,ready


def local_status():
    py,repo,ready=vse_paths()
    return {'vse':bool(ready),'tesseract':bool(shutil.which('tesseract'))}


@contextmanager
def acquired(lock,stop):
    while not lock.acquire(timeout=.2):check_cancelled(stop)
    try:check_cancelled(stop);yield
    finally:lock.release()


def stop_tree(proc):
    if proc.poll() is not None:return
    if os.name=='nt':
        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    else:
        try:os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    if proc.poll() is None:proc.kill()
    proc.wait(timeout=10)


def run_vse(video,work,duration,lang,quality,region,stop=None,cb=None,direct=False):
    from script_generator import parse_srt_file
    py,repo,ready=vse_paths()
    if not ready:raise ValueError('Chưa cài VSE Offline. Bấm Cài đặt trong mục Phụ thuộc hoặc chạy setup_subtitles_offline.bat.')
    if not str(repo).isascii() or any(c.isspace() for c in str(repo)):
        raise ValueError('VSE cần thư mục Studio không dấu, không khoảng trắng (vd D:/auto_movie_review).')
    langs={'vi':'vi','en':'en','ja':'japan','zh':'ch','zh-tw':'chinese_cht','ko':'korean'}
    if lang not in langs:raise ValueError('Chọn ngôn ngữ chữ trên màn hình cho VSE.')
    mode={'fast':'fast','balanced':'auto','accurate':'accurate'}[quality]
    work.mkdir(parents=True,exist_ok=True)
    if cb:cb(0,'VSE · chờ lượt OCR cục bộ (tối đa 1 tiến trình VSE)')
    from cpu738 import slot
    with acquired(VSE_LOCK,stop), slot(stop):
        if cb:cb(0,'VSE · chuẩn bị nguồn và cache')
        parent=repo/'studio_input';parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent,prefix='sub_') as td:
            stage=Path(td);src=Path(video);clip=stage/(stage.name+src.suffix.lower())
            try:os.link(src,clip)
            except OSError:shutil.copyfile(src,clip)
            check_cancelled(stop)
            progress=stage/'progress.json';log=work/'vse.log';vsf_log=work/'vse_vsf734.log'
            cache_key=hashlib.sha256(json.dumps([fingerprint(video),lang,quality,region,'direct742' if direct else 'vsf742'],ensure_ascii=False).encode()).hexdigest()
            cache=work/'vse_cache734'/cache_key;cache.mkdir(parents=True,exist_ok=True)
            quality_report=work/'vse_quality734.json';quality_report.unlink(missing_ok=True)
            vsf_log.unlink(missing_ok=True)
            args=[str(py),'-u',str(BASE/'vse_bridge732.py'),'--repo',str(repo),'--video',str(clip),'--progress',str(progress),'--lang',langs[lang],'--mode',mode,'--region',region,'--duration',str(duration),'--cache',str(cache),'--vsf-log',str(vsf_log),'--quality-report',str(quality_report)]
            if direct:args.extend(['--direct','1'])
            start=time.monotonic();last_activity=start;last_progress=start;last_beat=0;last_state=None;last_sizes=None
            retry_log=work/'vse_vsf734_retry.log';retry_log.unlink(missing_ok=True)
            with log.open('wb') as f:
                kw={'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=='nt' else {'start_new_session':True}
                proc=subprocess.Popen(args,cwd=repo,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,**kw)
                try:
                    while proc.poll() is None:
                        check_cancelled(stop);now=time.monotonic()
                        state=read_json(progress,{}) or {};pct=float(state.get('percent',0));phase=state.get('phase','init')
                        msg=state.get('message','Đang khởi động VSE')
                        # Only real changes count as progress (not rewriting an identical heartbeat).
                        sizes=tuple(p.stat().st_size if p.exists() else 0 for p in (log,vsf_log,retry_log))
                        if state!=last_state or sizes!=last_sizes:last_activity=now
                        if state!=last_state:last_progress=now
                        idle=now-(last_activity if phase in ('init','detect','detect_retry') else last_progress)
                        if now-start>max(1800,duration*6):raise TimeoutError('VSE quá thời gian; giữ cache. Xem vse.log và vse_vsf734.log.')
                        # VSF may legitimately be quiet over scenes without text; allow longer.
                        limit=600 if phase in ('init','detect','detect_retry') else 300
                        if idle>limit:raise TimeoutError(f'VSE không có tiến triển mới trong {int(idle)} giây ({phase}); giữ cache. Xem vse.log và vse_vsf734.log.')
                        if cb and (state!=last_state or now-last_beat>=15):
                            note=f' · {int(now-start)}s' + (f' · chưa có tiến triển mới {int(idle)}s' if idle>=60 else '')
                            cb(max(0,min(1,pct/100)),f'VSE · {msg}{note}');last_beat=now
                        last_state=state;last_sizes=sizes
                        time.sleep(.3)
                    check_cancelled(stop)
                    if proc.returncode:
                        from vse_fast734 import log_tail
                        # Put decoder errors first; keep full diagnostics in the project.
                        qc=read_json(quality_report,{}) or {}
                        why=qc.get('error') or log_tail(log)
                        ds=qc.get('detector_errors') or [log_tail(p) for p in (vsf_log,retry_log) if p.is_file()]
                        raise ValueError(f'VSE lỗi mã {proc.returncode}: {why}; '+ ' | '.join(str(x) for x in ds)+' · xem vse.log / vse_vsf734*.log.')
                finally:
                    if proc.poll() is None:stop_tree(proc)
            out=clip.with_suffix('.srt')
            if not out.is_file():raise ValueError('VSE không xuất SRT; kiểm tra vùng chữ và ngôn ngữ. Xem vse.log.')
            return parse_srt_file(out)


def sample_cues(rows,duration,step):
    """No bridge across a confirmed blank sample. Times are sampled estimates."""
    cues=[];active=None
    for ts,text in rows:
        text=normalized(text);ts=float(ts)
        if active and (not text or text!=active['text'] or ts-active['last']>step*1.5):
            active['end']=min(duration,active['last']+step,ts);active.pop('last');cues.append(active);active=None
        if text:
            if active:active['last']=ts
            else:active={'start':ts,'end':ts,'last':ts,'text':text}
    if active:
        active['end']=min(duration,active.pop('last')+step);cues.append(active)
    return [c for c in cues if c['end']>c['start']]


def tesseract_batch(paths,lang,stop):
    codes={'vi':'vie','en':'eng','ja':'jpn','zh':'chi_sim','zh-tw':'chi_tra','ko':'kor'}
    code=codes[lang];exe=shutil.which('tesseract')
    if not exe:raise ValueError('Chưa cài Tesseract; ưu tiên cài VSE Offline.')
    with tempfile.TemporaryDirectory() as td:
        lst=Path(td)/'frames.txt';lst.write_text('\n'.join(str(x.resolve()) for x in paths)+'\n',encoding='utf-8')
        out=run_cancellable_subprocess([exe,str(lst),'stdout','-l',code,'--psm','6','tsv'],cancel_event=stop,timeout=max(60,len(paths)*10),text=True)
    pages={i:[] for i in range(len(paths))}
    reader=csv.DictReader(io.StringIO(out.stdout),delimiter='\t')
    # TSV must contain a page marker for every input (blank is a valid result).
    seen=set()
    for row in reader:
        try:
            page=int(row['page_num'])-1;level=int(row['level'])
            if page not in pages:continue
            seen.add(page)
            if level!=5:continue
            txt=(row.get('text') or '').strip();conf=float(row['conf'])
            if txt and conf>=0:pages[page].append((txt,conf))
        except (KeyError,ValueError,TypeError):continue
    if seen!=set(pages):raise ValueError('Tesseract thiếu kết quả trang; không đánh dấu các ảnh thiếu là trống.')
    return [normalized(' '.join(t for t,c in pages[i])) if pages[i] and sum(c for _,c in pages[i])/len(pages[i])>=40 else '' for i in range(len(paths))]


def run_tesseract(video,work,duration,lang,quality,region,stop=None,cb=None):
    from hardsub731 import sample_frames
    step={'fast':.75,'balanced':.5,'accurate':.25}[quality]
    from cpu738 import slot
    with acquired(OCR_LOCK,stop),slot(stop):
        frames=sample_frames(video,work,duration,step,region=='full',stop)
        if not frames:raise ValueError('Không trích được ảnh OCR.')
        # Exact image hashes only: do not discard visually similar Vietnamese accents.
        cache_dir=work/'tesseract_cache';cache_dir.mkdir(exist_ok=True);rows=[]
        for start in range(0,len(frames),32):
            check_cancelled(stop);batch=frames[start:start+32];keys=[hashlib.sha256((lang+'|tsv732-v2|').encode()+p.read_bytes()).hexdigest() for _,p in batch]
            found={};miss={}
            for k,(_,p) in zip(keys,batch):
                cached=read_json(cache_dir/(k+'.json'))
                if isinstance(cached,str):found[k]=cached
                else:miss[k]=p
            if miss:
                data=tesseract_batch(list(miss.values()),lang,stop)
                for k,t in zip(miss,data):found[k]=t;atomic_json(cache_dir/(k+'.json'),t)
            rows.extend((ts,found[k]) for k,(ts,_) in zip(keys,batch))
            if cb:cb((start+len(batch))/len(frames),f'OCR cục bộ {start+len(batch)}/{len(frames)} ảnh (gồm cache)')
        return sample_cues(rows,duration,step)


def local_screen(video,work,duration,lang='vi',quality='balanced',engine='auto',region='bottom',stop=None,cb=None,llm_cfg=None):
    if getattr(llm_cfg,'offline_pipeline',False) and engine=='gemini':engine='auto'
    if engine in ('smart','paddle','raster'):
        from screen742 import acquire
        return acquire(video,work,duration,lang,quality,engine,region,stop,cb)
    if lang=='auto':lang='vi'
    status=local_status()
    chosen=engine
    if chosen=='auto':chosen='vse' if status['vse'] else 'tesseract' if status['tesseract'] else 'vse'
    if chosen=='gemini':
        from script_generator import _extract_hardsub_ocr_cues,_has_any_llm_key
        if not _has_any_llm_key(llm_cfg):raise ValueError('Chưa có API key cho chế độ Gemini OCR.')
        return _extract_hardsub_ocr_cues(video,work,llm_cfg,cancel_event=stop,progress_cb=cb), 'Gemini OCR (lấy mẫu thưa)'
    if chosen=='vse':
        try:
            cues=run_vse(video,work,duration,lang,quality,region,stop,cb)
            if not cues:raise ValueError('VSE không tìm thấy chữ hợp lệ.')
            qc=read_json(work/'vse_quality734.json',{}) or {}
            return cues,('VSE / PaddleOCR (lấy mẫu, mốc gần đúng)' if qc.get('timing_mode')=='sampled_approximate' else 'VSE / PaddleOCR')
        except RenderCancelledError:raise
        except Exception as exc:
            check_cancelled(stop)
            from source738 import deterministic
            if deterministic(exc) or engine!='auto' or not status['tesseract']:raise
            if cb:cb(0,'VSE chưa hoàn tất; thử Tesseract cục bộ, không gọi Gemini.')
            return run_tesseract(video,work,duration,lang,quality,region,stop,cb),'Tesseract dự phòng (mốc lấy mẫu)' 
    if chosen=='tesseract':return run_tesseract(video,work,duration,lang,quality,region,stop,cb),'Tesseract (mốc lấy mẫu)'
    raise ValueError('Bộ OCR không hợp lệ.')


def extract(video,project,duration,opts,*,speech_fn,embedded_fn,llm_cfg=None,existing=None,stop=None,cb=None):
    """Returns complete/partial track artifacts, never commits a failed replacement."""
    video=Path(video);project=Path(project);work=project/'_subtitle732';work.mkdir(exist_ok=True)
    mode=opts.get('subtitle_mode','auto');quality=opts.get('subtitle_quality','balanced');engine=opts.get('subtitle_ocr','auto');region=opts.get('subtitle_region','bottom')
    if mode not in MODES or quality not in QUALITY or engine not in ENGINES or region not in ('bottom','full'):raise ValueError('Thiết lập phụ đề không hợp lệ.')
    lang=opts.get('subtitle_screen_lang','vi');speech_lang=opts.get('dialogue_lang','auto');track=int(opts.get('audio_track') or 0)
    if lang not in ('auto','vi','en','ja','zh','zh-tw','ko') or not 0<=track<=31:raise ValueError('Ngôn ngữ/rãnh không hợp lệ.')
    embedded_lang=opts.get('subtitle_embedded_lang',lang)
    if embedded_lang not in ('auto','vi','en','ja','zh','zh-tw','ko','fr','de','es','ru','it','pt','th','id'):
        raise ValueError('Ngôn ngữ phụ đề nhúng không hợp lệ.')
    src=fingerprint(video);force=bool(opts.get('subtitle_force'));manifest_path=work/'manifest.json'
    manifest=read_json(manifest_path,{}) or {};manifest=manifest if isinstance(manifest,dict) and isinstance(manifest.get("tracks"),dict) and manifest.get('source')==src else {'source':src,'tracks':{}}
    tracks=manifest.setdefault('tracks',{});errors={};results={};original_errors=[]
    last_progress=[0.0]
    guard=threading.RLock(); parallel_progress={}
    def progress(n,msg):
        check_cancelled(stop)
        with guard:
            last_progress[0]=max(last_progress[0],min(1,n))
            if cb:cb(last_progress[0],msg)
    def execute(kind,start,end):
        names=TRACK_FILES[kind];dest=project/names[0];txt=project/names[1]
        sig={'screen':[lang,quality,engine,region], 'speech':[speech_lang,quality,str(opts.get('whisper_model','small')),track,opts.get('names',[])], 'embedded':[embedded_lang]}[kind]
        if kind=="screen" and opts.get("_prefer_screen742"):sig=sig+["743.5"]
        if kind=="speech" and opts.get("_prefer_screen742"):sig=sig+["743.5"]
        old=tracks.get(kind,{})
        if not isinstance(old,dict):old={}
        selected_language=old.get('language',embedded_lang)
        def localcb(n,msg):
            n=max(0,min(1,n))
            if mode=='both':
                with guard:
                    parallel_progress[kind]=max(n,parallel_progress.get(kind,0))
                    progress(.03+.91*sum(parallel_progress.values())/2,f'{kind}: {msg}')
            else:progress(start+(end-start)*n,msg)
        try:
            if not force and old.get('settings')==sig and dest.is_file() and old.get('sha256')==digest(dest):
                cues=valid_cues(dest,duration);label=old.get('engine',kind);localcb(1,f'Dùng {kind} đã lưu ({len(cues)} dòng)')
            else:
                from cpu738 import enabled, slot
                if enabled() and kind in ('screen','speech'):
                    from source738 import ensure
                    with slot(stop):ensure(video,project,'video' if kind=='screen' else 'audio',0 if kind=='screen' else track,stop)
                if kind=='screen':
                    from cpu738 import stage
                    with stage('OCR'):
                        try:
                            cues,label=local_screen(video,work,duration,lang,quality,engine,region,stop,localcb,llm_cfg)
                        except RenderCancelledError:raise
                        except Exception as exp:
                            from source738 import deterministic
                            if engine!='vse' or not opts.get('_prefer_screen742') or deterministic(exp):raise
                            check_cancelled(stop)
                            localcb(.01,"VideoSubFinder thất bại · chuyển sang đọc trực tiếp")
                            cues,label=local_screen(video,work,duration,lang,quality,'smart',region,stop,localcb,llm_cfg)
                            label+=' · dự phòng sau VSE' 
                elif kind=='embedded':
                    cues=embedded_fn(video,work,stop,embedded_lang);label='Phụ đề nhúng'
                    selected_language=next((c.get('language') for c in cues if c.get('language')),embedded_lang)
                else:
                    tmp=work/'speech';tmp.mkdir(exist_ok=True)
                    from cpu738 import stage
                    with stage('ASR'):
                        res=speech_fn(video,tmp,whisper_model=opts.get('whisper_model','small'),language=None if speech_lang=='auto' else speech_lang,progress_cb=localcb,cancel_event=stop,speech_only=True,track=track,names=opts.get('names',()),subtitle_quality=quality,checkpoint_dir=work/'asr_cache')
                    cues=valid_cues(res['srt_path'],duration);label=res['source']
                check_cancelled(stop);cues=write_srt(cues,dest,duration)
                with guard:
                    tracks[kind]={'settings':sig,'sha256':digest(dest),'engine':label,'count':len(cues)}
                    if kind=='screen' and label.startswith('VSE'):
                        qc=read_json(work/'vse_quality734.json',{}) or {}
                        if qc.get('engine')=='vsf734-v1':tracks[kind]['ocr_quality']=qc
                    if kind=='speech':
                        tracks[kind]['language']=res.get('language') or speech_lang
                        if isinstance(res.get('asr_quality'),dict):tracks[kind]['asr_quality']=res['asr_quality']
                        if isinstance(res.get('audio_details'),dict):tracks[kind]['audio_details']=res['audio_details']
                    if kind=='embedded':tracks[kind]['language']=selected_language
                    atomic_json(manifest_path,manifest)
            plain_text(cues,txt);results[kind]={'srt':dest.name,'text':txt.name,'count':len(cues),'engine':label}
            if kind=='screen' and tracks.get(kind,{}).get('ocr_quality'):
                results[kind]['ocr_quality']=tracks[kind]['ocr_quality']
            if kind=='speech':
                if tracks.get(kind,{}).get('language'):results[kind]['language']=tracks[kind]['language']
                if tracks.get(kind,{}).get('asr_quality'):results[kind]['asr_quality']=tracks[kind]['asr_quality']
                if tracks.get(kind,{}).get('audio_details'):results[kind]['audio_details']=tracks[kind]['audio_details']
            if kind=='embedded':results[kind]['language']=selected_language
            localcb(1,f"Hoàn thành {kind}: {len(cues)} dòng")
            return dest
        except RenderCancelledError:raise
        except Exception as e:
            check_cancelled(stop)
            if isinstance(e,KeyError) or (kind=='screen' and engine=='gemini'):
                from studio_models import safe_error
                detail=safe_error(e)
            elif isinstance(e,subprocess.CalledProcessError):
                stderr=e.stderr or b''
                detail=(stderr.decode('utf-8','replace') if isinstance(stderr,bytes) else str(stderr)).strip()[-450:] or f'Bộ giải mã trả mã {e.returncode}'
            else:detail=str(e)[:4000] if isinstance(e,MediaReadError) or kind=='screen' else str(e)[:450]
            if kind in ('screen','speech'):
                from cpu738 import enabled
                if enabled():
                    from source738 import remember
                    remember(video,project,'video' if kind=='screen' else 'audio',0 if kind=='screen' else track,e)
            with guard:
                errors[kind]=f'{type(e).__name__}: {detail}';original_errors.append(e)
                localcb(1,errors[kind][:700])
            return None
    primary=None;primary_kind=None
    # Preserve explicitly imported text. For both, still acquire screen and audio separately.
    if existing and Path(existing).is_file() and not force:
        try:
            valid_cues(existing,duration)
            # If this SRT was produced from a failed screen+speech extraction, retry missing screen
            # rather than accepting its fallback audio as an externally supplied subtitle.
            prev=read_json(project/REPORT,{}) or {}
            prev_kind=prev.get('primary');old_track=tracks.get(prev_kind,{})
            retry_generated=(prev.get('source')==src and not prev.get('complete',True)
                             and prev_kind in ('screen','speech','embedded')
                             and old_track.get('sha256')==digest(existing))
            if not retry_generated and not opts.get('_prefer_screen742'):primary=Path(existing);primary_kind='existing'
        except ValueError:pass
    if mode=='auto':
        if primary is None:
            primary=execute('embedded',.03,.12);primary_kind='embedded' if primary else None
            # An absent embedded track is not a failure of Auto.
            errors.pop('embedded',None)
        if primary_kind=='embedded' and opts.get('_prefer_screen742') and re.search(r'viet[ _-]*sub',video.name,re.I):
            # Keep the text fallback if a likely Vietnamese hardsub cannot be verified.
            from audit741 import looks_vi
            embedded=valid_cues(primary,duration)
            if not looks_vi(embedded) and results['embedded'].get('language')!='vi':
                screen=execute('screen',.12,.72)
                if screen and looks_vi(valid_cues(screen,duration)):
                    primary=screen;primary_kind='screen'
        # Explicit dubbed markers avoid a full OCR pass on dubbed episodes with logos.
        from ocr743 import fold
        title743=fold(video.stem)
        dubbed743=opts.get('_prefer_screen742') and any(k in title743 for k in ("longtieng","thuyetminh","vietdub")) and "vietsub" not in title743
        if primary is None and dubbed743:
            primary=execute('speech',.12,.78);primary_kind='speech' if primary else None
        if primary is None and (opts.get('_prefer_screen742') or re.search(r'vietsub|engsub|(?:viet|eng|sub)[\s_-]*sub',str(opts.get('title') or video.stem),re.I)):
            primary=execute('screen',.12,.72);primary_kind='screen' if primary else None
        if primary is None and not dubbed743:
            primary=execute('speech',.15,.94);primary_kind='speech' if primary else None
        required=[primary_kind] if primary_kind else ['speech']
    else:
        required=['screen','speech'] if mode=='both' else [mode]
        if mode=='both':
            from cpu738 import pair
            screen,speech=pair(lambda:execute('screen',.03,.51),lambda:execute('speech',.52,.94),stop)
            if primary is None:
                if opts.get("_prefer_screen742") and screen and speech:
                    from audit741 import looks_vi
                    if looks_vi(valid_cues(speech,duration)) and not looks_vi(valid_cues(screen,duration)):
                        primary=speech;primary_kind="speech"
            if primary is None:
                primary=screen or speech;primary_kind='screen' if screen else 'speech' if speech else None
        else:
            kind=required[0];got=execute(kind,.03,.94)
            if primary is None and got:primary=got;primary_kind=kind

    complete=bool(primary) and (mode=='auto' or all(k in results for k in required))
    if mode=='auto' and 'screen' in errors and not (opts.get('_prefer_screen742') and primary_kind in ('speech','embedded')):complete=False # speech exists, requested screen still missing
    alignment=[]
    if 'screen' in results and 'speech' in results:
        a=valid_cues(project/results['screen']['srt'],duration);b=valid_cues(project/results['speech']['srt'],duration)
        alignment=compare_tracks(a,b)
    report={'source':src,'mode':mode,'quality':quality,'complete':complete,'primary':primary_kind,'tracks':results,'errors':errors,'alignment':alignment,'approximate_screen_timing':'lấy mẫu' in results.get('screen',{}).get('engine','') or results.get('screen',{}).get('ocr_quality',{}).get('timing_mode')=='sampled_approximate','note':'OCR và ASR là hai nguồn khác nhau. Không sửa bản dịch thành lời gốc. Mốc OCR có sai số; các khoảng chưa khớp không phải kết luận sai chữ.'}
    if errors or primary is None:
        try:report['media']=inspect_media(video,stop)
        except MediaReadError as e:report['media']={'probe_error':str(e)}
    atomic_json(project/REPORT,report)
    if primary is None:
        if any(isinstance(e,MediaReadError) for e in original_errors):
            raise MediaReadError('Không lấy được phụ đề. '+'; '.join(f'{k}: {v[:250]}' for k,v in errors.items())+' · Xem subtitle_report732.json để biết chi tiết.')
        if original_errors:raise original_errors[-1]
        raise ValueError('Không lấy được phụ đề; xem subtitle_report732.json.')
    return {'primary':primary,'primary_kind':primary_kind,'complete':complete,'tracks':results,'errors':errors,'report':REPORT}


def compare_tracks(screen,speech):
    """Timing-only links. Text differences may simply be translation."""
    from bisect import bisect_left
    speech=sorted(speech,key=lambda x:x['start']);starts=[x['start'] for x in speech];out=[];left=0
    for a in screen:
        while left<len(speech) and speech[left]['end']<=a['start']:left+=1
        right=bisect_left(starts,a['end']);matches=[i+1 for i in range(left,right) if speech[i]['end']>a['start']]
        out.append({'screen_start':a['start'],'screen_end':a['end'],'speech_ids':matches,'status':'overlap' if matches else 'no_overlap'})
    return out


def extra_dialogue(video,project,primary):
    """Add separately captured speech/screen evidence only for the same source.
    Do not double-count exact overlapping text or infer a speaker.
    """
    from script_generator import parse_srt_file
    p=Path(project);m=read_json(p/'_subtitle732'/'manifest.json',{}) or {}
    if not m.get('tracks') or not Path(video).is_file() or m.get('source')!=fingerprint(video):return []
    result=[]
    for kind in ('screen','speech'):
        f=p/TRACK_FILES[kind][0];t=m.get('tracks',{}).get(kind,{})
        if not f.is_file() or t.get('sha256')!=digest(f):continue
        for c in parse_srt_file(f):
            same=any(normalized(x['text']).casefold()==normalized(c['text']).casefold() and x['start']<c['end'] and c['start']<x['end'] for x in primary)
            if not same:result.append({**c,'text':('Lời nghe: ' if kind=='speech' else 'Chữ màn hình: ')+c['text']})
    return result


def listen_cached(engine,pcm,kwargs,progress,stop,cache_dir,identity,quality):
    """Word-timed ASR in bounded windows; cache only completed windows.
    Accurate mode checks low-confidence windows a second time, reporting disagreements.
    No language-model rewriting of the recognized words.
    """
    from types import SimpleNamespace as NS
    from difflib import SequenceMatcher
    cache_dir=Path(cache_dir);cache_dir.mkdir(parents=True,exist_ok=True)
    rate=16000;window=120*rate;result=[];detected=kwargs.get('language','');uncertain=[]
    base=hashlib.sha256(json.dumps([identity,kwargs,quality,'asr732-v1'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    def decode(left,right,kw):
        stream,info=engine.transcribe(pcm[left:right],**kw);rows=[]
        for seg in stream:
            check_cancelled(stop)
            row={'start':float(seg.start),'end':float(seg.end),'text':str(seg.text),'words':[],
                 'logprob':float(getattr(seg,'avg_logprob',0) or 0),'nospeech':float(getattr(seg,'no_speech_prob',0) or 0),'compression':float(getattr(seg,'compression_ratio',0) or 0)}
            for w in getattr(seg,'words',[]) or []:
                if w.start is not None and w.end is not None:row['words'].append({'word':str(w.word),'start':float(w.start),'end':float(w.end),'prob':float(getattr(w,'probability',1) or 0)})
            rows.append(row)
        return rows,getattr(info,'language','') or ''
    def checkpoint_ok(saved):
        if not isinstance(saved,dict) or not isinstance(saved.get("rows"),list):return False
        try:
            def span(v):
                return isinstance(v,dict) and all(isinstance(v.get(k),(float,int)) and math.isfinite(v[k]) for k in ("start","end")) and v["end"]>=v["start"]
            return all(span(r) and isinstance(r.get("text"),str) and isinstance(r.get("words"),list) and all(span(w) and isinstance(w.get("word"),str) for w in r["words"]) for r in saved["rows"])
        except (ValueError,TypeError,KeyError):return False
    def suspicious(rows):
        return any(r['logprob']<-.95 or r['compression']>2.4 or r['nospeech']>.65 or (r['words'] and sum(w['prob'] for w in r['words'])/len(r['words'])<.55) for r in rows)
    def score(rows):
        if not rows:return -10
        return sum(r['logprob']-max(0,r['compression']-2.4)-r['nospeech'] for r in rows)/len(rows)
    for index in range(0,len(pcm),window):
        check_cancelled(stop);left=max(0,index-2*rate);right=min(len(pcm),index+window+2*rate)
        cache=cache_dir/f'{base}_{index//window:05d}.json';saved=read_json(cache)
        if not checkpoint_ok(saved):
            kw=dict(kwargs);kw['condition_on_previous_text']=False
            if detected:kw['language']=detected
            rows,lg=decode(left,right,kw);warning=''
            if suspicious(rows):
                warning='low_confidence'
                if quality=='accurate':
                    second,lg2=decode(left,right,dict(kw,beam_size=3,temperature=0.0))
                    a=' '.join(r['text'] for r in rows);b=' '.join(r['text'] for r in second)
                    sim=SequenceMatcher(None,normalized(a).casefold(),normalized(b).casefold(),autojunk=False).ratio()
                    # High agreement plus better evidence: prefer the better decode. Disagreement stays flagged.
                    if sim>=.75 and second and score(second)>score(rows)+.1:rows=second;lg=lg2 or lg
                    warning='second_pass_agreement' if sim>=.85 else 'second_pass_disagreement'
            saved={'rows':rows,'lang':lg,'warning':warning};atomic_json(cache,saved)
        if not detected and saved['rows']:detected=saved.get('lang','')
        if saved.get('warning'):uncertain.append({'start':index/rate,'end':min(len(pcm),index+window)/rate,'status':saved['warning']})
        offset=left/rate
        def belongs(w):return index/rate<=(w['start']+w['end'])/2+offset<min(len(pcm),index+window)/rate
        for r in saved['rows']:
            words=[NS(word=w['word'],start=w['start']+offset,end=w['end']+offset) for w in r['words'] if belongs(w)]
            for w in r["words"]:
                if belongs(w) and isinstance(w.get("prob"),(float,int)) and w["prob"]<.52 and w["end"]>w["start"]:
                    uncertain.append({"start":round(w["start"]+offset,3),"end":round(w["end"]+offset,3),"status":"word_low","word":w["word"].strip(),"confidence":round(w["prob"],2)})
            if words or (not r['words'] and belongs(r)):
                result.append(NS(start=r['start']+offset,end=r['end']+offset,text=r['text'],words=words))
        if progress:progress(.45+.39*min(1,(index+window)/len(pcm)),f'Whisper đã nghe {min(len(pcm),index+window)/rate:.0f}/{len(pcm)/rate:.0f}s (gồm cache)')
    qa={'language':detected,'warnings':uncertain,'quality':quality}
    atomic_json(cache_dir/f'{base}_quality.json',qa)
    atomic_json(cache_dir/'latest_report.json',qa)
    return result,detected
