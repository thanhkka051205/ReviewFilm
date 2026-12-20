"""Comprehensive tests for Auto Review Studio v7.56 – Gemini Adaptive Review Engine."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import deep_anime753 as da
import providers742
import writers743


class TestGeminiAdaptive756(unittest.TestCase):
    def test_scene_72_bad_sibling_does_not_lose_valid_scenes(self):
        group = [
            {"clip_index": 71, "source_in": 100.0, "source_out": 110.0, "duration_sec": 10.0, "dialogue_context": "Rein bước vào phòng."},
            {"clip_index": 72, "source_in": 110.0, "source_out": 120.0, "duration_sec": 10.0, "dialogue_context": "Kẻ địch tấn công bất ngờ."},
            {"clip_index": 73, "source_in": 120.0, "source_out": 130.0, "duration_sec": 10.0, "dialogue_context": "Cậu rút kiếm chặn lại."},
        ]
        # Scene 72 has invalid evidence_id + duplicate + missing, sibling 71 and 73 are valid!
        raw = {
            "segments": [
                {"clip_index": 71, "text": "Rein nhanh chóng bước vào căn phòng tối.", "evidence_id": "D1"},
                {"clip_index": 72, "text": "Kẻ địch bất ngờ tung đòn tấn công.", "evidence_id": "WRONG"},
                {"clip_index": 73, "text": "Cậu kịp thời rút kiếm chặn đứng cú đánh.", "evidence_id": "D1"},
                {"clip_index": 999, "text": "Cảnh lạ ngoài nhóm.", "evidence_id": "D1"},
            ]
        }
        res = writers743.normalize_detailed(raw, group)
        self.assertIn(71, res["valid"])
        self.assertIn(73, res["valid"])
        self.assertNotIn(72, res["valid"])
        codes = {e["code"] for e in res["errors"]}
        self.assertIn("INVALID_EVIDENCE_ID", codes)
        self.assertIn("INVALID_SCENE_ID", codes)

    def test_missing_scene_72_reported_explicitly(self):
        group = [
            {"clip_index": 71, "source_in": 100.0, "source_out": 110.0, "duration_sec": 10.0, "dialogue_context": "Rein mở cửa."},
            {"clip_index": 72, "source_in": 110.0, "source_out": 120.0, "duration_sec": 10.0, "dialogue_context": "Cậu nhìn thấy bẫy."},
        ]
        raw = {"segments": [{"clip_index": 71, "text": "Rein cẩn trọng mở cánh cửa gỗ.", "evidence_id": "D1"}]}
        res = writers743.normalize_detailed(raw, group)
        self.assertEqual(list(res["valid"].keys()), [71])
        self.assertEqual(res["errors"][0]["scene_id"], 72)
        self.assertEqual(res["errors"][0]["code"], "MISSING_SCENE_ID")

    def test_multi_clip_segment_allowed(self):
        group = [
            {"clip_index": 1, "source_in": 10.0, "source_out": 20.0, "duration_sec": 10.0, "dialogue_context": "Cậu lao tới."},
            {"clip_index": 2, "source_in": 20.0, "source_out": 30.0, "duration_sec": 10.0, "dialogue_context": "Và chặn đòn."},
        ]
        raw = {"segments": [{"clip_indices": [1, 2], "text": "Cậu lao thẳng tới để chặn đứng đòn đánh.", "evidence_id": "D1"}]}
        res = writers743.normalize_detailed(raw, group)
        self.assertEqual(res["valid"][1]["clip_indices"], [1, 2])

    def test_separated_schemas_for_writer_reviewer_repair(self):
        self.assertNotEqual(writers743.WRITER_SCHEMA, writers743.REVIEWER_SCHEMA)
        self.assertIn("issues", writers743.REVIEWER_SCHEMA["properties"])
        self.assertIn("hallucination_count", writers743.REVIEWER_SCHEMA["required"])
        self.assertIn("segments", writers743.REPAIR_SCHEMA["properties"])
        for name in (
            "SCENE_ANALYSIS_SCHEMA",
            "CHARACTER_ANALYSIS_SCHEMA",
            "STORY_MAP_SCHEMA",
            "EVENT_RANKING_SCHEMA",
            "OUTLINE_SCHEMA",
            "WRITER_SCHEMA",
            "REVIEWER_SCHEMA",
            "REPAIR_SCHEMA",
            "VISUAL_MATCHING_SCHEMA",
            "METADATA_SCHEMA",
        ):
            self.assertTrue(hasattr(writers743, name))

    def test_auto_content_not_hardcoded_450s_and_varies_by_density(self):
        self.assertEqual(da.YOUTUBE_FULL_STORY_OPTS["duration_mode"], "auto_content")
        self.assertEqual(da.YOUTUBE_FULL_STORY_OPTS["target_seconds"], 0.0)
        low_sm = {"events": [{"tier": "B"}, {"tier": "C"}, {"tier": "C"}], "tiers": {"S": 0, "A": 0, "B": 1}}
        high_sm = {"events": [{"tier": "S"}] * 10 + [{"tier": "A"}] * 12, "tiers": {"S": 10, "A": 12, "B": 4}}
        d_low = da.recommend_adaptive_duration(1380.0, 180.0, low_sm, detail_level="balanced")
        d_high = da.recommend_adaptive_duration(1380.0, 180.0, high_sm, detail_level="balanced")
        self.assertLess(d_low["target_seconds"], d_high["target_seconds"])
        d_conc = da.recommend_adaptive_duration(1380.0, 180.0, high_sm, detail_level="concise")
        d_det = da.recommend_adaptive_duration(1380.0, 180.0, high_sm, detail_level="detailed")
        self.assertLess(d_conc["target_seconds"], d_high["target_seconds"])
        self.assertLess(d_high["target_seconds"], d_det["target_seconds"])

    def test_gemini_auto_does_not_default_to_flash_lite_or_paid_in_free_mode(self):
        free_pick = da.pick_gemini_model("writer", billing_mode="free")
        self.assertNotIn("flash-lite", free_pick["model"])
        self.assertNotIn("pro-preview", free_pick["model"])
        paid_pick = da.pick_gemini_model("writer", billing_mode="paid")
        self.assertTrue(paid_pick["model"])

    def test_classify_api_error_codes(self):
        self.assertEqual(providers742.classify_api_error(401)["code"], "API_KEY_INVALID")
        self.assertEqual(providers742.classify_api_error(404)["code"], "MODEL_UNAVAILABLE")
        self.assertEqual(providers742.classify_api_error(429, "rate limit")["code"], "API_RATE_LIMIT")
        self.assertEqual(providers742.classify_api_error(429, "RESOURCE_EXHAUSTED quota")["code"], "API_QUOTA_EXHAUSTED")
        self.assertEqual(providers742.classify_api_error(400, "invalid response_schema")["code"], "API_SCHEMA_UNSUPPORTED")
        self.assertEqual(providers742.classify_api_error(503)["code"], "HTTP_503")
        self.assertEqual(providers742.classify_api_error(None, "request timeout")["code"], "API_TIMEOUT")
        self.assertEqual(providers742.classify_api_error(None, "safety blocked")["code"], "SAFETY_BLOCKED")

    def test_v756_api_endpoints(self):
        from fastapi.testclient import TestClient
        import studio_server

        client = TestClient(studio_server.app, base_url="http://127.0.0.1:8000")
        hdr = {"X-Studio": "4"}
        r_dur = client.post(
            "/api/deep756/recommend_duration",
            json={"source_seconds": 1380, "trim_seconds": 180, "detail_level": "detailed"},
            headers=hdr,
        )
        self.assertEqual(r_dur.status_code, 200)
        self.assertEqual(r_dur.json()["duration_mode"], "auto_content")

        r_mod = client.get("/api/deep756/models?billing_mode=free", headers=hdr)
        self.assertEqual(r_mod.status_code, 200)
        self.assertNotIn("flash-lite", r_mod.json()["selected"]["writer"]["model"])


if __name__ == "__main__":
    unittest.main()
