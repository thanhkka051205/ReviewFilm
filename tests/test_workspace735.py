import json
import os
from pathlib import Path
import tempfile
import shutil
import subprocess
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
import studio_server as ui
import vse_fast734 as vse

class Workspace735(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.root=Path(td.name)
        rootpatch=patch.object(ui,'ROOT',self.root);rootpatch.start();self.addCleanup(rootpatch.stop)
    def test_preferences_no_keys_and_scoped_confirmation(self):
        a={'writer':'gemini','billing_mode':'free','model_policy':'latest','subtitle_quality':'fast','resize':'720','title':'Tập riêng','writer_key':'raw-secret','free_project_confirmed':True}
        out=ui.save_preferences({'settings':a,'writer':'gemini','writer_key':'test-aaa,test-bbb','free_project_confirmed':True,'layout':'wide'})
        self.assertTrue(out['confirmed'])
        raw=(self.root/'studio_preferences735.json').read_text()
        for value in ('test-aaa','test-bbb','raw-secret','Tập riêng','writer_key'):
            self.assertNotIn(value,raw)
        self.assertEqual(ui.init()['desktop_layout'],'wide');self.assertEqual(ui.init()['preferences']['subtitle_quality'],'fast')
        check=lambda key:ui.preference_confirmation(dict(writer='gemini',billing_mode='free',writer_key=key))['confirmed']
        self.assertTrue(check('test-bbb;test-aaa'));self.assertFalse(check('test-bbb'));self.assertFalse(check('new-key'))
        ui.save_preferences({'settings':a,'writer':'gemini','writer_key':'test-bbb;test-aaa','free_project_confirmed':False})
        self.assertFalse(check('test-aaa,test-bbb'))
    def test_environment_key_change_invalidates_confirmation(self):
        env=ui.WRITERS['gemini'][1]
        s={'writer':'gemini','billing_mode':'free','writer_key':''}
        with patch.dict(os.environ,{env:'first'}):
            ui.save_preferences({'settings':s,'writer':'gemini','free_project_confirmed':True})
            self.assertTrue(ui.preference_confirmation(s)['confirmed'])
        with patch.dict(os.environ,{env:'other'}):self.assertFalse(ui.preference_confirmation(s)['confirmed'])
    def test_no_blank_or_paid_confirmation(self):
        env=ui.WRITERS['gemini'][1]
        with patch.dict(os.environ,{env:''}):
            r=ui.save_preferences({'settings':{'writer':'gemini','billing_mode':'free'},'writer':'gemini','free_project_confirmed':True})
            self.assertFalse(r['confirmed'])
        self.assertEqual(ui.free_key_signature({'writer':'gemini','billing_mode':'paid','writer_key':'test'}),'')
    def test_vsf_retries_other_decoder_and_never_copies_partial(self):
        folder=self.root/'work';raw=folder/'raw.srt';log=self.root/'vsf.log';calls=[]
        cmd=['vsf','-o',str(folder),'-ces',str(raw),'--open_video_opencv']
        def detect(cmd,folder,raw,log,duration,report):
            calls.append(cmd);folder.mkdir(exist_ok=True);log.write_text('fixture')
            if len(calls)==1:
                raw.write_text('partial')
                raise RuntimeError('exit 1: decode error')
            raw.write_text('1\n00:00:00,500 --> 00:00:01,500\n\n');return [(.5,1.5)]
        with patch.object(vse,'detect',side_effect=detect):
            cues,errors=vse.detect_recover(cmd,folder,raw,log,2,lambda *a:None)
        self.assertEqual(cues,[(.5,1.5)]);self.assertEqual(len(errors),1)
        self.assertIn('--open_video_ffmpeg',calls[1]);self.assertEqual(vse.timing_cues(raw,2),cues)
        self.assertTrue(log.with_name('vsf_retry.log').is_file())
    def test_both_decoders_fail_sample_only(self):
        folder=self.root/'work';raw=folder/'raw.srt';log=self.root/'vsf.log';cmd=['vsf','-o',str(folder),'-ces',str(raw),'--open_video_ffmpeg']
        with patch.object(vse,'detect',side_effect=RuntimeError('bad video')) as mock:
            cues,errors=vse.detect_recover(cmd,folder,raw,log,2,lambda *a:None)
        self.assertIsNone(cues);self.assertEqual(mock.call_count,2);self.assertEqual(len(errors),2)
        self.assertEqual(vse.sample_intervals(2.2,'auto'),[(0,.5),(.5,1),(1,1.5),(1.5,2),(2,2.2)])
        self.assertEqual(vse.merge_sample_rows([(0,1,'Đi'),(1,2,'Đi'),(2,3,''),(3,4,'Đi'),(4,5,'Di')]),[(0,2,'Đi'),(3,4,'Đi'),(4,5,'Di')])
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_sample_fallback_real_video_mock_ocr(self):
        import platform
        if platform.system()!='Linux':self.skipTest('Linux fixture')
        video=self.root/'sample.mp4';repo=self.root/'vse';binary=repo/'backend/subfinder/linux/VideoSubFinderCli.run';binary.parent.mkdir(parents=True);binary.write_text('fixture')
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','color=red:size=320x180:rate=12:d=1.5','-f','lavfi','-i','color=blue:size=320x180:rate=12:d=1.5','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(video)],check=True)
        seen=[]
        class Recognizer:
            def predict(self,frame):
                seen.append(frame.shape);b,g,r=frame.mean(axis=(0,1));return [],[('red' if r>b else 'blue',.99)]
        accel=NS(has_cuda=lambda:False,set_enabled=lambda _:None)
        conf=NS(hardwareAcceleration=NS(value=True),mode=NS(value='auto'),videoSubFinderDecoder=NS(value=NS(value='OPENCV')))
        modules={'backend.config':NS(config=conf,qconfig=NS(set=lambda *a,**k:None)),'backend.tools.hardware_accelerator':NS(HardwareAccelerator=NS(instance=lambda:accel)),'backend.tools.ocr':NS(OcrRecogniser=Recognizer)}
        args=NS(repo=str(repo),video=str(video),cache=str(self.root/'cache'),duration=3,mode='fast',region='bottom',vsf_log=str(self.root/'vsf.log'),quality_report=str(self.root/'quality.json'))
        with patch.dict(sys.modules,modules),patch.object(vse,'detect_recover',return_value=(None,['opencv failed','ffmpeg failed'])):
            vse.run(args,lambda *a:None)
            report=json.loads((self.root/'quality.json').read_text());self.assertEqual(report['timing_mode'],'sampled_approximate');self.assertEqual(report['candidates'],3);self.assertEqual(len(seen),2)
            self.assertIn('red',video.with_suffix('.srt').read_text());self.assertIn('blue',video.with_suffix('.srt').read_text())
            vse.run(args,lambda *a:None);self.assertEqual(len(seen),2)
    def test_log_tail_shows_decoder_error(self):
        f=self.root/'log';f.write_text('progress\nError: invalid video packet\nprogress\n')
        self.assertIn('invalid video packet',vse.log_tail(f))

if __name__=='__main__':unittest.main()
