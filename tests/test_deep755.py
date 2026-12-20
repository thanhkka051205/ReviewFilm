"""Comprehensive v7.55 Deep Anime Quality Finalization tests."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import batch741
import deep_anime753 as da


class TestDeepAnime755(unittest.TestCase):
    def _full_clean(self):
        return {
            "hallucination_count": 0,
            "character_error_count": 0,
            "missing_s_events": 0,
            "missing_a_events": 0,
            "visual_mismatch_count": 0,
            "duplicate_count": 0,
            "cliche_count": 0,
            "garbage_count": 0,
            "sub_reading_count": 0,
            "quote_ratio": 0.0,
            "duration_ok": True,
            "av_desync": False,
            "video_corrupt": False,
        }

    def test_6_merged_cues_in_2_sentences_count_as_6(self):
        src = [
            "Đứng lại ngay cho ta",
            "Mau lên không kịp nữa",
            "Đi thôi đừng nhìn lại",
            "Cứu tôi với anh ơi",
            "Chạy mau qua bên kia",
            "Dừng lại trước cánh cửa",
        ]
        merged = [
            "Đứng lại ngay cho ta, mau lên không kịp nữa, đi thôi đừng nhìn lại.",
            "Cứu tôi với anh ơi, chạy mau qua bên kia, dừng lại trước cánh cửa.",
        ]
        res = da.detect_sub_reading(merged, src)
        self.assertFalse(res["ok"])
        self.assertEqual(res["sub_reading_count"], 6)
        self.assertEqual(res["flagged_segment_count"], 2)

    def test_short_imperatives_caught(self):
        src = ["Đứng lại", "Mau lên", "Đi thôi", "Cứu tôi"]
        res = da.detect_sub_reading(["Đứng lại!", "Mau lên!", "Đi thôi!", "Cứu tôi!"], src)
        self.assertEqual(res["sub_reading_count"], 4)

    def test_quality_score_missing_data_and_negative_int_blocked(self):
        # Missing character_error_count -> NOT_CHECKED & blocked
        q_miss_char = self._full_clean()
        del q_miss_char["character_error_count"]
        r1 = da.compute_quality_score(q_miss_char)
        self.assertEqual(r1["statuses"]["character_accuracy"], "NOT_CHECKED")
        self.assertFalse(r1["auto_export_allowed"])

        # Missing video_corrupt -> NOT_CHECKED & blocked
        q_miss_vid = self._full_clean()
        del q_miss_vid["video_corrupt"]
        r2 = da.compute_quality_score(q_miss_vid)
        self.assertEqual(r2["statuses"]["video_integrity"], "NOT_CHECKED")
        self.assertFalse(r2["auto_export_allowed"])

        # Negative int -> FAIL & blocked
        q_neg = {**self._full_clean(), "hallucination_count": -1}
        r3 = da.compute_quality_score(q_neg)
        self.assertEqual(r3["statuses"]["accuracy"], "FAIL")
        self.assertFalse(r3["auto_export_allowed"])

        # Character error, missing A event, visual mismatch -> ALL block export even if score >= 90!
        self.assertFalse(da.compute_quality_score({**self._full_clean(), "character_error_count": 1})["auto_export_allowed"])
        self.assertFalse(da.compute_quality_score({**self._full_clean(), "missing_a_events": 1})["auto_export_allowed"])
        self.assertFalse(da.compute_quality_score({**self._full_clean(), "visual_mismatch_count": 1})["auto_export_allowed"])

    def test_419_and_481_fail_420_to_480_pass(self):
        g_419 = da.evaluate_gate("TIMELINE_GATE", {"actual_seconds": 419.0, "min_seconds": 420.0, "max_seconds": 480.0, "av_desync": False, "visual_mismatch_count": 0})
        self.assertFalse(g_419["passed"])
        self.assertEqual(g_419["blockers"][0]["code"], da.ERR_DURATION_OUT_OF_RANGE)

        g_481 = da.evaluate_gate("TIMELINE_GATE", {"actual_seconds": 481.0, "min_seconds": 420.0, "max_seconds": 480.0, "av_desync": False, "visual_mismatch_count": 0})
        self.assertFalse(g_481["passed"])

        g_450 = da.evaluate_gate("TIMELINE_GATE", {"actual_seconds": 450.0, "min_seconds": 420.0, "max_seconds": 480.0, "av_desync": False, "visual_mismatch_count": 0})
        self.assertTrue(g_450["passed"])

    def test_reviewer_not_checked_blocks_script_gate(self):
        g = da.evaluate_gate(
            "SCRIPT_GATE",
            {
                "story_map_ok": True,
                "script_lines": ["Cậu bước vào lâu đài."],
                "sub_check": {"ok": True, "sub_reading_count": 0},
                "reviewer": {"status": "NOT_CHECKED"},
            },
        )
        self.assertFalse(g["passed"])
        self.assertEqual(g["blockers"][0]["code"], da.ERR_REVIEW_NOT_CHECKED)

    def test_bypass_forbidden_for_extract_and_classic(self):
        with self.assertRaises(ValueError):
            batch741.settings({"review_profile": "anime_youtube_full", "writer": "extract"})
        with self.assertRaises(ValueError):
            batch741.settings({"review_profile": "anime_youtube_full", "engine743": "classic"})

    def test_story_map_marks_unanalyzed_as_unknown(self):
        smap = da.build_story_map(
            [{"clip_index": 1, "source_in": 100, "source_out": 130, "visual_description": "Cảnh chiến đấu"}],
            source_seconds=1380.0,
        )
        self.assertEqual(smap["events"][0]["analysis_status"], "UNKNOWN")
        self.assertEqual(smap["events"][0]["cause"], "UNKNOWN")
        self.assertEqual(smap["unknown_count"], 1)

    def test_tts_rate_and_duration_adjustment(self):
        wpm = da.measure_tts_wpm(" ".join(["tiếng"] * 30), 10.0)
        self.assertEqual(wpm, 180.0)
        exp = da.plan_duration_adjustment(380.0, 420.0, 480.0, 450.0, [{"event_id": "E99", "importance": 80}])
        self.assertEqual(exp["action"], "expand")
        self.assertEqual(exp["restore_event_ids"], ["E99"])
        tr = da.plan_duration_adjustment(510.0, 420.0, 480.0, 450.0)
        self.assertEqual(tr["action"], "trim")

    def test_strict_14_field_segment_validation(self):
        ok_seg = [{
            "segment_id": "S1",
            "episode_id": "ep01",
            "narration": "Rein đối đầu kẻ địch.",
            "event_ids": ["ep01_E001"],
            "evidence_ids": ["V001"],
            "character_ids": ["C01"],
            "visual_clips": [{"start": 100, "end": 115}],
            "source_start": 100.0,
            "source_end": 115.0,
            "estimated_voice_seconds": 6.5,
            "factual_confidence": 0.92,
            "direct_quote": False,
            "quote_reason": "",
            "needs_review": False,
        }]
        errs = da.validate_review_segments(
            ok_seg, {"ep01_E001"}, 1380.0, strict=True, trimmed_zones=[{"start": 0, "end": 90}], valid_evidence_ids={"V001"}
        )
        self.assertEqual(errs, [])
        bad_seg = [{**ok_seg[0], "evidence_ids": []}]
        self.assertTrue(da.validate_review_segments(bad_seg, {"ep01_E001"}, 1380.0, strict=True))

    def test_cache_fingerprint_content_hash(self):
        base = {"review_profile": "anime_youtube_full", "video_content_hash": "h1", "scenes_hash": "sc1"}
        self.assertNotEqual(da.cache_fingerprint(base), da.cache_fingerprint({**base, "video_content_hash": "h2"}))
        self.assertNotEqual(da.cache_fingerprint(base), da.cache_fingerprint({**base, "scenes_hash": "sc2"}))


if __name__ == "__main__":
    unittest.main()
