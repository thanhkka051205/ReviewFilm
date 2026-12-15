"""V7.24 regressions, including real FFmpeg render and mock ASR retake."""
from dataclasses import replace
import json, math, shutil, subprocess, sys, unittest, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import soundfile as sf
from config import ReviewConfig, VideoOutputConfig
from scene_extractor import HighlightClip, story_windows
from script_generator import ScriptSegment, ReviewScript, parse_srt_file
from review_timeline import Timeline, TimelineCut, validate_reference_cuts, render_cut, output_spans, export_timeline, clip_for_cut, prepare_timeline
from smart_review import shot_ranges,sample_times,plan_shots,source_analysis,final_qa
from speech_audit724 import auto_audit,error_rate
from studio_recording import digest

class Smart724(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
        self.src=self.p/'source.mp4';self.src.touch()
        self.cfg=ReviewConfig(input_video=self.src,output_dir=self.p,edit_profile='lucia_story_v1',video=VideoOutputConfig(width=320,height=180,fps=30),movie_title='Test')
        self.item={'shot_ranges':[[0,2],[2,4],[4,6]],'sample_times_sec':[1,3,5],'visual_description':'1.000s Lan mở cửa. 3.000s Minh đứng im. 5.000s Lan quay lại.'}
        self.proposal={'shot_anchors':[{'time':1,'quote':'Lan mở cửa'},{'time':5,'quote':'Lan quay lại'}]}
    def test_shot_detection_sampling_uses_real_boundaries(self):
        self.assertEqual(shot_ranges(0,6,[2,2.08,4]),[[0,2],[2,4],[4,6]])
        self.assertEqual(sample_times(0,6,[2,4]),[1,3,5])
        with patch('scene_extractor.get_video_duration',return_value=12.2):
            windows=story_windows(self.src,self.cfg.clips,'off','',reference_genre='anime_recap',shot_boundaries=[4,8,11])
        self.assertEqual(windows[0].end,4);self.assertEqual(windows[-1].end,12.2);self.assertTrue(all(a.end==b.start for a,b in zip(windows,windows[1:])))
    def test_plan_two_distinct_angles_one_clock(self):
        angles=plan_shots(self.proposal,self.item,3,30,0,6)
        self.assertEqual(len(angles),2);self.assertLess(angles[0][1],angles[1][0]);self.assertAlmostEqual(sum(b-a for a,b in angles),3,places=2)
        bad={'shot_anchors':[{'time':1,'quote':'Lan mở cửa'},{'time':5,'quote':'Vương Lâm phá trận'}]}
        self.assertEqual(plan_shots(bad,self.item,3,30,0,6),[])
        self.assertEqual(plan_shots(self.proposal,self.item,3,30,2,6),[])
        self.assertEqual(plan_shots(self.proposal,self.item,5,30,0,6),[])
    def test_live_layout_builds_one_wave_and_two_angles(self):
        script=ReviewScript('Test','vi',3,segments=[ScriptSegment(1,[1],'Lan mở cửa rồi quay lại.',3,editorial={'evidence':'Lan mở cửa'})],notes={'grounded':True})
        clips=[HighlightClip(1,0,6,1)]
        def synth(sc,cfg,folder,**kw):
            self.assertEqual(len(sc.segments),1)
            folder.mkdir(exist_ok=True);wav=folder/'one.wav';sf.write(wav,.1*np.sin(2*np.pi*220*np.arange(72000)/24000),24000)
            sc.segments[0].audio_path=str(wav);sc.segments[0].actual_audio_sec=3
        proposal={1:{**self.proposal,'clip_id':1,'start':1,'reason':'Lan mở cửa và quay lại','hook_anchor':{'time':1,'quote':'Lan mở cửa'}}}
        with patch('review_timeline.resolve_auto_crop'),patch('review_timeline.get_video_duration',return_value=6),patch('review_timeline.synthesize_script_audio',side_effect=synth),patch('review_timeline._match_sentences',return_value=proposal):
            tl=prepare_timeline(self.cfg,script,clips,{'1':self.item},self.p/'timeline.json')
        self.assertEqual(len(tl.script.segments),1);self.assertEqual(len(tl.cuts[0].shots),2);validate_reference_cuts(self.cfg,tl)
    def test_hook_uses_verified_opening_timestamp(self):
        from smart_review import anchor_for
        self.assertEqual(anchor_for('Lan mở cửa',1,self.item),1)
        self.assertIsNone(anchor_for('Lan mở cửa',5,self.item))
        self.assertIsNone(anchor_for('Lan mở cửa',1.3,self.item))
    def test_silent_wav_is_rejected_before_encoder(self):
        from video_assembler import assemble_final_video
        tl=self.timeline();sf.write(tl.script.segments[0].audio_path,np.zeros(72000),24000)
        with self.assertRaisesRegex(ValueError,'WAV câu 1'):
            assemble_final_video(self.cfg,[],tl.script,{},self.p/'work',self.p/'silent.mp4',prepared_parts=[])
    def test_source_detection_does_not_guess_from_filename(self):
        a=source_analysis([],{},'Whisper','review.mp4')
        self.assertEqual(a['kind'],'possibly_edited')
        a=source_analysis([{'text':x} for x in ['Bộ phim này rất hay','Video này bắt đầu','Đăng ký kênh nhé']],{1:'lời dẫn cũ',2:'phụ đề lời bình'},'Whisper','film.mp4')
        self.assertEqual(a['kind'],'probable_review');self.assertIn('Không coi',a['instruction'])
        self.assertEqual(source_analysis([],{1:'SUB Lan về'},'Phụ đề nhúng','film.mp4')['kind'],'hard_subtitles_detected')
    def timeline(self):
        folder=self.p/'timeline_audio';folder.mkdir(exist_ok=True);wav=folder/'one.wav';sf.write(wav,.08*np.sin(2*np.pi*220*np.arange(72000)/24000),24000)
        seg=ScriptSegment(1,[1],'Lan mở cửa rồi quay lại.',3,actual_audio_sec=3,audio_path=str(wav),sub_timings=[{'text':'Lan mở cửa rồi quay lại.','start_offset':0.,'end_offset':3.}])
        sc=ReviewScript('Test','vi',3,segments=[seg],notes={'edit_profile':'lucia_story_v1'})
        return Timeline('source','voice',6,sc,[TimelineCut(1,1,1,0,5.5,'AI · hai góc',shots=[[0,1.5],[4,5.5]])],[HighlightClip(1,0,6,1)],{'1':digest(wav)})
    def test_validate_and_roundtrip_multishot(self):
        tl=self.timeline();validate_reference_cuts(self.cfg,tl);p=self.p/'tl.json';tl.save(p);self.assertEqual(Timeline.load(p).cuts[0].shots,tl.cuts[0].shots)
        self.assertEqual(clip_for_cut(self.cfg,tl,0,0,5.5).shots,tl.cuts[0].shots)
        self.assertEqual(clip_for_cut(self.cfg,tl,0,0,3).shots,[])
        tl.cuts[0]=replace(tl.cuts[0],shots=[[0,1.5],[1,2.5]],source_out=2.5)
        with self.assertRaises(ValueError):validate_reference_cuts(self.cfg,tl)
    def test_skipped_zone_between_shots_not_borrowed(self):
        tl=self.timeline();(self.p/'skip.json').write_text('[[2,3]]');validate_reference_cuts(self.cfg,tl)
        (self.p/'skip.json').write_text('[[4,4.5]]')
        with self.assertRaises(ValueError):validate_reference_cuts(self.cfg,tl)
    def test_capcut_has_two_video_segments_one_audio(self):
        from capcut_export import export_capcut_draft
        tl=self.timeline();path=export_capcut_draft(self.cfg,tl,self.p/'capcut.zip',1)
        with zipfile.ZipFile(path) as z:data=json.loads(z.read('capcut_draft/draft_content.json'))
        v,a,t=data['tracks'];self.assertEqual(len(v['segments']),2);self.assertEqual(len(a['segments']),1);self.assertEqual(v['segments'][1]['source_timerange']['start'],4000000);self.assertEqual(v['segments'][1]['target_timerange']['start'],1500000)
    def test_asr_unavailable_never_blocks_or_changes_wave(self):
        tl=self.timeline();before=digest(tl.script.segments[0].audio_path)
        with patch.dict(sys.modules,{'faster_whisper':None}):r=auto_audit(self.cfg,tl,allow_retake=True)
        self.assertEqual(r['status'],'unavailable');self.assertEqual(before,digest(tl.script.segments[0].audio_path))
    def test_audit_retake_only_on_improvement_and_keep_original(self):
        tl=self.timeline();old=Path(tl.script.segments[0].audio_path);before=digest(old)
        def synth(script,*a,**kw):
            f=Path(a[1])/'new.wav';sf.write(f,.05*np.sin(2*np.pi*310*np.arange(72000)/24000),24000);script.segments[0].audio_path=str(f);script.segments[0].actual_audio_sec=3
        fake=SimpleNamespace(WhisperModel=lambda *a,**kw:object())
        with patch.dict(sys.modules,{'faster_whisper':fake}),patch('review_timeline.verify_narration',side_effect=[[[1,'Lan mở cửa rồi quay lại.','Lan đi xa.','diff']],[]]),patch('review_timeline.synthesize_script_audio',side_effect=synth):
            r=auto_audit(self.cfg,tl,allow_retake=True)
        self.assertEqual(len(r['retaken']),1);self.assertEqual(before,digest(old));self.assertNotEqual(tl.script.segments[0].audio_path,str(old));self.assertEqual(tl.script.segments[0].narration_text,'Lan mở cửa rồi quay lại.');self.assertEqual(tl.script.segments[0].actual_audio_sec,3)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_real_multishot_video_wav_and_srt(self):
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=6','-c:v','libx264','-preset','ultrafast',str(self.src)],check=True,capture_output=True)
        tl=self.timeline();validate_reference_cuts(self.cfg,tl);before=digest(tl.script.segments[0].audio_path)
        film,subs=export_timeline(self.cfg,tl,allow_draft=True)
        qa=json.loads((self.p/'video_qa724.json').read_text());self.assertEqual(qa['actual_frames'],90);self.assertEqual(qa['multi_shot_sentences'],1);self.assertFalse(qa['failures']);self.assertEqual(before,digest(tl.script.segments[0].audio_path));self.assertTrue(parse_srt_file(subs['vi']))
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_qa_detects_nested_black_borders(self):
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=3','-c:v','libx264','-preset','ultrafast',str(self.src)],check=True,capture_output=True)
        out=self.p/'bad.mp4';subprocess.run(['ffmpeg','-y','-v','error','-i',str(self.src),'-vf','scale=112:64,pad=320:180:104:58:black','-c:v','libx264','-preset','ultrafast',str(out)],check=True,capture_output=True)
        result=final_qa(self.cfg,self.timeline(),out,[])
        self.assertTrue(any('Vùng hình' in x for x in result['failures']),result)

if __name__=='__main__':unittest.main()
