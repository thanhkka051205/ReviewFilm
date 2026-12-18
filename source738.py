"""Fast source preflight and persistent, source-specific deterministic decode errors.
Probe success is sampled evidence only. Never recover by deleting frames/words.
"""
from pathlib import Path
import math
import re
import subprocess
from config import check_cancelled, run_cancellable_subprocess, RenderCancelledError
from media733 import MediaReadError, inspect_media, stream_for, stderr_text

REPORT='source_health738.json'
# Do not blacklist a film because of a transient access error or missing codec.
BAD=re.compile(r'invalid nal unit size|error splitting the input into nal units|number of bands.*exceeds limit|moov atom not found|invalid data found when processing input|corrupt decoded frame|invalid (?:aac|h264) data',re.I)


def deterministic(error):
    return bool(BAD.search(str(error)))


def points(duration):
    try:d=float(duration)
    except (ValueError,TypeError):d=0
    if not math.isfinite(d) or d<=0:return [0.0]
    return sorted(set(round(max(0,min(d-1,x)),3) for x in (0,min(30,d*.08),d*.5,d*.9)))


def identity(video):
    from subtitle732 import fingerprint
    return fingerprint(video)


def load(video,project):
    from subtitle732 import read_json
    data=read_json(Path(project)/REPORT,{}) or {}
    return data if data.get('source')==identity(video) and data.get('version')==3 else {'version':3,'source':identity(video),'streams':{},'note':'Sampled checks only; full decode can still fail.'}


def _save(project,data):
    from subtitle732 import atomic_json
    data['version']=3
    atomic_json(Path(project)/REPORT,data)


def remember(video,project,kind,track,error):
    detail=stderr_text(error,4000)
    prefix='Nguồn đã xác nhận lỗi giải mã; thay phim nguồn hoặc kiểm tra lại. '
    while detail.startswith(prefix):detail=detail[len(prefix):]
    if not deterministic(detail):return
    with _GUARD:
        data=load(video,project)
        data['streams'][f'{kind}:{track}']={'ok':False,'error':detail,'deterministic':True}
        _save(project,data)


import threading
_GUARD=threading.RLock()


def ensure(video,project,kind='video',track=0,stop=None,force=False):
    """Check independent tracks; a broken audio track does not block OCR."""
    check_cancelled(stop)
    video=Path(video);project=Path(project);key=f'{kind}:{track}'
    if not video.is_file() or not video.stat().st_size:
        raise MediaReadError('Tệp nguồn không tồn tại hoặc rỗng. Thay hoặc nhập lại phim nguồn.')
    with _GUARD:
        data=load(video,project);old=data['streams'].get(key,{})
    if not force:
        if old.get('ok'):return old
        if old.get('deterministic'):
            raise MediaReadError('Nguồn đã xác nhận lỗi giải mã; thay phim nguồn hoặc kiểm tra lại. '+old['error'])
    try:info=inspect_media(video,stop);s=stream_for(info,kind,track)
    except MediaReadError as exc:
        remember(video,project,kind,track,exc);raise
    try:
        check_cancelled(stop)
        cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-err_detect','ignore_err','-threads','2','-i',str(video),'-map',f"0:{s['index']}",'-t','1','-f','null','-']
        run_cancellable_subprocess(cmd,cancel_event=stop,timeout=45)
    except RenderCancelledError:raise
    except (OSError,subprocess.SubprocessError) as e:
        err_msg = stderr_text(e, 2000)
        if re.search(r'moov atom not found|no such file|permission denied', err_msg, re.I):
            remember(video,project,kind,track,e)
            raise MediaReadError(f'Kiểm tra nguồn {kind} rãnh {track+1} thất bại: '+err_msg) from e
    with _GUARD:
        data=load(video,project);row={'ok':True,'sampled':True,'codec':s.get('codec_name'),'positions':points(info.get('duration'))}
        data['streams'][key]=row;_save(project,data)
    return row
