"""Integration check with generated films, local media engine, deterministic stand-in writer.
Run 'python tools/smoke740.py --piper' for installed Vietnamese Piper, else tone fixture.
"""
import sys, json, shutil, subprocess, os, time, tempfile, argparse
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np, soundfile as sf
import studio_server as ui
from subtitle_workbench739 import subtitle_text
from script_generator import parse_srt_file
from fastapi.testclient import TestClient

def run(root,count,real):
    root.mkdir(exist_ok=True,parents=True)
    master=root/'test.mp4'
    subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=640x360:r=24:d=18',
      '-f','lavfi','-i','sine=f=267:r=24000:d=18','-c:v','libx264','-preset','ultrafast','-threads','2','-c:a','aac',str(master)],check=True)
    options=dict(series_title='Hành trình của Lan',season='SS1',writer='ollama',model='qwen2.5vl:3b',edit_profile='lucia_story_v1',
        fast740=True,clean740=True,music740=True,plan740='route',duration=90,vision=True,series_mode='full',series_order='queue',voice_provider='piper_tts',
        voice_model='Piper CPU',voice='vi_VN-vais1000-medium',offline_pipeline=True,language='vi',local_vision_policy='dialogue',genre='anime_recap',
        crop='off',resize=360,fps=24,pause=180,speed=1.04,burn=False,metadata=True,worker_count=2,yt_hook740='CÁNH CỬA BÍ MẬT')
    ids=[f'{k:032x}' for k in range(1,count+1)]
    for k,pid in enumerate(ids,1):
        p=root/pid;p.mkdir(exist_ok=True)
        shutil.copy2(master,p/'source.mp4')
        entries=[dict(start=0,end=2,text='[Music]'),dict(start=3,end=6,text=f'Lan phát hiện chiếc chìa khóa thứ {k}.'),
                 dict(start=8,end=12,text=f'Lan quyết định mở cánh cửa số {k}.'),dict(start=15,end=16,text='次回予告'),dict(start=16,end=17,text='Thông tin tập sau.')]
        (p/'input.srt').write_text(subtitle_text({'cues':entries}),encoding='utf8')
        ui.write_json(p/'state.json',dict(id=pid,workflow='series',series_group739='a'*32,episode=k,name=f'Tập {k:02d}',original='source.mp4',
            seconds=18,target=8,subs='input.srt',source=ui.out(p,p/'source.mp4'),settings=options,combined=[],updated=time.time()))
    def reply(cfg,sys,body):
        d=json.loads(body)
        return dict(segments=[dict(clip_indices=[str(c['clip_index'])],narration_text=c['evidence_catalog']['D1'],evidence_id='D1') for c in d['available_clips']])
    def synth(script,cfg,folder,**kw):
        folder.mkdir(parents=True,exist_ok=True)
        for seg in script.segments:
            f=folder/f'{seg.segment_id}.wav';sf.write(f,.1*np.sin(np.arange(48000)*.05),24000)
            seg.audio_path=str(f);seg.actual_audio_sec=2.;seg.sub_timings=[dict(text=seg.narration_text,start_offset=0.,end_offset=2.)]
        return script
    from contextlib import ExitStack
    with ExitStack() as stack:
        for cm in [patch.object(ui,'JOBS_HISTORY_PATH',root/'test_history.json'),patch.object(ui,'ROOT',root),patch.object(ui.POOL,'submit',side_effect=lambda f,*args:f(*args)),patch('script_generator._send_json',side_effect=reply)]:
            stack.enter_context(cm)
        if not real:
            stack.enter_context(patch.object(ui,'require_voice'))
            stack.enter_context(patch('review_timeline.synthesize_script_audio',side_effect=synth))
        start=time.perf_counter()
        j=ui.jobs.pop(ui.run('auto',dict(options,ids=ids))['id'])
        elapsed=time.perf_counter()-start
        assert all(r.get('ok') for r in j['rows']),str(j['message'])+' '+str(j['rows'][0])[-850:]
        d=root/ids[0]/'tong_hop730'/j['group']
        for i in range(1,count+1):
            dest=d/f'tap_{i:02d}'
            assert ui.read(dest/'skip.json')==[[0,2],[15,18]]
            assert len(parse_srt_file(dest/'SRT_da_loc.srt'))==2
            for cut in ui.read(dest/'timeline.json')['cuts']:
                assert 2-.001<=cut['source_in']<cut['source_out']<=15.001, cut
        movie=d/'Tong_hop_tron_bo_nhap.mp4'
        assert movie.exists() and len(parse_srt_file(movie.with_suffix('.srt')))>=count
        assert (d/'YouTube.zip').is_file() and all((d/f'Bia_{x}.jpg').exists() for x in 'ABC')
        assert len(ui.read(d/'ke_hoach730.json')['chapters740'])==count
        subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(movie),'-f','null','-'],check=True)
        client=TestClient(ui.app,base_url='http://127.0.0.1')
        for link in j['combined']:
            assert client.get(link['url']).status_code==200,link
        stamp=movie.stat().st_mtime_ns
        r=client.post(f'/api/workbench/{ids[0]}/publish740',json={**options,'yt_title740':'Bộ thử cập nhật'},headers={'X-Studio':'4'})
        assert r.status_code==200,r.text
        assert 'Bộ thử cập nhật' in (d/'YouTube.txt').read_text(encoding='utf-8-sig')
        assert movie.stat().st_mtime_ns==stamp
        print(json.dumps(dict(episodes=count,source_seconds=18*count,output_seconds=ui.get_video_duration(movie),elapsed_seconds=round(elapsed,2),
                       tts="Piper vi_VN" if real else "tone",writer="fixture",links=len(j['combined']),download_and_republish="pass"),ensure_ascii=False))

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--piper',action='store_true')
    a.add_argument('--count',type=int,default=12)
    a.add_argument('--keep',type=Path)
    opt=a.parse_args()
    if opt.keep:
        opt.keep.mkdir(parents=True,exist_ok=False)
        run(opt.keep.resolve(),opt.count,opt.piper)
    else:
        with tempfile.TemporaryDirectory() as tmp:run(Path(tmp),opt.count,opt.piper)
