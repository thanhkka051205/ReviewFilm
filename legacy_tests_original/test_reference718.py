"""Regression tests for the reference mode; no external APIs or paid TTS."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from dataclasses import replace
import numpy as np
import soundfile as sf
from pydantic import ValidationError
import studio_server as server
from config import ReviewConfig, ClipRuleConfig, OmniVoiceConfig, VideoOutputConfig
from reference_profile import PROFILE_ID, REFERENCE, writing_guidance
from review_prompt import LABELS, writer_prompt
from scene_extractor import HighlightClip, story_windows
from script_generator import ReviewScript, ScriptSegment
from review_timeline import Timeline, TimelineCut, output_spans, validate_reference_cuts, prepare_timeline, _narration_signature

class ReferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        self.source = self.p/'source.mp4'; self.source.write_bytes(b'fixture')
        self.cfg = ReviewConfig(input_video=self.source, output_dir=self.p, edit_profile=PROFILE_ID,
                                grounded=True, omnivoice=OmniVoiceConfig(mode='edge_tts', sentence_pause_ms=120))
        self.clips = [HighlightClip(1,0,3,1), HighlightClip(2,3,6,1)]
        self.sc = ReviewScript('Test','vi',4,segments=[ScriptSegment(1,[1],'Lan quay lại.',2,pause_ms=120),
                                  ScriptSegment(2,[2],'An mở cửa.',2,pause_ms=120)],notes={'grounded':True})
    def test_reference_profile_preserves_choice(self):
        c=ReviewConfig(input_video=self.source, edit_profile=PROFILE_ID, video=VideoOutputConfig(width=1080,height=1920,fps=25,ken_burns=True,intro_title_card=True), omnivoice=OmniVoiceConfig(speed=1.15,sentence_pause_ms=120))
        self.assertEqual((c.video.width,c.video.height,c.video.fps,c.omnivoice.speed),(1080,1920,25,1.15))
        self.assertEqual(c.clips.min_gap_sec,0)
        self.assertFalse(c.video.ken_burns or c.video.intro_title_card or c.video.crop_remove_hardsub or c.video.color_grade_anti_cid)
        self.assertEqual(c.video.xfade_sec,0)
        with self.assertRaises(ValidationError): ReviewConfig(input_video=self.source, clips=ClipRuleConfig(min_gap_sec=0))
    def test_all_genres(self):
        self.assertEqual(set(LABELS),set(REFERENCE['genre_profiles']))
        for genre in LABELS:
            self.assertIn(REFERENCE['genre_profiles'][genre]['editorial_rule_vi'],writing_guidance(genre))
        self.assertIn('CHẾ ĐỘ KỂ NỐI CẢNH', writer_prompt(self.cfg))
    def test_source_windows_contiguous_long_movie(self):
        with patch('scene_extractor.get_video_duration',return_value=305), patch('scene_extractor.detect_scene_changes',return_value=[5,11,19]) as detect:
            windows=story_windows(self.source,self.cfg.clips,'off','',reference_genre='anime_recap')
        self.assertTrue(detect.call_args.kwargs['force_ffmpeg'])
        self.assertEqual(windows[0].start,0)
        self.assertAlmostEqual(windows[-1].end,305,places=3)
        self.assertTrue(all(a.end==b.start for a,b in zip(windows,windows[1:])))
    def test_timeline_refuses_short_and_overlap(self):
        sc=replace(self.sc,segments=[replace(s,actual_audio_sec=2.0) for s in self.sc.segments])
        tl=Timeline('s','n',6,sc,[TimelineCut(1,1,1,0,2,'AI · yes'),TimelineCut(2,2,2,3,5,'AI · yes')],self.clips)
        validate_reference_cuts(self.cfg,tl)
        tl.cuts[1]=replace(tl.cuts[1],source_in=1,source_out=3)
        with self.assertRaises(ValueError): validate_reference_cuts(self.cfg,tl)
        tl.cuts[1]=replace(tl.cuts[1],source_in=3,source_out=4.5)
        with self.assertRaises(ValueError): validate_reference_cuts(self.cfg,tl)
        tl.cuts[1]=replace(tl.cuts[1],source_in=3,source_out=5)
        (self.p/'skip.json').write_text('[[3.5,4]]')
        with self.assertRaises(ValueError): validate_reference_cuts(self.cfg,tl)
    def test_frame_rounding(self):
        sc=replace(self.sc,segments=[replace(s,actual_audio_sec=1.017) for s in self.sc.segments])
        tl=Timeline('s','n',6,sc,[],self.clips)
        spans=output_spans(self.cfg,tl)
        self.assertEqual(spans[-1][1],round(2.034*30)/30)
        self.assertEqual(spans[0][1],spans[1][0])
    def test_reference_cache_different(self):
        legacy=ReviewConfig(input_video=self.source,output_dir=self.p)
        self.assertNotEqual(_narration_signature(legacy,self.sc),_narration_signature(self.cfg,self.sc))
    def test_server_settings(self):
        server.write_json(self.p/'state.json',dict(original='source.mp4',name='Test',target=6,subs='',seconds=6))
        cfg=server.config(self.p,dict(edit_profile=PROFILE_ID,writer='gemini',vision=True,pause=120,resize=720,ratio='16:9'),False)
        self.assertTrue(cfg.grounded)
        self.assertEqual(cfg.omnivoice.sentence_pause_ms,120)
        self.assertEqual(cfg.video.width,1280)
        self.assertIn('edit_profile',server.PUBLIC_SETTINGS)
        self.assertIn('burn',server.PUBLIC_SETTINGS)
    def test_layout_no_unassigned_fill(self):
        def speech(sc,cfg,folder,**kw):
            folder.mkdir(exist_ok=True)
            for s in sc.segments:
                dest=folder/f'{s.segment_id}.wav'; sf.write(dest,np.zeros(24000*4,dtype=np.float32),24000)
                s.audio_path=str(dest); s.actual_audio_sec=4
        with patch('review_timeline.get_video_duration',return_value=6),patch('review_timeline.synthesize_script_audio',side_effect=speech),patch('review_timeline._match_sentences',return_value={}):
            tl=prepare_timeline(self.cfg,self.sc,self.clips,{},self.p/'timeline.json')
        self.assertEqual([s.pause_ms for s in tl.script.segments],[120,0])
        self.assertEqual([(c.source_in,c.source_out) for c in tl.cuts],[(0,3),(3,6)])
        self.assertTrue(all('thiếu hình' in c.match for c in tl.cuts))
        with self.assertRaises(ValueError): validate_reference_cuts(self.cfg,tl)

if __name__=='__main__': unittest.main()
