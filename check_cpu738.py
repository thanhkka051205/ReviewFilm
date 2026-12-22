"""Offline CPU smoke check and non-destructive full-source remux/validation utility."""
import argparse, json, shutil, tempfile, time, subprocess
from pathlib import Path
from cpu738 import setup,info
from media733 import diagnose,inspect_media,MediaReadError,stderr_text
from config import run_cancellable_subprocess


def remux(source,target):
    source,target=Path(source),Path(target)
    if target.resolve()==source.resolve() or target.exists():raise ValueError('Use a new output path. Never overwrite source.')
    before=inspect_media(source)
    if not before['video']:raise MediaReadError('No video track')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as td:
        pending=Path(td)/'candidate.mkv'
        run_cancellable_subprocess(['ffmpeg','-v','error','-nostdin','-err_detect','ignore_err','-i',str(source),'-map','0:v','-map','0:a?','-map','0:s?','-map_metadata','0','-c','copy',str(pending)],timeout=3600)
        after=inspect_media(pending)
        for kind in ('video','audio','subtitle'):
            if [r.get('codec_name') for r in before[kind]]!=[r.get('codec_name') for r in after[kind]]:raise MediaReadError('Stream mismatch; recovery not accepted.')
        if abs(float(before['duration'])-float(after['duration']))>.15:raise MediaReadError('Duration mismatch; recovery not accepted.')
        report=diagnose(pending,full=True)
        if report.get('probe_error') or any(not x['ok'] for x in report['checks']):raise MediaReadError('Remux candidate does not fully decode: '+json.dumps(report,ensure_ascii=False)[:3000])
        pending.replace(target)
    return {'candidate':str(target),'source_unchanged':True,'full_decode':True,'note':'Listen and inspect the result; remux cannot recover missing data.'}


def smoke():
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'smoke.mp4'
        run_cancellable_subprocess(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=size=640x360:rate=30:duration=3','-f','lavfi','-i','sine=frequency=440:duration=3','-c:v','libx264','-threads','2','-c:a','aac',str(p)],timeout=60)
        report=diagnose(p,full=True)
        if report.get('probe_error') or not report['video'] or not report['audio'] or not all(x['ok'] for x in report['checks']):raise RuntimeError('CPU FFmpeg decode failed')
    return {'cpu':info(),'ffmpeg_cpu_smoke':'PASS','seconds':round(time.monotonic()-start,3),'note':'Synthetic video/audio only. Does not test installed AI model inference.'}

if __name__=='__main__':
    setup()
    parser=argparse.ArgumentParser();parser.add_argument('video',nargs='?',type=Path);parser.add_argument('--remux',action='store_true');args=parser.parse_args()
    try:
        if args.video and args.remux:r=remux(args.video,args.video.with_name(args.video.stem+'_remux_CAN_KIEM_TRA.mkv'))
        elif args.video:r=diagnose(args.video,full=True)
        else:r=smoke()
        print(json.dumps(r,ensure_ascii=False,indent=2));Path('kiem_tra_cpu_738.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
        if r.get('probe_error') or any(not x['ok'] for x in r.get('checks',[])):raise SystemExit(1)
    except Exception as exc:
        print('FAIL:',stderr_text(exc));raise SystemExit(1)
