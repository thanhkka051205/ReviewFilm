"""CPU upgrade: policy matrices, mocked recognizers, and real synthetic-media regressions.
No network, no claim of semantic/word-perfect accuracy.
"""
import hashlib,io,json,os,shutil,subprocess,tempfile,threading,time,unittest
from contextvars import ContextVar
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
from config import RenderCancelledError
import cpu738 as cpu
import source738 as source
import subtitle732 as sub
from media733 import MediaReadError

class Policy(unittest.TestCase):
    def test_cpu_setup(self):
        with patch.dict(os.environ,{},clear=False),patch.object(cpu,'_START_THREADS',None),patch.object(cpu,'_START_SLOTS',None),patch.object(cpu,'cores',return_value=16),patch.object(cpu,'available_gib',return_value=16):
            cpu.setup();self.assertTrue(cpu.enabled());self.assertEqual(os.environ['CUDA_VISIBLE_DEVICES'],'-1');self.assertEqual(cpu.inference_threads(),5);self.assertEqual(cpu.render_workers(),3)
    def test_cpu_ollama_payload(self):
        import offline736
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(offline736,'_request',return_value={'message':{'content':'visible'}}) as req:
            self.assertEqual(offline736.chat('qwen2.5vl:3b','test',verified_digest='local'),'visible')
        self.assertEqual(req.call_args.args[1]['options']['num_gpu'],0)
    def test_cpu_encoder_never_probes_gpu(self):
        import video_assembler as va
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(va,'_HW_ENCODER_CACHE','h264_nvenc'),patch.object(va.subprocess,'run',side_effect=AssertionError('GPU probe')):
            args=va._video_encode_args(crf=18,fast=True);self.assertIn('libx264',args);self.assertEqual(args[args.index('-crf')+1],'18')
    def test_cpu_ocr_model(self):
        import ocr_compat737 as oc
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}):
            p=Path(td);(p/'inference.pdiparams').write_bytes(b'weights');args=oc.paddle_options(NS(DET_MODEL_PATH=p,REC_MODEL_PATH=p),True)
            self.assertEqual(args['device'],'cpu');self.assertFalse(args['enable_mkldnn'])
    def test_slots_released_on_error(self):
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=1):
            with self.assertRaises(ValueError):
                with cpu.slot():raise ValueError('fail')
            with cpu.slot():self.assertEqual(cpu._running,1)
            self.assertEqual(cpu._running,0)
    def test_nested_slot_is_reentrant(self):
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=1):
            with cpu.slot(),cpu.slot():self.assertEqual(cpu._running,1)
            self.assertEqual(cpu._running,0)
    def test_parallel_preserves_context_and_order(self):
        token=ContextVar('value',default='none');token.set('job');bar=threading.Barrier(2)
        def f(i):bar.wait(3);return i,token.get()
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=2):
            self.assertEqual(cpu.pair(lambda:f(1),lambda:f(2)),((1,'job'),(2,'job')))
    def test_cancel_waiting_slot(self):
        stop=threading.Event()
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=1),ThreadPoolExecutor(1) as pool:
            def waiting():
                with cpu.slot(stop):self.fail('cancelled task started')
            with cpu.slot():
                f=pool.submit(waiting);stop.set()
                with self.assertRaises(RenderCancelledError):f.result(timeout=3)
    def test_global_slot_limit(self):
        peak=0;active=0;lock=threading.Lock()
        def task():
            nonlocal peak,active
            with cpu.slot():
                with lock:active+=1;peak=max(peak,active)
                time.sleep(.025)
                with lock:active-=1
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=2),ThreadPoolExecutor(8) as pool:list(pool.map(lambda _:task(),range(16)))
        self.assertEqual(peak,2);self.assertEqual(cpu._running,0)
    def test_stage_timing_overlap(self):
        b=cpu.StageBook();t=cpu._book.set(b);bar=threading.Barrier(2)
        try:
            def f(name):
                with cpu.stage(name):bar.wait(3);time.sleep(.03)
            with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=2):cpu.pair(lambda:f('OCR'),lambda:f('ASR'))
        finally:cpu._book.reset(t)
        r=b.snapshot();self.assertEqual(len(r['intervals']),2);self.assertTrue(all(x['ok'] for x in r['intervals']));self.assertGreater(sum(x['elapsed_sec'] for x in r['intervals']),r['wall_seconds'])
    def test_staged_failure_recorded(self):
        b=cpu.StageBook();t=cpu._book.set(b)
        try:
            with self.assertRaises(ValueError):
                with cpu.stage('failed'):raise ValueError('failed')
        finally:cpu._book.reset(t)
        self.assertFalse(b.snapshot()['intervals'][0]['ok'])

# Distinct CPU/RAM boundary cases, not claimed as measured hardware benchmarks.
for n in (2,4,6,8,12,16):
    for ram in (3,5,10,24):
        def test(self,n=n,ram=ram):
            self.assertEqual(cpu.capacity(n,ram),1 if n<6 or ram<5 else 2 if n<12 or ram<10 else 3)
        setattr(Policy,f'test_budget_{n:02d}cores_{ram:02d}gib',test)

class SourceErrors(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name);self.v=self.p/'src.mp4';self.v.write_bytes(b'mock video')
    def test_remember_negative_and_do_not_retry(self):
        source.remember(self.v,self.p,'video',0,ValueError('Invalid NAL unit size'))
        with patch.object(source,'inspect_media',side_effect=AssertionError('cached deterministic failure')):
            with self.assertRaisesRegex(MediaReadError,'Nguồn đã xác nhận lỗi'):source.ensure(self.v,self.p)
    def test_modified_source_invalidates_negative(self):
        source.remember(self.v,self.p,'video',0,ValueError('Invalid NAL unit size'));self.v.write_bytes(b'new different video')
        self.assertEqual(source.load(self.v,self.p)['streams'],{})
    def test_transient_timeout_not_cached(self):
        source.remember(self.v,self.p,'video',0,TimeoutError('network timeout'))
        self.assertEqual(source.load(self.v,self.p)['streams'],{})
    def test_independent_audio_video_failures(self):
        source.remember(self.v,self.p,'audio',0,ValueError('Number of bands (22) exceeds limit (13)'))
        self.assertNotIn('video:0',source.load(self.v,self.p)['streams'])
    def test_tracks_are_independent(self):
        source.remember(self.v,self.p,'audio',1,ValueError('Number of bands (22) exceeds limit (13)'))
        self.assertNotIn('audio:0',source.load(self.v,self.p)['streams'])
    def test_cancel_preflight(self):
        e=threading.Event();e.set()
        with self.assertRaises(RenderCancelledError):source.ensure(self.v,self.p,stop=e)
        self.assertFalse((self.p/source.REPORT).exists())
    def test_two_error_writes_do_not_lose_tracks(self):
        with ThreadPoolExecutor(2) as ex:
            a=ex.submit(source.remember,self.v,self.p,'audio',0,ValueError('Number of bands (22) exceeds limit (13)'));b=ex.submit(source.remember,self.v,self.p,'video',0,ValueError('Invalid NAL unit size'));a.result();b.result()
        self.assertEqual(set(source.load(self.v,self.p)['streams']),{'audio:0','video:0'})

for i,(msg,expected) in enumerate([
 ('Invalid NAL unit size (-5 > 200)',True),('ERROR SPLITTING THE INPUT INTO NAL UNITS',True),('Number of bands (22) exceeds limit (13)',True),('moov atom not found',True),('Invalid data found when processing input',True),('corrupt decoded frame',True),('invalid AAC data',True),('invalid h264 data',True),('ReadTimeout',False),('Rate limit 429',False),('Paddle oneDNN instruction error',False),('Permission denied',False),('No space left on device',False),('No decoder found',False),('Output file is empty',False),('CUDA out of memory',False)]):
    def test(self,msg=msg,expected=expected):self.assertEqual(source.deterministic(msg),expected)
    setattr(SourceErrors,f'test_error_classification_{i:02d}',test)
for i,dur in enumerate([0,-1,1,2,5,25,300,1380,1503,float('nan'),float('inf'),'bad']):
    def test(self,dur=dur):
        p=source.points(dur);self.assertEqual(p,sorted(set(p)));self.assertEqual(p[0],0);self.assertTrue(all(x>=0 for x in p))
        if isinstance(dur,(int,float)) and 0<dur<float('inf'):self.assertLessEqual(max(p),max(0,dur-1))
    setattr(SourceErrors,f'test_probe_positions_{i:02d}',test)

class DualTracks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name);self.v=self.p/'Tap VietSub.mp4';self.v.write_bytes(b'fixture')
    def execute(self,mode,screen_ok,speech_ok,imported):
        # Test routing/cache/manifest, not OCR or Whisper inference.
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=2),patch('source738.ensure',return_value={'ok':True}),patch.object(sub,'local_screen',side_effect=lambda *a: ([{'start':0,'end':1,'text':'Chào bạn'}],'VSE') if screen_ok else (_ for _ in ()).throw(TimeoutError('OCR unavailable'))):
            def speech(v,p,**kw):
                if not speech_ok:raise TimeoutError('ASR unavailable')
                f=p/'speech.srt';sub.write_srt([{'start':0,'end':1,'text':'Original dialogue'}],f,6);return {'srt_path':f,'source':'Whisper','language':'en'}
            existing=None
            if imported:existing=self.p/'input.srt';sub.write_srt([{'start':0,'end':1,'text':'Bản dịch đã nhập'}],existing,6)
            expected=set()
            if mode in ('both','screen') and screen_ok:expected.add('screen')
            if mode in ('both','speech') and speech_ok:expected.add('speech')
            if mode=='auto' and not imported:
                if screen_ok:expected.add('screen')
                elif speech_ok:expected.add('speech')
            has=bool(expected or imported)
            if not has:
                with self.assertRaises(TimeoutError):sub.extract(self.v,self.p,6,{'subtitle_mode':mode},speech_fn=speech,embedded_fn=lambda *a:[],existing=existing)
                self.assertFalse(json.loads((self.p/sub.REPORT).read_text())['complete']);return
            r=sub.extract(self.v,self.p,6,{'subtitle_mode':mode},speech_fn=speech,embedded_fn=lambda *a:[],existing=existing)
            self.assertEqual(set(r['tracks']),expected)
            if imported:self.assertEqual(r['primary_kind'],'existing')
            elif 'screen' in expected:self.assertEqual(r['primary_kind'],'screen')
            else:self.assertEqual(r['primary_kind'],'speech')
            complete= (imported or screen_ok) if mode=='auto' else all(k in expected for k in (('screen','speech') if mode=='both' else (mode,)))
            self.assertEqual(r['complete'],complete)
            manifest=json.loads((self.p/'_subtitle732'/'manifest.json').read_text()) if expected else {'tracks':{}}
            self.assertEqual(set(manifest['tracks']),expected)
    def test_true_parallel_dual_tracks(self):
        barrier=threading.Barrier(2)
        def screen(*a):barrier.wait(3);return [{'start':0,'end':1,'text':'Chào'}],'VSE'
        def speech(v,p,**kw):barrier.wait(3);f=p/'s.srt';sub.write_srt([{'start':0,'end':1,'text':'Hello'}],f,6);return {'srt_path':f,'source':'Whisper','language':'en'}
        progress=[]
        with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}),patch.object(cpu,'active_slots',return_value=2),patch('source738.ensure'),patch.object(sub,'local_screen',side_effect=screen):
            r=sub.extract(self.v,self.p,6,{'subtitle_mode':'both'},speech_fn=speech,embedded_fn=lambda *a:[],cb=lambda n,m:progress.append(n))
        self.assertTrue(r['complete']);self.assertEqual(progress,sorted(progress));self.assertEqual(set(r['tracks']),{'screen','speech'})
for mode in ('auto','both','speech','screen'):
    for a in (False,True):
        for b in (False,True):
            for c in (False,True):
                def test(self,mode=mode,a=a,b=b,c=c):self.execute(mode,a,b,c)
                setattr(DualTracks,f'test_{mode}_screen{int(a)}_speech{int(b)}_import{int(c)}',test)

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
class RealMedia(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
    def make(self,ext='mp4',audio=1,fps=25):
        path=self.p/('source.'+ext);cmd=['ffmpeg','-y','-v','error','-f','lavfi','-i',f'testsrc2=s=320x180:r={fps}:d=3']
        for n in range(audio):cmd+=['-f','lavfi','-i',f'sine=frequency={440+n*220}:duration=3']
        cmd+=['-map','0:v:0']
        for n in range(audio):cmd+=['-map',f'{n+1}:a:0']
        cmd+=['-c:v','libx264','-threads','1','-c:a','aac','-t','3',str(path)];subprocess.run(cmd,check=True);return path
    def test_actual_corrupt_packet(self):
        v=self.make();data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_packets','-show_entries','packet=pos,size','-of','json',str(v)]))['packets'];pkt=data[0]
        with v.open('r+b') as f:f.seek(int(pkt['pos']));f.write(b'\x7f\xff\xff\xff')
        self.assertTrue(source.ensure(v,self.p)['ok'])
    def test_actual_no_audio_but_video_valid(self):
        v=self.make(audio=0);self.assertTrue(source.ensure(v,self.p)['ok'])
        with self.assertRaises(MediaReadError):source.ensure(v,self.p,'audio',0)
    def test_actual_bad_container(self):
        v=self.p/'x.mp4';v.write_bytes(b'not a movie')
        with self.assertRaises(MediaReadError):source.ensure(v,self.p)
    def test_actual_cache_reuse(self):
        v=self.make();source.ensure(v,self.p)
        with patch.object(source,'run_cancellable_subprocess',side_effect=AssertionError('cached probe')):self.assertTrue(source.ensure(v,self.p)['ok'])
    def test_actual_source_replacement_preserves_archive(self):
        import studio_server as server
        from fastapi import UploadFile
        pid='a'*32;d=self.p/pid;d.mkdir();(d/'broken.mp4').write_bytes(b'old');(d/'input.srt').write_bytes(b'old subtitle');(d/'script.json').write_text('{}');server.write_json(d/'state.json',dict(id=pid,name='Tap 10',original='broken.mp4',seconds=3,target=2,subs='input.srt',settings={'writer':'manual','language':'vi'},draft=[],files=[]))
        v=self.make();before=v.read_bytes()
        with patch.object(server,'ROOT',self.p):r=server.replace_project_source(pid,UploadFile(file=io.BytesIO(before),filename='correct.mp4'))
        self.assertEqual(r['project']['id'],pid);self.assertEqual(r['project']['subs'],'');self.assertEqual(r['project']['settings']['language'],'vi');self.assertFalse((d/'script.json').exists())
        arc=d/r['project']['archives'][-1];self.assertEqual((arc/'broken.mp4').read_bytes(),b'old');self.assertEqual((arc/'input.srt').read_bytes(),b'old subtitle');self.assertEqual((d/r['project']['original']).read_bytes(),before)
    def test_actual_replace_bad_keeps_old(self):
        import studio_server as server
        from fastapi import UploadFile
        pid='b'*32;d=self.p/pid;d.mkdir();(d/'old.mp4').write_bytes(b'old');server.write_json(d/'state.json',dict(id=pid,name='Tap',original='old.mp4',seconds=3,target=2,subs='',settings={},draft=[],files=[]))
        before=(d/'state.json').read_bytes()
        with patch.object(server,'ROOT',self.p):
            with self.assertRaises(MediaReadError):server.replace_project_source(pid,UploadFile(file=io.BytesIO(b'bad'),filename='bad.mp4'))
        self.assertEqual((d/'state.json').read_bytes(),before);self.assertEqual((d/'old.mp4').read_bytes(),b'old')
    def test_actual_remux(self):
        from check_cpu738 import remux
        v=self.make(audio=2);dg=hashlib.sha256(v.read_bytes()).hexdigest();target=self.p/'new.mkv';r=remux(v,target);self.assertTrue(r['full_decode']);self.assertEqual(hashlib.sha256(v.read_bytes()).hexdigest(),dg)
    def test_actual_cpu_final_qa(self):
        from review_timeline import _inspect_final_video_qa
        v=self.make();with_env=patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'})
        with with_env:self.assertIsInstance(_inspect_final_video_qa(v),list)
    def test_actual_cpu_render_many_angles(self):
        from test_smart724 import Smart724
        t=Smart724('test_real_multishot_video_wav_and_srt');t.setUp()
        try:
            with patch.dict(os.environ,{'REVIEW_CPU_ONLY':'1'}):t.test_real_multishot_video_wav_and_srt()
        finally:t.doCleanups()
for ext in ('mp4','mkv','mov'):
    for fps in (12,24,30):
        def test(self,ext=ext,fps=fps):
            v=self.make(ext=ext,audio=2,fps=fps)
            self.assertTrue(source.ensure(v,self.p,'video')['ok']);self.assertTrue(source.ensure(v,self.p,'audio',1)['ok']);self.assertEqual(set(source.load(v,self.p)['streams']),{'video:0','audio:1'})
        setattr(RealMedia,f'test_actual_{ext}_{fps}fps_second_audio',test)
del test  # drop the leftover module-level name so pytest collection doesn't
          # try to treat it as a bare test function (it needs 'self').

if __name__=='__main__':unittest.main()
