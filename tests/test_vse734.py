import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess
import threading
from types import SimpleNamespace as NS
import vse_fast734 as v
import subtitle732 as sub

class VSE734(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.p=Path(td.name)
    def test_vsf_log_pipe_cannot_block(self):
        folder=self.p/'scan';raw=folder/'raw.srt';log=self.p/'vsf.log';events=[]
        cmd=[sys.executable,'-c',"import sys;from pathlib import Path;sys.stdout.write('A'*250000);sys.stderr.write('B'*250000);Path(sys.argv[1]).write_text('1\\n00:00:00,500 --> 00:00:01,500\\n\\n')",str(raw)]
        cues=v.detect(cmd,folder,raw,log,2,lambda *a:events.append(a))
        self.assertEqual(cues,[(.5,1.5)]);self.assertGreaterEqual(log.stat().st_size,500000);self.assertEqual(events[-1][1],'detect_done')
    def test_vsf_failure_never_publishes_partial(self):
        folder=self.p/'scan';raw=folder/'raw.srt';log=self.p/'vsf.log'
        cmd=[sys.executable,'-c',"from pathlib import Path;import sys;Path(sys.argv[1]).write_text('1\\n00:00:00,500 --> 00:00:01,500\\n');sys.exit(8)",str(raw)]
        with self.assertRaisesRegex(RuntimeError,'exit 8'):v.detect(cmd,folder,raw,log,2,lambda *a:None)
    def test_timing_validation_and_utf16(self):
        p=self.p/'time.srt';p.write_text('1\n00:00:00,500 --> 00:00:01,000\n\n',encoding='utf-16');self.assertEqual(v.timing_cues(p,2),[(.5,1)])
        p.write_text('00:00:00,500 --> 00:00:10,000',encoding='utf-8')
        with self.assertRaises(ValueError):v.timing_cues(p,2)
    def test_resume_after_failed_frame(self):
        cues=[(0,1),(2,3),(4,5)];cache=self.p/'cache';seen=[];events=[]
        def read(ts):
            seen.append(ts)
            if ts>2:raise RuntimeError('bad decoder')
            return 'Xin chào',.96
        with self.assertRaises(RuntimeError):v.recognize_candidates(cues,cache,read,'auto',lambda *a:events.append(a))
        self.assertEqual(len(list(cache.glob('*.json'))),1)
        seen=[]
        def good(ts):seen.append(ts);return 'Câu khác',.95
        rows,warnings,reused=v.recognize_candidates(cues,cache,good,'auto',lambda *a:events.append(a))
        self.assertEqual(seen,[2.5,4.5]);self.assertEqual(rows[0][2],'Xin chào');self.assertEqual(reused,1);self.assertEqual(events[-1][2:4],(3,3));self.assertEqual(warnings,[])
    def test_balanced_rechecks_weak_and_preserves_actual_text(self):
        results=iter([('Đừng di',.51),('Đừng đi',.96),('Đi tiếp',.96)]);read=[]
        def recognize(ts):read.append(ts);return next(results)
        rows,warnings,reused=v.recognize_candidates([(0,1),(2,3)],self.p/'cache',recognize,'auto',lambda *a:None)
        self.assertEqual(read,[.5,.2,2.5]);self.assertEqual(rows[0][2],'Đừng đi');self.assertTrue(warnings[0]['disagree']);self.assertEqual(reused,0)
    def test_accurate_reads_three_samples_and_chooses_agreement(self):
        samples=iter([('A',.99),('B',.90),('B',.91)])
        rows,warnings,_=v.recognize_candidates([(0,1)],self.p/'cache',lambda ts:next(samples),'accurate',lambda *a:None)
        self.assertEqual(rows[0][2],'B');self.assertTrue(warnings[0]['disagree'])
    def test_missing_text_does_not_invent_or_extend(self):
        rows,warnings,_=v.recognize_candidates([(0,1),(2,3),(4,5)],self.p/'cache',lambda ts:('' if 2<ts<3 else 'Lời nói',.9),'fast',lambda *a:None)
        v.save_srt(self.p/'a.srt',rows)
        from script_generator import parse_srt_file
        cues=parse_srt_file(self.p/'a.srt');self.assertEqual([(c['start'],c['end']) for c in cues],[(0,1),(4,5)]);self.assertEqual(warnings[0]['text'],'')
    def test_parent_bridge_real_process_and_progress(self):
        base=self.p/'studio';base.mkdir();repo=base/'vendor'/'vse732';repo.mkdir(parents=True)
        work=self.p/'work';video=self.p/'Tap 10.mp4';video.write_bytes(b'fake video');events=[]
        (base/'vse_bridge732.py').write_text('''import sys,json,time\nfrom pathlib import Path\na=dict(zip(sys.argv[1::2],sys.argv[2::2]))\np=Path(a['--progress']); p.write_text(json.dumps(dict(percent=33,phase='ocr',done=0,total=2,message='OCR 0/2')))\ntime.sleep(0.8)\np.write_text(json.dumps(dict(percent=66,phase='ocr',done=2,total=2,message='OCR 2/2')))\ntime.sleep(0.5)\nPath(a['--video']).with_suffix('.srt').write_text('1\\n00:00:00,000 --> 00:00:01,000\\nHello\\n')\n''')
        with patch.object(sub,'BASE',base),patch.object(sub,'vse_paths',return_value=(Path(sys.executable),repo,True)):
            r=sub.run_vse(video,work,4,'vi','balanced','bottom',cb=lambda n,m:events.append((n,m)))
        self.assertEqual(r[0]['text'],'Hello');self.assertTrue(any('OCR 0/2' in m for n,m in events));self.assertTrue(any('OCR 2/2' in m for n,m in events))
        self.assertEqual(video.read_bytes(),b'fake video')
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_real_video_frame_seek_crop_and_resume(self):
        import cv2,platform
        if platform.system()!='Linux':self.skipTest('Linux fixture')
        video=self.p/'source.mp4';repo=self.p/'vse';binary=repo/'backend/subfinder/linux/VideoSubFinderCli.run';binary.parent.mkdir(parents=True);binary.write_text('fixture')
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','color=red:size=320x180:rate=12:d=1.5','-f','lavfi','-i','color=blue:size=320x180:rate=12:d=1.5','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(video)],check=True)
        cache=self.p/'cache';rec=[];events=[];configs=[]
        class Recognizer:
            def predict(self,image):
                rec.append(image.shape);b,g,r=image.mean(axis=(0,1));return [],[('red' if r>b else 'blue',.99)]
        accel=NS(has_cuda=lambda:False,set_enabled=lambda _:None)
        conf=NS(hardwareAcceleration=NS(value=True),mode=NS(value='auto'),videoSubFinderDecoder=NS(value=NS(value='OPENCV')))
        modules={'backend.config':NS(config=conf,qconfig=NS(set=lambda *a,**kw:configs.append(a))), 'backend.tools.hardware_accelerator':NS(HardwareAccelerator=NS(instance=lambda:accel)), 'backend.tools.ocr':NS(OcrRecogniser=Recognizer)}
        def detect(cmd,folder,raw,log,duration,report):
            self.assertNotIn('--use_cuda',cmd);raw.write_text('1\n00:00:00,200 --> 00:00:01,000\n\n2\n00:00:01,800 --> 00:00:02,800\n\n');return v.timing_cues(raw,duration)
        args=NS(repo=str(repo),video=str(video),cache=str(cache),duration=3,mode='auto',region='bottom',vsf_log=str(self.p/'vsf.log'),quality_report=str(self.p/'quality.json'))
        with patch.dict(sys.modules,modules),patch.object(v,'detect',side_effect=detect):v.run(args,lambda *a:events.append(a))
        self.assertEqual(rec,[(65,320,3),(65,320,3)]);self.assertEqual(configs[-1][1],'fast')
        from script_generator import parse_srt_file
        self.assertEqual([c['text'] for c in parse_srt_file(video.with_suffix('.srt'))],['red','blue'])
        with patch.dict(sys.modules,modules),patch.object(v,'detect',side_effect=AssertionError('timing cache expected')):v.run(args,lambda *a:events.append(a))
        self.assertEqual(len(rec),2);self.assertEqual(json.loads((self.p/'quality.json').read_text())['cached'],2)

if __name__=='__main__':unittest.main()
