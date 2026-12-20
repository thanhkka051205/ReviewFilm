import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import deep_anime753
import quality_gate_4layer as qg
import viet742


class TestDeep757(unittest.TestCase):
    def test_engine_version_757(self):
        self.assertEqual(deep_anime753.ENGINE_VERSION, "7.64")
        self.assertEqual(deep_anime753.PROMPT_VERSION, "deep_yt_v762")

    def test_no_openDetail_call_in_app741_js(self):
        js = (ROOT / "web" / "app741.js").read_text(encoding="utf-8")
        self.assertNotIn("openDetail(", js)

    def test_polish_saves_79_of_80_and_retries_only_missing_id(self):
        rows = [
            {"id": str(i + 1), "start": i * 2.0, "end": i * 2.0 + 1.5, "source": f"Cau goc {i + 1}"}
            for i in range(80)
        ]
        calls = []

        def fake_gemini(prompt, document="", stop=None, **kwargs):
            calls.append(prompt)
            if len(calls) == 1:
                items = []
                for cid in range(1, 81):
                    if cid == 42:
                        continue
                    if cid == 10:
                        items.append({"id": cid, "text": "[Nhiễu]"})
                    else:
                        items.append({"id": cid, "text": f"Cau da sua {cid}"})
                # Duplicate ID 5 should be ignored without crashing or discarding siblings
                items.append({"id": 5, "text": "Ban trung lap 5"})
                return {"translations": items}, {"model": "mock"}
            # Retry call MUST only ask for missing ID 42
            self.assertIn("[42]", prompt)
            return {"translations": [{"id": 42, "text": "Cau da sua 42"}]}, {"model": "mock"}

        with patch.object(viet742, "gemini", side_effect=fake_gemini):
            patches, fixed, total = viet742.polish_with_gemini(
                rows,
                {"cloud_sub": True, "glossary": "", "ocr_preclean": False},
                {},
                batch_size=80,
            )

        self.assertEqual(len(calls), 2)
        self.assertEqual(total, 80)
        self.assertEqual(fixed, 79)  # 79 dialogue cues fixed, ID 10 classified as noise -> ""
        self.assertEqual(patches[viet742.fingerprint(rows[4])], "Cau da sua 5")
        self.assertEqual(patches[viet742.fingerprint(rows[9])], "")
        self.assertEqual(patches[viet742.fingerprint(rows[41])], "Cau da sua 42")

    def test_clean_movie_title_rejects_snaptik_junk(self):
        r = qg.clean_movie_title("snaptik.vn_7695979804440530177.mp4")
        self.assertFalse(r["verified"])
        self.assertEqual(r["title"], "")

        good = qg.clean_movie_title("Frieren_Tap_01_FullHD.mp4")
        self.assertTrue(good["verified"])
        self.assertEqual(good["title"], "Frieren")

    def test_layer3_safety_honest_not_checked(self):
        res = qg.Layer3SafetyCheck().run("nonexistent_file.mp4")
        self.assertEqual(res["status"], "NOT_CHECKED")

    def test_layer4_content_checks_and_not_checked(self):
        empty = qg.Layer4AnimeContentCheck().run("video.mp4")
        self.assertEqual(empty["status"], "NOT_CHECKED")

        bad = qg.Layer4AnimeContentCheck().run(
            "video.mp4",
            sync_drift_ms=260.0,
            hardsub_collision=True,
            op_ed_leaked=True,
            visual_mismatches=[{"start": 12.0, "end": 18.0, "reason": "sai cảnh"}],
        )
        self.assertEqual(bad["status"], "FAIL")
        codes = {i["error_code"] for i in bad["issues"]}
        self.assertEqual(codes, {"SYNC_DRIFT", "HARDSUB_COLLISION", "OP_ED_LEAK", "MISMATCH_SCENE"})

    def test_qc757_endpoint_registered(self):
        b = (ROOT / "batch741.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/api/qc757/run")', b)
        self.assertIn('@app.get("/api/qc757/clean_title")', b)

        report = qg.run_4layer_quality_gate(
            "missing_video.mp4",
            sync_drift_ms=120.0,
        )
        for key in ("status", "overall_score", "total_errors", "layers", "issues"):
            self.assertIn(key, report)


if __name__ == "__main__":
    unittest.main()
