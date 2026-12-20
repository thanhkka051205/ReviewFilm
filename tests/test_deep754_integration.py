"""Comprehensive integration & regression tests for Auto Review Studio v7.54."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import batch741
import deep_anime753 as da
import writers743


class TestDeepAnime754Integration(unittest.TestCase):
    def test_duration_unit_450s_not_450_minutes(self):
        opts = batch741.settings(dict(da.YOUTUBE_FULL_STORY_OPTS, duration=7.5, target_seconds=450.0, duration_mode="manual"))
        self.assertEqual(opts["review_profile"], "anime_youtube_full")
        self.assertEqual(opts["duration"], 7.5)
        self.assertEqual(opts["target_seconds"], 450.0)
        self.assertFalse(opts["draft743"])
        resolved = da.resolve_target_seconds(opts, episode_durations=[1380.0], combined=False)
        self.assertEqual(resolved, 450.0)  # MUST be 450s, NEVER 27000s!
        resolved_2ep = da.resolve_target_seconds(opts, episode_durations=[1380.0, 1380.0], combined=True)
        self.assertEqual(resolved_2ep, 900.0)

    def test_duration_float_7_5_not_rounded_to_8(self):
        opts = batch741.settings({"duration": 7.5, "review_profile": "anime_youtube_full"})
        self.assertEqual(opts["duration"], 7.5)
        self.assertEqual(opts["target_seconds"], 450.0)

    def test_23m_strict_420_to_480_bounds(self):
        b = da.compute_duration_budget(
            source_seconds=1380.0,
            trim_seconds=180.0,
            user_target_seconds=450.0,
            review_profile="anime_youtube_full",
        )
        self.assertEqual(b["min_seconds"], 420.0)
        self.assertEqual(b["max_seconds"], 480.0)
        self.assertEqual(b["target_seconds"], 450.0)

    def test_12_short_copied_subs_caught(self):
        short_cues = [
            "Anh đi đâu thế?",
            "Tôi không biết đâu.",
            "Hãy dừng lại ngay!",
            "Cẩn thận phía sau!",
            "Đừng có chạy nữa!",
            "Mau cứu cậu ấy!",
            "Em sợ lắm anh.",
            "Chuyện gì xảy ra?",
            "Tôi sẽ bảo vệ!",
            "Ngươi định làm gì?",
            "Chạy mau đi thôi!",
            "Không thể nào đâu!",
        ]
        res = da.detect_sub_reading(short_cues, short_cues, character_names=["Rein", "Kirito"])
        self.assertFalse(res["ok"])
        self.assertEqual(res["sub_reading_count"], 12)

    def test_bare_character_names_exempted(self):
        res = da.detect_sub_reading(["Rein", "Shizu", "Eugeo"], ["Rein", "Shizu", "Eugeo"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["sub_reading_count"], 0)

    def test_consecutive_cue_copy_caught(self):
        src = ["Anh đang tìm hội à?", "Tôi làm tiếp tân ở đây!"]
        merged = ["Anh đang tìm hội à? Tôi làm tiếp tân ở đây!"]
        res = da.detect_sub_reading(merged, src)
        self.assertEqual(res["sub_reading_count"], 2)  # v7.55 counts 2 merged source cues!
        self.assertEqual(res["flagged"][0]["reason"], "merged_cue_copy")

    def test_strict_segment_validation(self):
        errs_empty_ev = da.validate_review_segments(
            [{"segment_id": "S1", "narration": "Test", "source_start": 10, "source_end": 20, "event_ids": []}],
            {"E1"},
            1380.0,
        )
        self.assertTrue(any("event_ids" in e for e in errs_empty_ev))

        errs_nan = da.validate_review_segments(
            [{"segment_id": "S1", "narration": "Test", "source_start": float("nan"), "source_end": 20, "event_ids": ["E1"]}],
            {"E1"},
            1380.0,
        )
        self.assertTrue(errs_nan)

        errs_trim = da.validate_review_segments(
            [{"segment_id": "S1", "narration": "Test", "source_start": 5, "source_end": 15, "event_ids": ["E1"]}],
            {"E1"},
            1380.0,
            trimmed_zones=[{"start": 0, "end": 90}],
        )
        self.assertTrue(any("OP/ED" in e for e in errs_trim))

    def test_empty_script_and_audit_blocked(self):
        gate = da.audit_pipeline_gate([], ["Source cue"], review_profile="anime_youtube_full")
        self.assertFalse(gate["auto_export_allowed"])
        self.assertEqual(gate["quality_score"]["total"], 0)

    def test_out_of_range_duration_blocked(self):
        gate_short = da.audit_pipeline_gate(
            ["Cậu bước vào thành phố và phát hiện manh mối quan trọng."],
            ["Khác biệt hoàn toàn."],
            review_profile="anime_youtube_full",
            duration_seconds=240.0,
            min_seconds=420.0,
            max_seconds=480.0,
        )
        self.assertFalse(gate_short["auto_export_allowed"])
        self.assertEqual(gate_short["quality_score"]["statuses"]["duration_pacing"], "FAIL")

    def test_cache_fingerprint_includes_profile_and_story_map(self):
        base = dict(
            review_profile="anime_youtube_full",
            source_hash="a",
            subtitle_hash="b",
            story_map_hash="sm1",
            mode="review",
            target_seconds=450.0,
            model="auto",
        )
        self.assertNotEqual(
            da.cache_fingerprint(base),
            da.cache_fingerprint({**base, "story_map_hash": "sm2"}),
        )
        self.assertNotEqual(
            da.cache_fingerprint(base),
            da.cache_fingerprint({**base, "review_profile": "anime_tiktok"}),
        )

    def test_story_map_builder_assigns_tiers_and_links(self):
        scenes = [
            {"clip_index": 1, "source_in": 95, "source_out": 150, "visual_description": "Rein bước vào hội", "dialogue": "Tôi muốn đăng ký!"},
            {"clip_index": 2, "source_in": 155, "source_out": 240, "visual_description": "Hóa ra kẻ địch đang phục kích", "dialogue": "Chạy mau!"},
            {"clip_index": 3, "source_in": 0, "source_out": 90, "visual_description": "Opening theme"},
        ]
        smap = da.build_story_map(scenes, source_seconds=1380.0, trim_zones=[{"start": 0, "end": 90}])
        self.assertEqual(smap["count"], 2)  # OP scene filtered out!
        self.assertEqual(smap["events"][0]["next_event_id"], smap["events"][1]["event_id"])
        self.assertEqual(smap["events"][1]["prev_event_id"], smap["events"][0]["event_id"])


if __name__ == "__main__":
    unittest.main()
