"""Unit & API regression tests for Auto Review Studio v7.53 Deep Anime Review Engine."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import deep_anime753 as da


class TestDeepAnime753(unittest.TestCase):
    def test_budget_23min_reference_spec(self):
        b = da.compute_duration_budget(source_seconds=23 * 60, trim_seconds=3 * 60, wpm=190)
        self.assertEqual(b["target_seconds"], 450.0)
        self.assertEqual(b["min_seconds"], 420.0)
        self.assertEqual(b["max_seconds"], 480.0)
        self.assertEqual(b["target_syllables"], 1311)
        self.assertEqual(b["rule"], "20-25m (7-8m target)")

    def test_budget_other_tiers(self):
        b_short = da.compute_duration_budget(source_seconds=8 * 60)
        self.assertIn("5-10m", b_short["rule"])
        b_mid = da.compute_duration_budget(source_seconds=12 * 60)
        self.assertIn("10-15m", b_mid["rule"])
        b_28 = da.compute_duration_budget(source_seconds=28 * 60)
        self.assertIn("25-30m", b_28["rule"])
        b_45 = da.compute_duration_budget(source_seconds=45 * 60)
        self.assertIn("40-50m", b_45["rule"])
        b_custom = da.compute_duration_budget(source_seconds=23 * 60, user_target_seconds=600)
        self.assertEqual(b_custom["target_seconds"], 600.0)
        self.assertEqual(b_custom["rule"], "user_custom")

    def test_event_scoring_and_tiers(self):
        s_score, s_tier = da.score_event(
            dict(plot_impact=1.0, mc_relevance=1.0, causality=1.0, drama=0.9, twist=0.8, setup_value=0.8, visual_quality=0.9, retention=0.9)
        )
        self.assertEqual(s_tier, "S")
        self.assertGreaterEqual(s_score, 85)
        d_score, d_tier = da.score_event(
            dict(plot_impact=0.1, mc_relevance=0.1, causality=0.1, drama=0.1, twist=0.0, setup_value=0.0, visual_quality=0.2, retention=0.1, redundancy=0.8)
        )
        self.assertEqual(d_tier, "D")
        self.assertLess(d_score, 30)

    def test_anti_sub_reading_and_duplicates(self):
        src = [
            "Anh đang tìm hội à? Vậy có muốn ghé qua Pha Lê Xanh không? Là hội mà tôi đang làm tiếp tân đây!",
            "Anh có giấu sắt trong người không? Tôi vừa cường hóa bộ đồ thêm ba ngàn điểm.",
        ]
        bad_script = [
            "Anh đang tìm hội à? Vậy có muốn ghé qua Pha Lê Xanh không? Là hội mà tôi đang làm tiếp tân đây!",
            "Anh đang tìm hội à? Vậy có muốn ghé qua Pha Lê Xanh không? Là hội mà tôi đang làm tiếp tân đây!",
            "Đúng lúc này, cậu bước tới đối diện kẻ địch.",
        ]
        res = da.detect_sub_reading(bad_script, src)
        self.assertFalse(res["ok"])
        self.assertEqual(res["sub_reading_count"], 2)
        self.assertEqual(len(res["duplicates"]), 1)
        self.assertEqual(len(res["cliches"]), 1)

        good_script = [
            "Biết Rein đang tìm một hội mạo hiểm giả, cô gái liền giới thiệu Pha Lê Xanh nơi mình làm tiếp tân.",
            "Trước sự kinh ngạc của đối phương, Rein tiết lộ bộ đồ của cậu đã được cường hóa thêm ba ngàn điểm.",
        ]
        res_good = da.detect_sub_reading(good_script, src)
        self.assertTrue(res_good["ok"])
        self.assertEqual(res_good["sub_reading_count"], 0)
        self.assertEqual(len(res_good["duplicates"]), 0)

    def test_quality_score_and_hard_gates(self):
        # v7.54: Empty report MUST score 0 and block auto-export (no fake 100!)
        empty_q = da.compute_quality_score({})
        self.assertEqual(empty_q["total"], 0)
        self.assertFalse(empty_q["auto_export_allowed"])
        self.assertTrue(empty_q["blockers"])
        self.assertEqual(empty_q["statuses"]["accuracy"], "NOT_CHECKED")

        # Full verified clean report passes at 100
        full_clean = {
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
        ok_q = da.compute_quality_score(full_clean)
        self.assertEqual(ok_q["total"], 100)
        self.assertTrue(ok_q["auto_export_allowed"])

        blocked_q = da.compute_quality_score({**full_clean, "hallucination_count": 1})
        self.assertEqual(blocked_q["total"], 90)  # Even at 90, hallucination blocks auto-export!
        self.assertFalse(blocked_q["auto_export_allowed"])
        self.assertTrue(blocked_q["blockers"])

        blocked_sub = da.compute_quality_score({**full_clean, "sub_reading_count": 6, "quote_ratio": 0.12})
        self.assertFalse(blocked_sub["auto_export_allowed"])

    def test_story_map_and_segment_validation(self):
        smap = {
            "events": [
                {"event_id": "E1", "start": 10.0, "end": 45.0},
                {"event_id": "E2", "start": 50.0, "end": 120.0},
            ]
        }
        self.assertEqual(da.validate_story_map(smap, source_seconds=1380.0), [])
        self.assertTrue(da.validate_story_map({"events": [{"event_id": "E1", "start": 0, "end": 9999}]}, source_seconds=100.0))

        segs_ok = [
            {"segment_id": "S1", "narration": "Rein chặn đòn tấn công.", "source_start": 10, "source_end": 30, "event_ids": ["E1"]}
        ]
        self.assertEqual(da.validate_review_segments(segs_ok, {"E1", "E2"}, 1380.0), [])
        segs_bad = [
            {"segment_id": "S1", "narration": "", "source_start": 10, "source_end": 2000, "event_ids": ["E99"]}
        ]
        errs = da.validate_review_segments(segs_bad, {"E1"}, 1380.0)
        self.assertGreaterEqual(len(errs), 3)

    def test_cache_fingerprint_invalidates_on_change(self):
        base = dict(source_hash="a", subtitle_hash="b", mode="review", target_seconds=450, model="auto", voice_provider="vieneu_clone", voice_model="v3", ref_hash="r", speed=1.0)
        h1 = da.cache_fingerprint(base)
        h2 = da.cache_fingerprint({**base, "target_seconds": 600})
        self.assertNotEqual(h1, h2)
        self.assertEqual(h1, da.cache_fingerprint(base))

    def test_api_endpoints(self):
        from fastapi.testclient import TestClient
        import studio_server

        client = TestClient(studio_server.app, base_url="http://127.0.0.1:8000")
        hdr = {"X-Studio": "4"}
        r_pre = client.post("/api/deep753/preset", json={}, headers=hdr)
        self.assertEqual(r_pre.status_code, 200)
        self.assertEqual(r_pre.json()["opts"]["ratio"], "16:9")
        self.assertEqual(r_pre.json()["opts"]["duration_mode"], "auto_content")
        self.assertEqual(r_pre.json()["opts"]["target_seconds"], 0.0)
        self.assertEqual(r_pre.json()["opts"]["review_profile"], "anime_youtube_full")

        r_bud = client.post("/api/deep753/budget", json={"source_seconds": 1380, "trim_seconds": 180, "wpm": 190}, headers=hdr)
        self.assertEqual(r_bud.status_code, 200)
        self.assertEqual(r_bud.json()["target_syllables"], 1311)

        r_aud = client.post(
            "/api/deep753/audit_script",
            json={
                "script_lines": [
                    "Biết anh đang tìm hội mạo hiểm giả, cô giới thiệu Pha Lê Xanh.",
                    "M",
                ],
                "source_cues": ["Anh đang tìm hội à? Vậy có muốn ghé qua Pha Lê Xanh không?"],
            },
            headers=hdr,
        )
        self.assertEqual(r_aud.status_code, 200)
        data = r_aud.json()
        self.assertEqual(len(data["garbage_cues"]), 1)
        self.assertIn("total", data["quality_score"])


if __name__ == "__main__":
    unittest.main()
