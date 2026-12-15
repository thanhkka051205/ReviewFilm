import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile
from fastapi import UploadFile
import studio_server as ui
from batch731 import workers, ordered_map, valid_cues
from hardsub731 import sample_frames
from install_voicebox731 import choose_asset, PREFIX
from config import RenderCancelledError


def body(text='Loi tap', end='01,000'):
    return f'1\n00:00:00,000 --> 00:00:{end}\n{text}\n'.encode('utf8')

class Batch731(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.ids=['a'*32,'b'*32,'c'*32]
        for i,pid in enumerate(self.ids):
            p=self.root/pid;p.mkdir();(p/'src.mp4').write_bytes(b'mock')
            ui.write_json(p/'state.json',dict(id=pid,name=f'Tap {i+1}',seconds=8,target=4,original='src.mp4',subs='',draft=[],files=[],settings={}))
    def test_upload_timed_txt_and_bad_time_keeps_old(self):
        with patch.object(ui,'ROOT',self.root):
            for i,pid in enumerate(self.ids):
                ui.srt(pid,UploadFile(file=io.BytesIO(body(f'Tap {i+1}')),filename=f'Tap {i+1}.txt'))
            p=self.root/self.ids[1]; before=(p/'input.srt').read_bytes()
            with self.assertRaises(ValueError):ui.srt(self.ids[1],UploadFile(file=io.BytesIO(body('sai tap','50,000')),filename='bad.srt'))
            self.assertEqual((p/'input.srt').read_bytes(),before)
            self.assertEqual((p/'loi_phu_de.txt').read_text(encoding='utf-8-sig').strip(),'Tap 2')
            self.assertFalse(ui.state(p)['source_changed'])
    def test_batch_extract_reuse_existing_and_collect_zip(self):
        with patch.object(ui,'ROOT',self.root),patch.object(ui.POOL,'submit') as submit,patch.object(ui,'extract_accurate_source_srt',side_effect=AssertionError('should reuse SRT')):
            for i,pid in enumerate(self.ids):ui.srt(pid,UploadFile(file=io.BytesIO(body(f'Tap {i+1}')),filename=f'Tap {i+1}.srt'))
            ans=ui.run('extract_srt',dict(ids=self.ids,writer='manual',series_mode='season',worker_count=2))
            fn,*args=submit.call_args.args;fn(*args)
            j=ui.jobs.pop(ans['id']);self.assertTrue(all(r.get('ok') for r in j['rows']),j);self.assertEqual(j['series_mode'],'independent')
            first=self.root/self.ids[0]; self.assertIn('Phu_de_va_loi_thoai.zip',j['combined'][0]['name'])
            with zipfile.ZipFile(next(first.glob('phu_de_hang_loat/*/*.zip'))) as z:
                self.assertIn('03_Tap 3.txt',z.namelist());self.assertIn('Tap 2',z.read('02_Tap 2.srt').decode());self.assertEqual(len(z.namelist()),7)
    def test_parallel_bounded_order(self):
        active=0;peak=0;lock=threading.Lock();barrier=threading.Barrier(2)
        def task(i):
            nonlocal active,peak
            with lock:active+=1;peak=max(peak,active)
            barrier.wait(timeout=3);time.sleep(.015 if i%2 else .03)
            with lock:active-=1
            return i
        self.assertEqual(ordered_map(task,range(4),{'worker_count':2}),list(range(4)));self.assertEqual(peak,2)
        self.assertEqual(workers({'worker_count':20},20),3)
    def test_failed_subtitle_does_not_overwrite_existing(self):
        with patch.object(ui,'ROOT',self.root):
            p=self.root/self.ids[0];ui.srt(self.ids[0],UploadFile(file=io.BytesIO(body('giu')),filename='good.srt'))
            old=(p/'input.srt').read_bytes()
            with patch.object(ui,'extract_accurate_source_srt',side_effect=TimeoutError('OCR')):
                with self.assertRaises(TimeoutError):ui.single(p,dict(writer='manual',subtitle_force=True),'extract_srt',lambda *a:None,None)
            self.assertEqual((p/'input.srt').read_bytes(),old)
    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required')
    def test_hardsub_sample_once_and_cache(self):
        f=self.root/'short.mp4'
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=12','-t','4','-c:v','libx264','-threads','1',str(f)],check=True)
        import hardsub731 as h
        orig=h.run_cancellable_subprocess
        with patch.object(h,'run_cancellable_subprocess',wraps=orig) as call:
            first=sample_frames(f,self.root,4,1,False)
            again=sample_frames(f,self.root,4,1,False)
            self.assertEqual(first,again);self.assertEqual(len(first),4);self.assertEqual(call.call_count,1)
            self.assertTrue(all(t<4 and x.is_file() for t,x in first))
    def test_voicebox_digest_guard(self):
        asset=dict(name='voicebox_x64.msi',browser_download_url=PREFIX+'voicebox_x64.msi',digest='sha256:'+'a'*64)
        self.assertEqual(choose_asset({'assets':[asset]})[-1],'a'*64)
        with self.assertRaises(ValueError):choose_asset({'assets':[dict(asset,digest='')]})
        with self.assertRaises(ValueError):choose_asset({'assets':[dict(asset,browser_download_url='https://example.com/a.msi')]})

if __name__=='__main__':unittest.main()
