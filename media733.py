"""Local media diagnostics and strict, bounded decode. Never mutate input media."""
from pathlib import Path
import json
import math
import subprocess
import tempfile
from config import check_cancelled, run_cancellable_subprocess


class MediaReadError(ValueError):
    """Media-specific failure, not an AI/network error."""


def stderr_text(exc, limit=4000):
    raw = getattr(exc, 'stderr', None) or ''
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8', 'replace')
    return str(raw).strip()[-limit:] or str(exc)[-limit:]


def inspect_media(video, stop=None):
    video = Path(video)
    check_cancelled(stop)
    if not video.is_file() or video.stat().st_size == 0:
        raise MediaReadError('Tệp nguồn không tồn tại hoặc rỗng. Nhập lại đúng video.')
    try:
        res = run_cancellable_subprocess(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(video)],
                                          cancel_event=stop, timeout=25, text=True)
        data = json.loads(res.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise MediaReadError('ffprobe không đọc được tệp nguồn: '+stderr_text(exc,1200)) from exc
    streams = data.get('streams', [])
    result = {'file':video.name, 'size_bytes':video.stat().st_size,
              'duration':data.get('format',{}).get('duration'), 'format':data.get('format',{}).get('format_name'),
              'video':[], 'audio':[], 'subtitle':[], 'probe_warnings':(res.stderr or '')[-2000:]}
    for s in streams:
        kind = s.get('codec_type')
        if kind not in ('video','audio','subtitle'):continue
        if kind == 'video' and s.get('disposition',{}).get('attached_pic'):continue
        result[kind].append({k:s.get(k) for k in ('index','codec_name','width','height','channels','sample_rate','duration','start_time') if k in s} |
                            {'track':len(result[kind])+1, 'language':s.get('tags',{}).get('language','und'),
                             'title':s.get('tags',{}).get('title',''), 'default':bool(s.get('disposition',{}).get('default'))})
    return result


def stream_for(info, kind, track=0):
    streams = info[kind]
    if not streams:
        label={'audio':'âm thanh','video':'hình ảnh','subtitle':'phụ đề'}[kind]
        raise MediaReadError(f'Tệp không có rãnh {label} được ffprobe nhận diện. Kiểm tra hoặc nhập lại nguồn.')
    if not 0<=track<len(streams):
        raise MediaReadError(f'Đã chọn rãnh {track+1} nhưng nguồn chỉ có {len(streams)} rãnh '+{'audio':'âm thanh','video':'hình ảnh','subtitle':'phụ đề'}[kind]+'. Chọn đúng rãnh trong mục phụ đề.')
    return streams[track]


def expected_seconds(info, stream):
    try:
        d=float(stream.get('duration') or 0)
        return d if math.isfinite(d) and d>0 else None
    except (ValueError,TypeError):return None


def decode_pcm(video, pcm, track=0, stop=None, progress=None):
    """Decode selected audio by absolute stream index. Reject incomplete decode.
    Alternative keeps timestamp compensation and changes only the audio filter.
    Never use a different language track automatically or accept partial PCM.
    """
    video,pcm=Path(video),Path(pcm)
    pcm.parent.mkdir(parents=True,exist_ok=True)
    info=inspect_media(video,stop);s=stream_for(info,'audio',track)
    expected=expected_seconds(info,s)
    try: total=float(info.get('duration') or 0)
    except (ValueError,TypeError):total=0
    if not math.isfinite(total):total=0
    timeout=max(120,min(14400,2*max(total,expected or 0)+60))
    failures=[]
    base=['ffmpeg','-y','-hide_banner','-loglevel','error','-nostdin','-err_detect','ignore_err','-threads','2','-fflags','+genpts','-i',str(video),'-map',f"0:{s['index']}",'-vn','-sn','-dn','-ac','1','-ar','16000']
    for i,af in enumerate(('highpass=f=70,aresample=async=1:first_pts=0','aresample=async=1:first_pts=0')):
        check_cancelled(stop)
        if progress:progress(.25, f"Tách âm thanh rãnh {track+1}/{len(info['audio'])} · {s.get('codec_name','?')} · {s.get('language','und')}" + (' · thử bộ lọc tương thích' if i else ''))
        pcm.unlink(missing_ok=True)
        success=False
        try:
            res=run_cancellable_subprocess([*base,'-af',af,'-c:a','pcm_f32le','-f','f32le',str(pcm)],cancel_event=stop,timeout=timeout)
            check_cancelled(stop)
            size=pcm.stat().st_size if pcm.is_file() else 0
            if size<4 or size%4:raise MediaReadError('PCM rỗng hoặc không đủ mẫu.')
            decoded=size/64000
            if expected and decoded+max(.5,expected*.005)<expected:
                raise MediaReadError(f'Âm thanh chỉ giải mã được {decoded:.2f}/{expected:.2f}s; không dùng bản thiếu.')
            success=True
            return {'selected':s, 'decoded_seconds':decoded, 'filter':af, 'warnings':stderr_text(res,1000) if res.stderr else ''}
        except (OSError, subprocess.SubprocessError, MediaReadError) as exc:
            failures.append(stderr_text(exc,1800))
        finally:
            # Completed data is kept only by the successful return above.
            if not success:pcm.unlink(missing_ok=True)
    raise MediaReadError(f"Không giải mã được rãnh âm thanh {track+1}/{len(info['audio'])} ({s.get('codec_name','?')}, {s.get('language','und')}). FFmpeg: "+' | '.join(dict.fromkeys(failures)))


def diagnose(video, full=False, stop=None):
    """Inspect streams and optionally decode to null without writing video/audio."""
    try: info=inspect_media(video,stop)
    except MediaReadError as e:return {'file':Path(video).name,'probe_error':str(e),'checks':[]}
    checks=[]
    for kind in ('video','audio'):
        for s in info[kind]:
            check_cancelled(stop)
            cmd=['ffmpeg','-hide_banner','-v','error','-nostdin','-err_detect','ignore_err','-threads','2','-i',str(video),'-map',f"0:{s['index']}"]
            if not full:cmd+=['-t','10']
            cmd+=['-f','null','-']
            try:
                run_cancellable_subprocess(cmd,cancel_event=stop,timeout=14400 if full else 45)
                checks.append({'kind':kind,'track':s['track'],'ok':True})
            except (OSError,subprocess.SubprocessError) as e:
                checks.append({'kind':kind,'track':s['track'],'ok':False,'error':stderr_text(e)})
    return {**info,'scope':'full_decode' if full else 'first_10_seconds_per_stream','checks':checks,
            'note':'A successful probe does not prove the whole file is intact. No source file was modified.'}


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description='Inspect local source video without changing it.')
    p.add_argument('video',type=Path);p.add_argument('--full',action='store_true');p.add_argument('--report',type=Path)
    args=p.parse_args();report=diagnose(args.video,args.full)
    target=args.report or Path.cwd()/'kiem_tra_nguon_733.json'
    if target.resolve()==args.video.resolve():p.error('Report must not overwrite source.')
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));print('Report:',target)
    raise SystemExit(1 if report.get('probe_error') or not report.get('video') or any(not x['ok'] for x in report['checks']) else 0)
