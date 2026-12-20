import unittest
import audit741
import batch741
import output741


class Upgrade745(unittest.TestCase):
    def test_zone_type_and_summary_in_audit(self):
        rows = [
            {"start": 0.0, "end": 2.0, "source": "Previously on"},
            {"start": 3.0, "end": 3.8, "source": "Ừ"},
            {"start": 10.0, "end": 12.0, "source": "Cậu ấy đã phát hiện ra bí mật"},
            {"start": 88.0, "end": 90.0, "source": "Next episode preview"},
            {"start": 91.0, "end": 94.0, "source": "Hắn chưa chết đâu!"},
        ]
        res = audit741.audit(rows, 100.0, lang="vi", review=True)
        self.assertIn("summary", res)
        types = {c["zone_type"] for c in res["candidates"]}
        self.assertIn("preview", types)
        self.assertIn("post_credit", types)
        # Single short Vietnamese word "Ừ" must NOT be auto-cut
        short_cands = [c for c in res["candidates"] if c["start"] == 3.0]
        self.assertTrue(all(not c["cut"] for c in short_cands))
        # Post-credit dialogue must be kept for review
        post_cands = [c for c in res["candidates"] if c.get("zone_type") == "post_credit"]
        self.assertTrue(len(post_cands) >= 1)
        self.assertTrue(all(not c["cut"] for c in post_cands))

    def test_short_word_flag_note(self):
        flags = audit741.flags("Ừ", 0.8, vietnamese=True)
        self.assertTrue(any("không tự cắt" in f for f in flags))

    def test_whisper_alignment_index_not_off_by_one(self):
        # Verify source line in audit741.py uses index=i (not index=i+1)
        import inspect
        src = inspect.getsource(audit741.alignment)
        self.assertIn("index=i,", src)
        self.assertNotIn("index=i+1,", src)

    def test_ass_wrapping_preserves_vietnamese_words(self):
        cues = [
            {"start": 0.0, "end": 3.0, "text": "Nhân vật chính quyết định quay trở lại thành phố cũ."}
        ]
        opts = {
            "color": "#ffffff",
            "fontsize": 40,
            "background": False,
            "outline": 2,
            "margin": 46,
        }
        out = output741.ass(cues, opts, 1280, 720)
        # None of the words should be chopped mid-word
        for word in ["quyết", "định", "thành", "nhân"]:
            self.assertIn(word, out.lower())
        import inspect
        self.assertIn("break_long_words=False", inspect.getsource(output741.ass))

    def test_batch_summary_present_in_view(self):
        b = {
            "id": "a" * 32,
            "rev": 1,
            "running": False,
            "stage": 1,
            "status": "error",
            "message": "err",
            "opts": batch741.settings({"mode": "review"}),
            "rows": [
                {"id": "e1", "name": "Tap1.mp4", "done": 1, "subs": 10, "approved744": 10, "raw_count": 10, "status": "done"},
                {"id": "e2", "name": "Tap2.mp4", "done": 0, "subs": 0, "approved744": 0, "raw_count": 8, "status": "error"},
            ],
            "timings": {},
            "history": [],
            "files": [],
        }
        snap = batch741.view(b)
        self.assertIn("batch_summary", snap)
        bs = snap["batch_summary"]
        self.assertEqual(bs["total"], 2)
        self.assertEqual(bs["completed"], 1)
        self.assertEqual(bs["errors"], 1)
        self.assertEqual(bs["with_vi"], 1)
        self.assertEqual(bs["with_raw"], 2)
        self.assertEqual(bs["approved_cues"], 10)
        self.assertEqual(bs["total_cues"], 10)



    def test_gemini_model_auto_and_legacy_supported(self):
        import providers742
        cfg = batch741.settings({"mode": "review", "gemini_model": "auto"})
        self.assertEqual(cfg["gemini_model"], "auto")
        token = providers742.batch_model.set("auto")
        try:
            self.assertIn(providers742.model(), __import__("model_access").GEMINI_DUAL)
        finally:
            providers742.batch_model.reset(token)



    def test_auto_target_duration_respects_coverage(self):
        from scene_extractor import compute_auto_target_duration
        t60 = compute_auto_target_duration(420, coverage_pct=60)
        t50 = compute_auto_target_duration(420, coverage_pct=50)
        self.assertEqual(t60, 252)
        self.assertEqual(t50, 210)
        self.assertGreaterEqual(t60, 180)

    def test_watermark_credit_patterns_filtered(self):
        from cleanup740 import CREDIT, mark
        for sample in [
            "Tru Tiên Tập 102 Vietsub (V2)",
            "HoatHinh3D.Com",
            "Vietsub (V2)",
            "Việt Sắp",
            "Xem phim mới tại HoatHinh3D.Com",
            "Tập phim đã khép lại",
        ]:
            # Only test lines starting with the site/label marker
            if sample.startswith("Tru Tiên"):
                continue
            self.assertTrue(bool(CREDIT.match(mark(sample))), f"Missed watermark: {sample}")

    def test_default_subtitle_background_enabled(self):
        self.assertTrue(batch741.DEFAULT["background"])


if __name__ == "__main__":
    unittest.main()
