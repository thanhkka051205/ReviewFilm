"""New regressions for bounded local analysis and safe OCR (no downloaded models)."""
import json, math, shutil, subprocess, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock
from scene_extractor import HighlightClip
from config import LLMConfig, RenderCancelledError
import offline736 as off
import fast_vision737 as fv
import ocr_compat737 as oc
import vse_fast734 as vse
from studio_eta import JobClock
from studio_models import writer
import studio_quota as quota


class Speed737(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.root=Path(td.name)
        self.clips=[HighlightClip(i+1,i*4,(i+1)*4,1.) for i in range(298)]
        self.transcript=[{'start':c.start+.2,'end':c.end-.1,'text':'Source dialogue.'} for c in self.clips if c.index%4]
        self.llm=LLMConfig(provider='gemini',model='auto',api_key='mock',offline_pipeline=True,enable_vision=True,local_vision_policy='auto')
        self.path=self.root/'frame.jpg';self.path.write_bytes(b'stub')
    def test_plan_large_source_bounded(self):
        items,silent=fv.plan(self.clips,self.transcript)
        self.assertEqual(len(items),24);self.assertEqual(len({c.index for c in items}),24)
        self.assertEqual((items[0].index,items[1].index),(1,298))
        self.assertTrue(all(x.index%4==0 for x in items[2:]));self.assertEqual(len(silent),74)
    def test_full_keeps_every_window(self):
        self.assertEqual(fv.plan(self.clips,self.transcript,'full')[0],self.clips)
    def test_no_dialogue_no_sampling_disguise(self):
        self.assertEqual(fv.plan(self.clips,[])[0],self.clips)
    def test_dialogue_mode_no_images(self):
        self.assertEqual(fv.plan(self.clips,self.transcript,'dialogue')[0],[])
    def test_timed_dialogue_invalid_rows(self):
        data=[None,{}, {'start':float('nan'),'end':1,'text':'x'}, {'start':5,'end':2,'text':'x'}, {'start':-1,'end':2,'text':'x'}, {'start':0,'end':1,'text':' '}, {'start':'bad','end':2,'text':'x'}, {'start':1,'end':2,'text':'good'}]
        self.assertEqual(fv.timed_dialogue(data),[(1.,2.)])
    def test_exact_boundary_overlap(self):
        self.assertFalse(fv.has_dialogue(self.clips[1],[(0,4)]));self.assertTrue(fv.has_dialogue(self.clips[1],[(3,5)]))
    def test_outside_anchors_rejected(self):
        self.assertEqual(fv.valid_time(self.clips[0],[-1,4,100,float('inf')]),2)
        self.assertEqual(fv.valid_time(self.clips[0],[1,3]),3)
    def test_report_no_fake_visuals(self):
        r=fv.report(self.clips[:4],self.clips[:2],{1:'1s actual',2:'[NO_VISUAL] missing'},self.transcript,2,'auto','time_budget')
        self.assertEqual(r['visual_observations'],1);self.assertEqual(r['missing_visual'],[2,3,4]);self.assertEqual(r['missing_both'],[4]);self.assertFalse(r['complete_visual_sampling'])
    def test_prefs_mode_migration(self):
        self.assertEqual(off.normalize({})['local_vision_policy'],'auto');self.assertEqual(writer({'writer':'gemini','local_vision_policy':'full'}).local_vision_policy,'full');self.assertEqual(writer({'writer':'gemini','local_vision_policy':'invalid'}).local_vision_policy,'auto')
    def test_adaptive_integration_24_real_evidence_only(self):
        with patch('offline736.installed',return_value='d') as installed,patch('vision_analyzer.extract_clip_keyframes',return_value=[self.path]),patch('offline736._caption',return_value='Actual sample') as infer:
            result=off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',transcript=self.transcript)
        self.assertEqual(len(result),24);self.assertEqual(infer.call_count,24);self.assertEqual(installed.call_count,1)
        r=json.loads((self.root/'vision_report737.json').read_text());self.assertEqual(r['source_windows'],298);self.assertEqual(r['visual_observations'],24);self.assertFalse(r['complete_visual_sampling'])
        self.assertTrue(all(c.kwargs['timeout']<=22 for c in infer.call_args_list))
    def test_timeout_first_stops_with_dialogue(self):
        with patch('offline736.installed',return_value='d'),patch('vision_analyzer.extract_clip_keyframes',return_value=[self.path]),patch('offline736._caption',side_effect=TimeoutError('slow')) as infer:
            result=off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',transcript=self.transcript)
        self.assertEqual(infer.call_count,1);self.assertEqual(len(result),1)
        self.assertEqual(json.loads((self.root/'vision_report737.json').read_text())['stop_reason'],'model_or_decode_failure')
    def test_budget_elapsed_stops_next_request(self):
        clock=[0.0]
        def slow(*a,**k):clock[0]+=35;return 'actual'
        with patch('offline736.time.monotonic',side_effect=lambda:clock[0]),patch('offline736.installed',return_value='d'),patch('vision_analyzer.extract_clip_keyframes',return_value=[self.path]),patch('offline736._caption',side_effect=slow) as infer:
            off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',transcript=self.transcript)
        self.assertEqual(infer.call_count,3);self.assertEqual(json.loads((self.root/'vision_report737.json').read_text())['stop_reason'],'time_budget')
    def test_no_transcript_partial_is_not_complete(self):
        with patch('offline736.installed',return_value='d'),patch('vision_analyzer.extract_clip_keyframes',return_value=[self.path]),patch('offline736._caption',side_effect=['visible',TimeoutError(),TimeoutError()]):
            with self.assertRaises(ValueError):off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',transcript=[])
    def test_dialogue_only_explicit_never_calls_ollama(self):
        self.llm.local_vision_policy='dialogue'
        with patch('offline736.installed',side_effect=AssertionError('must not call')):
            self.assertEqual(off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',transcript=self.transcript),{})
            self.assertEqual(json.loads((self.root/'vision_report737.json').read_text())['stop_reason'],'dialogue_only')
            with self.assertRaises(ValueError):off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',transcript=[])
    def test_cancelled_not_swallowed(self):
        stop=threading.Event();stop.set()
        with patch('offline736.installed',return_value='d'),patch('vision_analyzer.extract_clip_keyframes',side_effect=AssertionError('cancelled')):
            with self.assertRaises(RenderCancelledError):off.describe(self.root/'x.mp4',self.clips,self.llm,self.root/'frames',stop=stop,transcript=self.transcript)
    def test_paddle_options_disable_onednn_use_local_weights(self):
        det=self.root/'det';rec=self.root/'rec'
        for p in (det,rec):p.mkdir();(p/'inference.pdiparams').write_bytes(b'fixture')
        args=oc.paddle_options(NS(DET_MODEL_PATH=str(det),REC_MODEL_PATH=str(rec),DET_MODEL_NAME='det',REC_MODEL_NAME='rec'))
        self.assertIs(args['enable_mkldnn'],False);self.assertEqual(args['device'],'cpu');self.assertEqual(args['text_recognition_model_dir'],str(rec))
        self.assertGreaterEqual(args['cpu_threads'],1);self.assertLessEqual(args['cpu_threads'],6)
    def test_missing_ocr_weights_no_implicit_download(self):
        with self.assertRaises(RuntimeError):oc.paddle_options(NS(DET_MODEL_PATH=None,REC_MODEL_PATH=None))
    def test_pir_detection(self):
        e=ValueError('ConvertPirAttribute2RuntimeAttribute not support');self.assertIn('KIEM_TRA_OCR_737',str(oc.explain(e)))
        x=ValueError('invalid NAL');self.assertIs(oc.explain(x),x)
    def test_bad_source_probe_reports_stderr(self):
        with patch('vse_fast734.subprocess.run',side_effect=subprocess.CalledProcessError(69,'ffmpeg',stderr=b'Invalid NAL unit size')):
            with self.assertRaisesRegex(RuntimeError,'Invalid NAL'):vse.strict_video_probe(self.root/'x.mp4',5)
    def test_video_probe_does_not_decode_broken_audio(self):
        with patch('vse_fast734.subprocess.run') as call:vse.strict_video_probe(self.root/'x.mp4',5)
        args=call.call_args.args[0];self.assertIn('-an',args);self.assertIn('-err_detect',args);self.assertIn('0:v:0',args)
    def test_eta_does_not_extrapolate_slow_vision_to_all_windows(self):
        tm=[0.];c=JobClock('auto',{'offline_pipeline':True,'local_vision_policy':'auto','writer':'gemini','vision':True,'ai_audit':False},{'seconds':1380},now=lambda:tm[0])
        c.units('vision',0,24);tm[0]=60;c.units('vision',1,24)
        future=c.snapshot();self.assertLess(future['eta_sec'],600);self.assertEqual(c.plan['write'],115)
        tm[0]=65;c.units('context',0,1);tm[0]=70
        r=c.timing_report();self.assertEqual(r['stage_seconds']['vision'],65);self.assertEqual(r['stage_seconds']['context'],5)
    def test_offline_tts_recovery_preserves_project_and_reports_failure(self):
        import studio_server as server
        p=self.root/'episode';p.mkdir()
        (p/'script.json').write_text('{"saved":true}')
        (p/'saved.wav').write_bytes(b'unchanged')
        def fail(project,opts,*args):
            opts['_ready']=opts['_voice_failed']=True
            raise RuntimeError('offline model failure')
        job=dict(group='test',action='auto',ids=['episode'],series=False,stop=threading.Event(),rows=[{}],done=False)
        with patch.object(server,'folder',return_value=p),patch.object(server,'state',return_value={'name':'episode','seconds':100}),patch.object(server,'single',side_effect=fail),patch.object(server,'update') as update:
            server.work(job,{'offline_pipeline':True,'voice_provider':'vieneu_tts','writer':'manual'})
        self.assertTrue(job['rows'][0]['recoverable'])
        self.assertFalse(job['rows'][0]['ok'])
        self.assertEqual(update.call_args.kwargs['recovery']['reason'],'local_tts')
        self.assertEqual((p/'saved.wav').read_bytes(),b'unchanged')
        self.assertEqual((p/'script.json').read_text(),'{"saved":true}')
        self.assertFalse(json.loads((p/'performance737.json').read_text())['completed'])

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required')
    def test_sample_reader_real_media_and_cache_cleanup(self):
        video=self.root/'sample.mp4';subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=25:d=4','-c:v','libx264','-threads','1',str(video)],check=True)
        obj=vse.SampleReader(video,vse.sample_intervals(4,'fast'),115,320,180)
        try:
            a=obj.get(.5);b=obj.get(2.5);self.assertEqual(a.shape,(65,320,3));self.assertFalse((a==b).all());tmp=Path(obj.tmp.name)
        finally:obj.close()
        self.assertFalse(tmp.exists())

if __name__=='__main__':unittest.main()
