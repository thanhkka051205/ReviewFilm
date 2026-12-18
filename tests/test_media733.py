import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
import media733 as m
import subtitle732 as sub
import hardsub731 as hs
from config import RenderCancelledError


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'requires ffmpeg + ffprobe')
class Media733Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup);self.p=Path(d.name)
    def video(self, audio=0):
        f=self.p/'Tap 10 VietSub.mp4'
        cmd=['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=12']
        for n in range(audio):cmd+=['-f','lavfi','-i',f'sine=frequency={400+400*n}:sample_rate=16000']
        cmd+=['-map','0:v:0']
        for n in range(audio):cmd+=['-map',f'{n+1}:a:0','-metadata:s:a:'+str(n),'language='+('jpn' if n==0 else 'vie')]
        cmd+=['-t','4','-c:v','libx264','-threads:v','1','-pix_fmt','yuv420p','-c:a','aac',str(f)]
        subprocess.run(cmd,check=True);return f
    def test_no_audio_is_precise(self):
        f=self.video();d=m.inspect_media(f);self.assertEqual(len(d['video']),1);self.assertEqual(d['audio'],[])
        with self.assertRaisesRegex(m.MediaReadError,'không có rãnh âm thanh'):
            m.decode_pcm(f,self.p/'out.pcm')
        self.assertFalse((self.p/'out.pcm').exists())
    def test_two_audio_tracks_preserve_selection(self):
        f=self.video(2);src=hashlib.sha256(f.read_bytes()).hexdigest();info=m.inspect_media(f)
        self.assertEqual([x['language'] for x in info['audio']],['jpn','vie'])
        r=m.decode_pcm(f,self.p/'two.pcm',1)
        self.assertEqual(r['selected']['language'],'vie');self.assertAlmostEqual(r['decoded_seconds'],4,delta=.2)
        import numpy as np
        a=np.fromfile(self.p/'two.pcm',dtype='<f4')[:16000]
        peak=np.argmax(np.abs(np.fft.rfft(a)))
        self.assertAlmostEqual(peak,800,delta=2)
        with self.assertRaisesRegex(m.MediaReadError,'chỉ có 2 rãnh'):
            m.decode_pcm(f,self.p/'missing.pcm',2)
        self.assertEqual(src,hashlib.sha256(f.read_bytes()).hexdigest())
    def test_corrupt_file_has_ffprobe_error(self):
        f=self.p/'damaged.mp4';f.write_bytes(b'not a video')
        d=m.diagnose(f);self.assertIn('probe_error',d)
        self.assertIn('ffprobe',d['probe_error'])
        self.assertTrue('Invalid data' in d['probe_error'] or 'moov atom' in d['probe_error'])
    def test_audio_decoder_retries_and_discards_partial(self):
        f=self.video(1);p=self.p/'out.pcm';real=m.run_cancellable_subprocess
        calls=[]
        def fail_first(cmd,**kw):
            if cmd[0]=='ffmpeg':
                calls.append(cmd)
                if len(calls)==1:
                    p.write_bytes(b'partial');raise subprocess.CalledProcessError(1,cmd,stderr=b'filter error test')
                self.assertFalse(p.exists())
            return real(cmd,**kw)
        with patch.object(m,'run_cancellable_subprocess',side_effect=fail_first):r=m.decode_pcm(f,p)
        self.assertEqual(len(calls),2);self.assertEqual(r['filter'],'aresample=async=1:first_pts=0');self.assertGreater(p.stat().st_size,4)
    def test_failed_decode_keeps_stderr_and_cleans_partial(self):
        f=self.video(1);p=self.p/'bad.pcm';real=m.run_cancellable_subprocess
        def fail(cmd,**kw):
            if cmd[0]=='ffmpeg':
                p.write_bytes(b'x'*64);raise subprocess.CalledProcessError(1,cmd,stderr=b'Invalid packet during decoding')
            return real(cmd,**kw)
        with patch.object(m,'run_cancellable_subprocess',side_effect=fail):
            with self.assertRaisesRegex(m.MediaReadError,'Invalid packet during decoding'):m.decode_pcm(f,p)
        self.assertFalse(p.exists())
    def test_cancel_cleans_partial(self):
        f=self.video(1);p=self.p/'bad.pcm';real=m.run_cancellable_subprocess
        def cancel(cmd,**kw):
            if cmd[0]=='ffmpeg':
                p.write_bytes(b'partial');raise RenderCancelledError('cancel')
            return real(cmd,**kw)
        with patch.object(m,'run_cancellable_subprocess',side_effect=cancel):
            with self.assertRaises(RenderCancelledError):m.decode_pcm(f,p)
        self.assertFalse(p.exists())
    def test_hardsub_retry_and_no_partial_cache(self):
        f=self.video();real=hs.run_cancellable_subprocess;calls=[]
        def fail_first(cmd,**kw):
            calls.append(cmd)
            if len(calls)==1:
                Path(cmd[-1].replace('%06d','000000')).write_bytes(b'junk'*100)
                raise subprocess.CalledProcessError(69,cmd,stderr=b'encoder init failed')
            self.assertFalse(Path(cmd[-1].replace('%06d','000000')).exists())
            return real(cmd,**kw)
        with patch.object(hs,'run_cancellable_subprocess',side_effect=fail_first):
            frames=hs.sample_frames(f,self.p,4,1,False)
        self.assertEqual(len(frames),4);self.assertEqual(len(calls),2);self.assertIn('mjpeg',calls[1])
        with patch.object(hs,'run_cancellable_subprocess',side_effect=AssertionError('cache expected')):
            self.assertEqual(hs.sample_frames(f,self.p,4,1,False),frames)
    def test_short_decode_refused(self):
        f=self.video(1);p=self.p/'short.pcm';real=m.run_cancellable_subprocess
        def short(cmd,**kw):
            if cmd[0]=='ffmpeg':
                p.write_bytes(b'\0'*6400);return subprocess.CompletedProcess(cmd,0,b'',b'')
            return real(cmd,**kw)
        with patch.object(m,'run_cancellable_subprocess',side_effect=short):
            with self.assertRaisesRegex(m.MediaReadError,'không dùng bản thiếu'):m.decode_pcm(f,p)
        self.assertFalse(p.exists())
    def test_dual_failure_preserves_report(self):
        f=self.video();project=self.p/'proj';project.mkdir();old=project/'input.srt';old.write_text('keep me')
        def speech(*a,**kw):m.decode_pcm(f,project/'no.pcm')
        with patch.object(sub,'local_screen',side_effect=ValueError('Chưa cài VSE Offline')):
            with self.assertRaisesRegex(m.MediaReadError,'Chưa cài VSE Offline'):
                sub.extract(f,project,4,{'subtitle_mode':'both'},speech_fn=speech,embedded_fn=lambda *a:[])
        report=json.loads((project/sub.REPORT).read_text());self.assertEqual(report['media']['audio'],[]);self.assertFalse(report['complete'])
        self.assertEqual(old.read_text(),'keep me');self.assertIn('không có rãnh âm thanh',report['errors']['speech'])
    def test_api_check(self):
        import studio_server as ui
        f=self.video(2);pid='a'*32;p=self.p/pid;p.mkdir();shutil.copyfile(f,p/'film.mp4')
        ui.write_json(p/'state.json',{'id':pid,'name':'Tap 10','original':'film.mp4','seconds':4,'draft':[],'files':[]})
        with patch.object(ui,'ROOT',self.p):r=ui.check_project_media(pid)
        self.assertEqual(r['media']['audio'][1]['track'],2);self.assertEqual(r['media']['scope'],'metadata_only');self.assertTrue((p/'media_check733.json').is_file())

if __name__=='__main__':unittest.main()
