"""Regression: 54 pending cuts must not require 54 human confirmations in Auto."""
from dataclasses import replace, asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import json, threading, unittest, subprocess, shutil
from unittest.mock import patch
import numpy as np
import soundfile as sf
import studio_server as server
from config import ReviewConfig, OmniVoiceConfig
from script_generator import ReviewScript, ScriptSegment, parse_srt_file
from review_timeline import (Timeline, TimelineCut, output_spans, _narration_signature,
    _source_signature, fit_reference_cuts, reference_pending, validate_reference_cuts)
from scene_extractor import HighlightClip
from studio_recording import digest
from story_outputs import units

class AutoReview722(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name); self.source=self.p/'source.mp4';self.source.write_bytes(b'source')
        self.opts=dict(edit_profile='lucia_story_v1',writer='gemini',vision=True,voice_provider='edge_tts',voice='vi-VN-NamMinhNeural',pause=120,resize=360,ratio='16:9',fps=30,strict=True,review_policy='manual',resume=True,_group='g')
        self.p.joinpath('timeline_audio').mkdir()
    def make(self,n=54,seconds=1.0,window=2.0):
        self.sc=ReviewScript('Test','vi',int(n*seconds),segments=[ScriptSegment(i,[i],'Lan bước đi.',seconds,pause_ms=0,editorial={'evidence':'bước đi'}) for i in range(1,n+1)],notes={'grounded':True,'edit_profile':'lucia_story_v1','audit':[{'id':1,'status':'Chờ duyệt','reason':'Chưa xác minh độc lập'}]})
        self.clips=[HighlightClip(i,(i-1)*window,i*window,1.0) for i in range(1,n+1)]
        server.write_json(self.p/'state.json',dict(original=self.source.name,name='Test',target=max(1,round(n*seconds)),subs='',seconds=n*window,settings=self.opts,draft=[],files=[],combined=[],spans=[[i*seconds,(i+1)*seconds] for i in range(n)],review_pending=True,recovery={'action':'auto','audio':True,'stage':'Duyệt hình','group':'g'}))
        server.write_json(self.p/'script.json',self.sc.to_dict());server.write_json(self.p/'clips.json',[asdict(c) for c in self.clips]);server.write_json(self.p/'scene_evidence.json',{str(i):{'visual_description':'Lan bước đi'} for i in range(1,n+1)})
        cfg=server.config(self.p,self.opts,True)
        segments=[];cuts=[];recording={}
        for i,(s,c) in enumerate(zip(self.sc.segments,self.clips),1):
            f=self.p/'timeline_audio'/f'{i}.wav';sf.write(f,.12*np.sin(2*np.pi*220*np.arange(round(seconds*24000))/24000),24000)
            text,ids,info,pause=next(units(s,'vi'))
            segments.append(replace(s,narration_text=text,clip_indices=ids,editorial=info,actual_audio_sec=seconds,audio_path=str(f),sub_timings=[{'text':text,'start_offset':0.0,'end_offset':seconds}]))
            cuts.append(TimelineCut(i,i,i,c.start,min(c.start+seconds,c.end),'Cần duyệt cảnh'))
            recording[str(i)]=digest(f)
        self.tl=Timeline(_source_signature(self.source),_narration_signature(cfg,self.sc),n*window,replace(self.sc,segments=segments),cuts,self.clips,recording); self.tl.save(self.p/'timeline.json')
        return cfg
    def test_resume_54_without_new_ai_or_tts(self):
        cfg=self.make(); before=(self.p/'script.json').read_bytes(); timeline=(self.p/'timeline.json').read_bytes();film=self.p/'Test_nhap.mp4';film.write_bytes(b'mock');srt=self.p/'Test_nhap.srt';srt.write_text('mock')
        with patch.object(server,'require_voice',side_effect=AssertionError('must not load voice engine for verified WAVs')),patch.object(server,'new_script',side_effect=AssertionError('must reuse')) as writer,patch('review_timeline.synthesize_script_audio',side_effect=AssertionError('must reuse WAV')) as speech,patch.object(server,'export_timeline',return_value=(film,{'vi':srt})) as render,patch.object(server,'get_video_duration',return_value=54):
            ans=server.single(self.p,dict(self.opts),'auto',lambda *a:None,threading.Event())
        writer.assert_not_called();speech.assert_not_called();render.assert_called_once();self.assertTrue(render.call_args.kwargs['allow_draft']);self.assertEqual(ans['pending_count'],54);self.assertTrue(ans['draft']);self.assertTrue(ans['automatic_review']);self.assertFalse(server.state(self.p)['review_pending']);self.assertEqual(before,(self.p/'script.json').read_bytes());self.assertEqual(timeline,(self.p/'timeline.json').read_bytes());self.assertFalse(any(c.approved for c in Timeline.load(self.p/'timeline.json').cuts))
    def test_manual_mode_still_blocks(self):
        self.make(2);opts={**self.opts,'review_policy':'manual','review_policy_version':23}
        with patch.object(server,'export_timeline') as render:
            with self.assertRaises(server.quota.ScriptPause) as exc:server.single(self.p,opts,'auto',lambda *a:None,threading.Event())
        self.assertEqual(exc.exception.stage,'Duyệt lời');render.assert_not_called()
    def test_repair_misplaced_cut_preserves_scene_and_words(self):
        cfg=self.make(2);self.tl.cuts[0]=replace(self.tl.cuts[0],source_in=0.9,source_out=1.4);self.tl.cuts[1]=replace(self.tl.cuts[1],source_in=1.5,source_out=2.5)
        self.assertEqual(fit_reference_cuts(cfg,self.tl),2);validate_reference_cuts(cfg,self.tl);self.assertTrue(all(c.clip_id==c.sentence_id and not c.approved for c in self.tl.cuts));self.assertEqual(reference_pending(self.tl),[1,2]);self.assertEqual([s.narration_text for s in self.tl.script.segments],[s.narration_text for s in self.sc.segments])
    def test_too_short_does_not_fill_other_scene_or_change_timeline(self):
        cfg=self.make(2,seconds=2.0,window=1.0);before=[asdict(c) for c in self.tl.cuts]
        with self.assertRaisesRegex(ValueError,'câu 1.*WAV 2.00s.*hình hợp lệ 1.00s'):
            fit_reference_cuts(cfg,self.tl,allow_audio_fit=True)
        self.assertEqual(before,[asdict(c) for c in self.tl.cuts]);self.assertFalse(list((self.p/'timeline_audio').glob('auto_fit_*.wav')))
    def test_uploaded_audio_is_never_retimed(self):
        cfg=self.make(2,seconds=1.12,window=1.0);self.tl.script.segments[0].editorial['uploaded']=True
        with patch('review_timeline.retime_segment_audio') as retime:
            with self.assertRaises(ValueError):fit_reference_cuts(cfg,self.tl,allow_audio_fit=True)
        retime.assert_not_called()
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_small_audio_fit_keeps_original_wav_and_duration(self):
        cfg=self.make(1,seconds=1.11,window=1.0);original=Path(self.tl.script.segments[0].audio_path);checksum=digest(original)
        fixed=fit_reference_cuts(cfg,self.tl,allow_audio_fit=True);self.assertEqual(fixed,1);validate_reference_cuts(cfg,self.tl);seg=self.tl.script.segments[0];self.assertEqual(digest(original),checksum);self.assertNotEqual(seg.audio_path,str(original));self.assertLessEqual(1.11/seg.actual_audio_sec,1.20);self.assertEqual(self.tl.recording['1'],digest(seg.audio_path));self.assertEqual(seg.narration_text,self.sc.segments[0].narration_text)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_real_draft_render_with_all_flags_pending(self):
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=6','-c:v','libx264','-preset','ultrafast',str(self.source)],check=True,capture_output=True)
        cfg=self.make(3);opts={**self.opts,'review_policy':'automatic'}
        with patch.object(server,'new_script',side_effect=AssertionError('must not rewrite')),patch('review_timeline.synthesize_script_audio',side_effect=AssertionError('must reuse WAV')):
            ans=server.single(self.p,opts,'auto',lambda *a:None,threading.Event())
        self.assertTrue(ans['draft']);self.assertIn('_nhap',ans['film']);self.assertEqual(ans['pending_count'],3);self.assertTrue((self.p/ans['film']).is_file());self.assertEqual(len(parse_srt_file(self.p/ans['srt'])),3);self.assertAlmostEqual(server.get_video_duration(self.p/ans['film']),3,delta=.05)

if __name__=='__main__':unittest.main()
