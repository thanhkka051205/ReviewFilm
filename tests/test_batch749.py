import unittest
from pathlib import Path
from unittest import mock

import viet742


class TestBatch749(unittest.TestCase):
    def test_is_ocr_noisy_detects_corrupted_lines(self):
        self.assertTrue(viet742.is_ocr_noisy("œ« nôn tiễn ro."))
        self.assertTrue(viet742.is_ocr_noisy("Nhìn tran. bị -ï tưˆ ehún đời thột."))
        self.assertTrue(viet742.is_ocr_noisy("rỊ"))
        self.assertTrue(viet742.is_ocr_noisy("Giờ chị phải vào trong lồm'ýiệc,"))
        self.assertFalse(viet742.is_ocr_noisy("Tôi đang tìm hội mạo hiểm giả."))
        self.assertFalse(viet742.is_ocr_noisy("Cảm ơn cô đã có lòng tốt."))

    def test_polish_with_gemini_fixes_ocr_and_preserves_ids(self):
        rows = [
            {"id": "1", "start": 0.0, "end": 1.0, "source": "Nòy.", "text": "Nòy."},
            {"id": "2", "start": 1.0, "end": 2.0, "source": "Tôi là Ninga.", "text": "Tôi là Ninga."},
            {"id": "3", "start": 2.0, "end": 3.0, "source": "œ« nôn tiễn ro.", "text": "œ« nôn tiễn ro."},
        ]
        fake_reply = {
            "translations": [
                {"id": 1, "text": "Này."},
                {"id": 2, "text": "Tôi là Nino."},
                {"id": 3, "text": ""},  # blank fallback keeps sanitized original
            ]
        }
        opts = {"cloud_sub": True, "title": "Test", "characters": "Nino", "glossary": ""}
        with mock.patch.object(viet742, "gemini", return_value=(fake_reply, {})):
            patches, fixed, total = viet742.polish_with_gemini(rows, opts, Path("."))
        self.assertEqual(total, 3)
        self.assertEqual(fixed, 2)
        self.assertEqual(patches[viet742.fingerprint(rows[0])], "Này.")
        self.assertEqual(patches[viet742.fingerprint(rows[1])], "Tôi là Nino.")
        self.assertEqual(patches[viet742.fingerprint(rows[2])], "œ« nôn tiễn ro.")


if __name__ == "__main__":
    unittest.main()
