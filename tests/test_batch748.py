import tempfile
import unittest
from pathlib import Path
from unittest import mock

import editing742
import review744
import viet742


class TestBatch748(unittest.TestCase):
    def test_sanitize_vi_strips_replacement_char(self):
        self.assertEqual(viet742.sanitize_vi("Xin \ufffd chào  \ufffd bạn"), "Xin chào bạn")
        self.assertEqual(viet742.sanitize_vi(None), "")

    def test_validate_vi_reports_cue_id(self):
        items = [{"id": "c_63", "source": "Test"}]
        with self.assertRaises(ValueError) as ctx:
            viet742.validate_vi(items, [""])
        self.assertIn("c_63", str(ctx.exception))

    def test_editing742_rewrite_recovers_on_bad_line_8(self):
        lines = [
            {
                "id": f"s{i}",
                "a": float(i * 5),
                "b": float(i * 5 + 4),
                "text": f"Cảnh số {i} nhân vật hành động rất nhanh.",
                "evidence": f"Cảnh số {i} nhân vật hành động rất nhanh.",
            }
            for i in range(1, 9)
        ]
        # Line 8 is empty, line 3 contains a timestamp arrow, line 5 has \ufffd
        bad_response = {
            "lines": [
                "Cảnh một mở màn đầy căng thẳng.",
                "Cảnh hai tiếp tục truy đuổi.",
                "00:00:10 --> 00:00:14 lỗi mốc",
                "Cảnh bốn đưa ra lựa chọn khó.",
                "Cảnh năm \ufffd bùng nổ xung đột.",
                "Cảnh sáu lộ rõ bí mật.",
                "Cảnh bảy đổi chiều tình thế.",
                "   ",
            ]
        }
        opts = {"title": "Test", "characters": "", "model": "qwen", "rewrite": "drama", "permission": True, "cloud_sub": True}
        with tempfile.TemporaryDirectory() as td, mock.patch.object(
            editing742, "generate", return_value=bad_response
        ):
            out = editing742.rewrite(lines, opts, Path(td), {}, None, lambda *a: None)
            self.assertEqual(len(out), 8)
            # Bad line 8 falls back to original text instead of aborting Step 4
            self.assertEqual(out[7]["text"], lines[7]["text"])
            # Bad line 3 (timestamp arrow) falls back to original text
            self.assertEqual(out[2]["text"], lines[2]["text"])
            # Line 5 had \ufffd stripped cleanly and kept
            self.assertNotIn("\ufffd", out[4]["text"])
            self.assertIn("bùng nổ xung đột", out[4]["text"])
            # Valid fallback-triggered response is NOT cached
            cache_files = list((Path(td) / "_741" / "drama742").glob("*.json"))
            self.assertEqual(cache_files, [])

    def test_save_track_allows_deleting_cues(self):
        raw_cues = [
            {"id": "1", "start": 0.0, "end": 1.0, "source": "Này.", "text": "Này."},
            {"id": "2", "start": 1.5, "end": 2.0, "source": "rỊ", "text": "rỊ"},
            {"id": "3", "start": 2.5, "end": 4.0, "source": "Tôi à?", "text": "Tôi à?"},
        ]
        doc = {
            "stale_source": False,
            "revision": "rev1",
            "cues": raw_cues,
            "source_language": "vi",
        }
        saved_payloads = []

        class FakeWB:
            def __init__(self, _ui):
                pass

            def load(self, _p):
                return doc

            def save(self, _p, data):
                saved_payloads.append(data)

        fake_b = {"rows": [{"id": "ep1.mp4", "done": 1}], "opts": {}}
        fake_p = Path("ep1.mp4")
        fake_e = {"vi": {}, "checked744": [], "names744": []}
        fake_base = {
            "cues": [dict(c, pending=False, original=c["source"]) for c in raw_cues]
        }

        with mock.patch.object(review744, "Workbench", FakeWB), mock.patch.object(
            review744, "inspect", return_value=fake_base
        ), mock.patch("batch741.ui", return_value=object()), mock.patch(
            "batch741.data", return_value={}
        ), mock.patch("batch741.fresh", return_value="id1"):
            # Delete cue #2
            body = {
                "revision": "rev1",
                "value": [
                    {"id": "1", "start": 0.0, "end": 1.0, "source": "Này."},
                    {"id": "3", "start": 2.5, "end": 4.0, "source": "Tôi à?"},
                ],
            }
            review744.save_track(fake_b, fake_p, fake_e, body)
            self.assertEqual(len(saved_payloads), 1)
            self.assertEqual([c["id"] for c in saved_payloads[0]["cues"]], ["1", "3"])

            # Empty list must be rejected
            with self.assertRaises(ValueError):
                review744.save_track(fake_b, fake_p, fake_e, {"revision": "rev1", "value": []})

            # Unknown ID must be rejected
            with self.assertRaises(ValueError):
                review744.save_track(
                    fake_b,
                    fake_p,
                    fake_e,
                    {"revision": "rev1", "value": [{"id": "999", "start": 0.0, "end": 1.0, "source": "Sai"}]},
                )


if __name__ == "__main__":
    unittest.main()
