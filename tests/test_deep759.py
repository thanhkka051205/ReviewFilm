import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import deep_anime753
import writers743


class TestDeep759Scene72Fix(unittest.TestCase):
    def test_version_759(self):
        self.assertEqual(deep_anime753.ENGINE_VERSION, "7.64")
        self.assertEqual(deep_anime753.PROMPT_VERSION, "deep_yt_v762")

    def test_narration_length_error_not_disguised_as_schema_invalid(self):
        group = [
            {
                "clip_index": 72,
                "start": 100.0,
                "end": 105.0,
                "max_words": 10,
                "dialogue_context": "00:01:40,000 --> 00:01:45,000 Rein và Lily chuẩn bị tiến vào hang động của con rồng.",
                "visual_description": "",
            }
        ]
        # 20 words > max_words 10
        raw = {
            "segments": [
                {
                    "clip_index": 72,
                    "text": "Rein và Lily cùng nhau bước vào sâu bên trong hang động tối tăm nơi con rồng đang ẩn nấp chờ đợi.",
                    "evidence_id": "D1",
                }
            ]
        }
        det = writers743.normalize_detailed(raw, group)
        self.assertEqual(len(det["valid"]), 0)
        codes = {e["code"] for e in det["errors"]}
        self.assertIn("NARRATION_TOO_LONG", codes)
        self.assertNotIn("SCHEMA_INVALID", codes)

    def test_retry_feedback_and_dedup_wired_in_writers743(self):
        src = (ROOT / "writers743.py").read_text(encoding="utf-8")
        self.assertIn("_last_err_feedback", src)
        self.assertIn("Chi tiết lỗi cần sửa ngay:", src)
        self.assertIn("if diag_msg not in notes:", src)


if __name__ == "__main__":
    unittest.main()
