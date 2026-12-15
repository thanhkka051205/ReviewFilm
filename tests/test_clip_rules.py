import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from config import ClipRuleConfig, SubtitleConfig
from scene_extractor import HighlightClip, select_compliant_highlights, validate_clip_rules
from script_generator import ReviewScript, SLOW_OPENING_FILLER_RE, ScriptSegment
from subtitle_engine import (
    _clamp_cue_end,
    _normalize_ass_color,
    build_cues_for_segments,
    get_aspect_subtitle_profile,
    write_ass,
)
from video_assembler import (
    AUDIO_ENHANCE_PRESETS,
    COLOR_GRADING_PRESETS,
    build_color_filter_chain,
    plan_segment_clip_slices,
    run_visual_qa,
)


class TestClipRules(unittest.TestCase):
    def test_select_compliant_highlights_enforces_14s_and_8s_gap(self):
        rules = ClipRuleConfig(max_clip_sec=14.0, min_clip_sec=4.0, min_gap_sec=8.0)
        cuts = [float(t) for t in range(10, 5390, 12)]
        audio_rms = np.random.uniform(0.1, 1.0, size=2700).astype(np.float32)

        clips = select_compliant_highlights(
            video_duration=5400.0,
            target_total_sec=400.0,
            scene_cuts=cuts,
            audio_rms=audio_rms,
            rules=rules,
        )

        self.assertGreater(len(clips), 20)
        validate_clip_rules(clips, max_clip_sec=14.0, min_gap_sec=8.0)

        ordered = sorted(clips, key=lambda c: c.start)
        for i, c in enumerate(ordered):
            self.assertLessEqual(c.duration, 14.0)
            if i > 0:
                gap = c.start - ordered[i - 1].end
                self.assertGreaterEqual(gap, 8.0)

    def test_long_narration_splits_across_multiple_compliant_clips(self):
        clips = [
            HighlightClip(index=1, start=10.0, end=24.0, score=0.9),
            HighlightClip(index=2, start=34.0, end=48.0, score=0.85),
            HighlightClip(index=3, start=60.0, end=72.0, score=0.8),
        ]
        script = ReviewScript(
            movie_title="Test",
            language="vi",
            target_duration_sec=180,
            segments=[
                ScriptSegment(
                    segment_id=1,
                    clip_indices=[1],
                    narration_text="Long narration paragraph",
                    estimated_duration_sec=24.0,
                    actual_audio_sec=24.0,
                )
            ],
        )
        slices = plan_segment_clip_slices(script, clips, max_clip_sec=14.0, min_gap_sec=8.0)
        self.assertEqual(len(slices), 2)
        for _, dur in slices:
            self.assertLessEqual(dur, 14.0)
        self.assertAlmostEqual(sum(d for _, d in slices), 24.0, places=2)

    def test_subtitle_sync_uses_exact_tts_sub_timings(self):
        seg = ScriptSegment(
            segment_id=1,
            clip_indices=[1],
            narration_text="Câu một ngắn. Câu hai dài hơn nhiều.",
            estimated_duration_sec=5.0,
            actual_audio_sec=5.22,
            sub_timings=[
                {"text": "Câu một ngắn.", "start_offset": 0.0, "end_offset": 1.5},
                {"text": "Câu hai dài hơn nhiều.", "start_offset": 1.72, "end_offset": 5.22},
            ],
        )
        cues = build_cues_for_segments([seg], time_offset_sec=3.0)
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[0].start, 3.0, places=2)
        self.assertAlmostEqual(cues[0].end, 4.5, places=2)
        self.assertAlmostEqual(cues[1].start, 4.72, places=2)
        self.assertAlmostEqual(cues[1].end, 8.22, places=2)

    def test_openmontage_subtitle_sync_and_title_badge(self):
        cfg = SubtitleConfig(title_badge_overlay=True)
        v_prof = get_aspect_subtitle_profile(1080, 1920, cfg)
        self.assertTrue(v_prof["is_vertical"])
        self.assertEqual(v_prof["max_words_per_cue"], 4)
        self.assertLessEqual(v_prof["max_chars_per_line"], 20)
        self.assertEqual(v_prof["outline_width"], 3)
        self.assertEqual(v_prof["margin_v"], 50)

        h_prof = get_aspect_subtitle_profile(1920, 1080, cfg)
        self.assertFalse(h_prof["is_vertical"])
        self.assertEqual(h_prof["max_words_per_cue"], 8)
        self.assertEqual(h_prof["max_chars_per_line"], 42)

        self.assertEqual(_normalize_ass_color("&HFFFFFF"), "&H00FFFFFF")
        self.assertAlmostEqual(_clamp_cue_end(0.0, 0.2, 10.0), 0.5, places=2)
        self.assertAlmostEqual(_clamp_cue_end(0.0, 8.5, 10.0), 5.0, places=2)

        seg = ScriptSegment(
            segment_id=1,
            clip_indices=[1],
            narration_text="Vương Lâm tung kiếm phá trận trong chớp mắt.",
            estimated_duration_sec=4.0,
            actual_audio_sec=4.0,
        )
        v_cues = build_cues_for_segments(
            [seg],
            max_chars_per_line=v_prof["max_chars_per_line"],
            max_words_per_cue=v_prof["max_words_per_cue"],
            max_lines=v_prof["max_lines"],
        )
        ass_out = Path(__file__).resolve().parent / "_tmp_test.ass"
        try:
            write_ass(v_cues, ass_out, cfg, width=1080, height=1920, title_badge="Tiên Nghịch")
            content = ass_out.read_text(encoding="utf-8")
            self.assertIn("&H00FFFFFF", content)
            primary = next(line for line in content.splitlines() if line.startswith("Style: Primary,"))
            self.assertEqual(primary.split(",")[-7:], [str(max(4, v_prof["outline_width"] + 2)), "0", "2", "40", "40", "50", "1"])
            self.assertEqual(primary.split(",")[-8], "3")
            self.assertIn("Style: TitleBadge", content)
            self.assertIn("Tiên Nghịch", content)
        finally:
            if ass_out.exists():
                ass_out.unlink()

    def test_openmontage_script_director_catches_slow_opening(self):
        self.assertIsNotNone(SLOW_OPENING_FILLER_RE.search("Hôm nay chúng ta sẽ cùng xem bộ phim Tiên Nghịch."))
        self.assertIsNone(
            SLOW_OPENING_FILLER_RE.search("Vừa bước vào cổ mộ, Vương Lâm đã bị ba tên tu sĩ chặn đường.")
        )

    def test_openmontage_group_a_presets_and_visual_qa_missing_file(self):
        self.assertIn("clean_speech", AUDIO_ENHANCE_PRESETS)
        self.assertIn("voice_clarity", AUDIO_ENHANCE_PRESETS)
        for preset_name in COLOR_GRADING_PRESETS:
            chain = build_color_filter_chain(color_preset=preset_name, sharpness=0.4, vignette=True)
            self.assertGreaterEqual(len(chain), 2)
            self.assertTrue(any("vignette" in f for f in chain))
        custom_chain = build_color_filter_chain(color_preset="custom", brightness=0.05, contrast=1.1, saturation=1.15)
        self.assertTrue(any("eq=brightness=0.050" in f for f in custom_chain))

        qa = run_visual_qa(Path("/tmp/non_existent_video_xyz.mp4"), 1920, 1080)
        self.assertFalse(qa["passed"])
        self.assertTrue(len(qa["warnings"]) >= 1)


if __name__ == "__main__":
    unittest.main()
