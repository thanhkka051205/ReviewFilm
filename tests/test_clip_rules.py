import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from config import ClipRuleConfig
from scene_extractor import HighlightClip, select_compliant_highlights, validate_clip_rules
from script_generator import ReviewScript, ScriptSegment
from video_assembler import plan_segment_clip_slices


class TestClipRules(unittest.TestCase):
    def test_select_compliant_highlights_enforces_14s_and_8s_gap(self):
        rules = ClipRuleConfig(max_clip_sec=14.0, min_clip_sec=4.0, min_gap_sec=8.0)
        # Simulate a 90-minute movie (5400s) with target 360s review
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
        # Must pass strict validator
        validate_clip_rules(clips, max_clip_sec=14.0, min_gap_sec=8.0)

        ordered = sorted(clips, key=lambda c: c.start)
        for i, c in enumerate(ordered):
            self.assertLessEqual(c.duration, 14.0)
            if i > 0:
                gap = c.start - ordered[i - 1].end
                self.assertGreaterEqual(gap, 8.0)

    def test_long_narration_splits_across_multiple_compliant_clips(self):
        clips = [
            HighlightClip(index=1, start=10.0, end=24.0, score=0.9),   # 14s
            HighlightClip(index=2, start=34.0, end=48.0, score=0.85),  # gap=10s, 14s
            HighlightClip(index=3, start=60.0, end=72.0, score=0.8),   # gap=12s, 12s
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
        from subtitle_engine import build_cues_for_segments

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

if __name__ == "__main__":
    unittest.main()
