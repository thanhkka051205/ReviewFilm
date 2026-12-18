import json
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
import shutil
import subprocess
import time
import numpy as np
import subtitle732 as sub
from config import RenderCancelledError
from script_generator import parse_srt_file


class Subtitle732(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.p=Path(td.name);self.video=self.p/'Tap_7_VietSub.mp4';self.video.write_bytes(b'media')
        self.screen=[dict(start=0,end=2,text='Đừng đi vào rừng.'),dict(start=3,end=4,text='Ai đó?')]
        self.speech=[dict(start=.1,end=1.8,text='森へ行くな。'),dict(start=3.1,end=3.9,text='誰だ？')]
        self.calls=0
    def speech_fn(self,v,p,**kw):
        self.calls+=1;self.assertTrue(kw['speech_only']);self.assertEqual(kw['track'],0);self.assertIsNone(kw['language'])
        f=p/'audio.srt';sub.write_srt(self.speech,f,6);return dict(srt_path=f,source='Whisper local',language='ja')
    def get(self,**opts):
        return sub.extract(self.video,self.p,6,opts,speech_fn=self.speech_fn,embedded_fn=lambda *a:[],stop=None)
    def test_both_distinct_and_cached(self):
        with patch.object(sub,'local_screen',return_value=(self.screen,'VSE')) as ocr:
            first=self.get(subtitle_mode='both');second=self.get(subtitle_mode='both')
        self.assertTrue(first['complete']);self.assertEqual(first['primary_kind'],'screen');self.assertEqual(second['tracks']['speech']['language'],'ja')
        self.assertEqual(self.calls,1);self.assertEqual(ocr.call_count,1)
        self.assertEqual(parse_srt_file(self.p/'source_screen.srt')[0]['text'],self.screen[0]['text'])
        self.assertEqual(parse_srt_file(self.p/'loi_thoai_goc.srt')[0]['text'],self.speech[0]['text'])
        self.assertEqual(len(sub.extra_dialogue(self.video,self.p,self.screen)),2)
        self.assertEqual(json.loads((self.p/sub.REPORT).read_text())['alignment'][0]['speech_ids'],[1])
    def test_failed_screen_retries_and_keeps_speech(self):
        with patch.object(sub,'local_screen',side_effect=[TimeoutError('server cooling'),(self.screen,'VSE')]):
            first=self.get(subtitle_mode='both');self.assertFalse(first['complete']);self.assertEqual(first['primary_kind'],'speech')
            existing=self.p/'input.srt';sub.atomic_copy(first['primary'],existing)
            second=sub.extract(self.video,self.p,6,{'subtitle_mode':'both'},speech_fn=self.speech_fn,embedded_fn=lambda *a:[],existing=existing)
        self.assertEqual(self.calls,1);self.assertTrue(second['complete']);self.assertEqual(second['primary_kind'],'screen')
    def test_imported_primary_preserved(self):
        existing=self.p/'input.srt';sub.write_srt([dict(start=0,end=1,text='Bản dịch đã nhập')],existing,6)
        with patch.object(sub,'local_screen',return_value=(self.screen,'VSE')):
            result=sub.extract(self.video,self.p,6,{'subtitle_mode':'both'},speech_fn=self.speech_fn,embedded_fn=lambda *a:[],existing=existing)
        self.assertEqual(result['primary'],existing);self.assertEqual(parse_srt_file(existing)[0]['text'],'Bản dịch đã nhập')
    def test_auto_screen_failure_does_not_hide_missing(self):
        with patch.object(sub,'local_screen',side_effect=[TimeoutError('server cooling'),(self.screen,'VSE')]):
            first=self.get();self.assertFalse(first['complete']);existing=self.p/'input.srt';sub.atomic_copy(first['primary'],existing)
            second=sub.extract(self.video,self.p,6,{},speech_fn=self.speech_fn,embedded_fn=lambda *a:[],existing=existing)
        self.assertTrue(second['complete']);self.assertEqual(second['primary_kind'],'screen');self.assertEqual(self.calls,1)
    def test_changed_source_invalidates_track_cache(self):
        with patch.object(sub,'local_screen',return_value=(self.screen,'VSE')) as ocr:
            self.get(subtitle_mode='both');self.video.write_bytes(b'changed media');self.get(subtitle_mode='both')
        self.assertEqual(self.calls,2);self.assertEqual(ocr.call_count,2)
    def test_local_auto_never_calls_cloud(self):
        with patch.object(sub,'local_status',return_value={'vse':False,'tesseract':False}),patch.object(sub,'run_vse',side_effect=ValueError('not installed')),patch('script_generator._extract_hardsub_ocr_cues',side_effect=AssertionError('cloud must not be called')):
            result=self.get()
        self.assertFalse(result['complete']);self.assertEqual(result['primary_kind'],'speech')
    def test_auto_fallback_local_only(self):
        with patch.object(sub,'local_status',return_value={'vse':True,'tesseract':True}),patch.object(sub,'run_vse',side_effect=ValueError('decode')),patch.object(sub,'run_tesseract',return_value=self.screen) as ocr,patch('script_generator._extract_hardsub_ocr_cues',side_effect=AssertionError('no cloud')):
            result=self.get(subtitle_mode='both')
        self.assertTrue(result['complete']);self.assertIn('Tesseract',result['tracks']['screen']['engine']);self.assertEqual(ocr.call_count,1)
    def test_batch_partial_then_retry_missing_episode(self):
        import studio_server as ui
        import zipfile
        ids=['a'*32,'b'*32]
        for i,pid in enumerate(ids):
            p=self.p/pid;p.mkdir();(p/'src.mp4').write_bytes(b'mock'+bytes([i]))
            ui.write_json(p/'state.json',dict(id=pid,name=f'Tap {i+1}',seconds=6,target=4,original='src.mp4',subs='',draft=[],files=[],settings={}))
        calls=[]
        def ocr(v,*args):
            calls.append(v.parent.name)
            if v.parent.name==ids[1] and calls.count(ids[1])==1:raise TimeoutError('local failure')
            return self.screen,'VSE'
        with patch.object(ui,'ROOT',self.p),patch.object(ui.POOL,'submit') as submit,patch.object(ui,'extract_accurate_source_srt',side_effect=self.speech_fn),patch.object(sub,'local_screen',side_effect=ocr):
            def run(pids):
                ans=ui.run('extract_srt',dict(ids=pids,writer='manual',subtitle_mode='both',worker_count=2))
                fn,*args=submit.call_args.args;fn(*args);return ui.jobs.pop(ans['id'])
            job=run(ids)
            self.assertTrue(job['rows'][0]['ok'],job);self.assertTrue(job['rows'][1]['partial'],job);self.assertFalse(job['rows'][1]['ok'])
            with zipfile.ZipFile(next((self.p/ids[0]).glob('phu_de_hang_loat/*/*.zip'))) as z:
                self.assertIn('02_Tap 2/speech.srt',z.namelist());self.assertNotIn('02_Tap 2/screen.srt',z.namelist())
            job=run([ids[1]])
            self.assertTrue(job['rows'][0]['ok'],job)
            self.assertEqual(parse_srt_file(self.p/ids[1]/'input.srt')[0]['text'],self.screen[0]['text'])
        self.assertEqual(self.calls,2);self.assertEqual(calls.count(ids[0]),1);self.assertEqual(calls.count(ids[1]),2)
    def test_blank_boundary(self):
        r=sub.sample_cues([(0,'Xin chào'),(.5,'Xin chào'),(1,''),(1.5,'Xin chào'),(2,'')],3,.5)
        self.assertEqual([(x['start'],x['end']) for x in r],[(0,1),(1.5,2)])
    def test_asr_resume_and_second_pass(self):
        calls=[]
        class Engine:
            def transcribe(self,pcm,**kw):
                calls.append(kw['beam_size']);return [NS(start=.1,end=.6,text='Xin chào',avg_logprob=-1.1,compression_ratio=1,no_speech_prob=.05,words=[NS(word='Xin',start=.1,end=.3,probability=.9),NS(word='chào',start=.3,end=.6,probability=.9)])],NS(language='vi')
        pcm=np.zeros(16000,dtype=np.float32);kwargs={'beam_size':5}
        a,l=sub.listen_cached(Engine(),pcm,kwargs,None,None,self.p/'cache',['source'],'accurate');b,_=sub.listen_cached(Engine(),pcm,kwargs,None,None,self.p/'cache',['source'],'accurate')
        self.assertEqual(calls,[5,3]);self.assertEqual(l,'vi');self.assertEqual(a[0].words[1].word,b[0].words[1].word)
        self.assertEqual(json.loads(next((self.p/'cache').glob('*quality.json')).read_text())['warnings'][0]['status'],'second_pass_agreement')
    def test_cancel_never_commits_missing_track(self):
        event=threading.Event();event.set()
        with self.assertRaises(RenderCancelledError):
            sub.extract(self.video,self.p,6,{'subtitle_mode':'both'},speech_fn=self.speech_fn,embedded_fn=lambda *a:[],stop=event)
        self.assertFalse((self.p/'source_screen.srt').exists())
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('tesseract'),'ffmpeg+tesseract required')
    def test_real_local_ocr_video_and_cache(self):
        from PIL import Image,ImageDraw,ImageFont
        fonts=[Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),Path('C:/Windows/Fonts/arial.ttf')];fontpath=next((f for f in fonts if f.is_file()),None)
        if not fontpath or 'vie' not in subprocess.run(['tesseract','--list-langs'],capture_output=True,text=True).stdout.splitlines():self.skipTest('Vietnamese OCR/font not installed')
        font=ImageFont.truetype(str(fontpath),34)
        texts=['Đừng đi vào rừng.','','Cậu nhìn thấy gì?'];durs=[3,1,3]
        for i,(text,dur) in enumerate(zip(texts,durs)):
            im=Image.new('RGB',(960,540),'black');ImageDraw.Draw(im).text((480,472),text,font=font,fill='white',anchor='mm');im.save(self.p/f'v{i}.png')
            subprocess.run(['ffmpeg','-y','-v','error','-loop','1','-i',str(self.p/f'v{i}.png'),'-t',str(dur),'-r','12','-pix_fmt','yuv420p','-c:v','libx264','-threads','1',str(self.p/f'v{i}.mp4')],check=True)
        (self.p/'list.txt').write_text(''.join(f"file '{(self.p/f'v{i}.mp4').as_posix()}'\n" for i in range(3)))
        subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(self.p/'list.txt'),'-c','copy',str(self.video)],check=True)
        work=self.p/'work';work.mkdir();start=time.monotonic();r=sub.run_tesseract(self.video,work,7,'vi','balanced','bottom');first=time.monotonic()-start
        start=time.monotonic()
        with patch.object(sub,'tesseract_batch',side_effect=AssertionError('cache should avoid OCR')):r2=sub.run_tesseract(self.video,work,7,'vi','balanced','bottom')
        again=time.monotonic()-start
        print(f'Real OCR: {r}; first {first:.3f}s, cached {again:.3f}s')
        self.assertEqual(r,r2);self.assertEqual(len(r),2);self.assertEqual([(c['start'],c['end']) for c in r],[(0,3),(4,7)])
        # Don't make a version-dependent OCR model's exact text a software contract.
        self.assertTrue(all(c['text'] for c in r))

if __name__=='__main__':unittest.main()
