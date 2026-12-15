"""Single-pass sampled-frame extraction. Times are sample-grid estimates, not forced alignment."""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
from config import run_cancellable_subprocess, check_cancelled


def sample_frames(video, output, duration, step, full_frame, stop=None, cb=None):
    video=Path(video); stat=video.stat()
    ident=hashlib.sha256(json.dumps([str(video.resolve()),stat.st_size,stat.st_mtime_ns,round(step,6),full_frame,'731-v1']).encode()).hexdigest()[:24]
    parent=Path(output)/'_hardsub_ocr';parent.mkdir(parents=True,exist_ok=True)
    target=parent/ident
    def load():
        marker=target/'complete.json'
        if not marker.is_file():return []
        try:
            count=json.loads(marker.read_text())['count']
            paths=[target/f'sub_{i:06d}.jpg' for i in range(count)]
            if not paths or any(not p.is_file() or p.stat().st_size<100 for p in paths):return []
            return [(round(i*step,3),p) for i,p in enumerate(paths) if i*step<duration]
        except (OSError,ValueError,KeyError,TypeError):return []
    ready=load()
    if ready:
        if cb:cb(.55,f'Dùng {len(ready)} ảnh hardsub đã lưu')
        return ready
    check_cancelled(stop)
    if cb:cb(.4,'Trích ảnh hardsub trong một lượt FFmpeg')
    with tempfile.TemporaryDirectory(dir=parent,prefix='sampling-') as td:
        temp=Path(td)
        vf=f'fps=1/{step:.8f}:start_time=0'
        if not full_frame:vf+=',crop=iw:ih*0.36:0:ih*0.64'
        vf+=",scale='min(960,iw)':-2"
        run_cancellable_subprocess(['ffmpeg','-y','-hide_banner','-loglevel','error','-nostdin','-threads','2','-i',str(video),'-map','0:v:0','-an','-filter_threads','1','-vf',vf,'-q:v','5','-start_number','0',str(temp/'sub_%06d.jpg')],cancel_event=stop,timeout=max(120,duration*2))
        files=sorted(temp.glob('sub_*.jpg'))
        if not files:return []
        check_cancelled(stop)
        (temp/'complete.json').write_text(json.dumps({'count':len(files)}))
        if target.exists():shutil.rmtree(target)
        target.mkdir()
        for f in files:f.replace(target/f.name)
        (temp/'complete.json').replace(target/'complete.json')
    ready=load()
    if not ready:raise ValueError('Hardsub image cache incomplete.')
    if cb:cb(.55,f'Đã trích {len(ready)} ảnh hardsub')
    return ready
