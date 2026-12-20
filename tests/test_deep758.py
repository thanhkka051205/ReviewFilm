import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import deep_anime753
import viet742


class TestDeep758Integration(unittest.TestCase):
    def test_version_758(self):
        self.assertEqual(deep_anime753.ENGINE_VERSION, "7.64")
        self.assertEqual(deep_anime753.PROMPT_VERSION, "deep_yt_v762")

    def test_auto_clean_merges_fuzzy_ocr_and_extends_timestamps(self):
        rows = [
            {"id": "1", "start": 4.5, "end": 5.0, "source": "Không mày thì di."},
            {"id": "2", "start": 5.0, "end": 5.5, "source": "Không mòy thì ai."},
            {"id": "3", "start": 5.5, "end": 6.0, "source": "Không mày thì di."},
            {"id": "4", "start": 6.0, "end": 6.5, "source": "#IJI"},
            {"id": "5", "start": 6.5, "end": 7.0, "source": "⁄ h = — à"},
            {"id": "6", "start": 9.0, "end": 10.0, "source": "Giao ra đây."},
        ]
        kept, removed = viet742.auto_clean_ocr_cues(rows)
        self.assertEqual(len(kept), 2)
        self.assertEqual(removed, 4)
        self.assertEqual(kept[0]["start"], 4.5)
        self.assertEqual(kept[0]["end"], 6.0)
        self.assertEqual(kept[1]["source"], "Giao ra đây.")

    def test_polish_with_gemini_runs_ocr_preclean_automatically(self):
        rows = [
            {"id": "1", "start": 0.0, "end": 0.5, "source": "Không mày thì di."},
            {"id": "2", "start": 0.5, "end": 1.0, "source": "Không mòy thì ai."},
            {"id": "3", "start": 1.0, "end": 1.5, "source": "#IJI"},
            {"id": "4", "start": 3.0, "end": 4.0, "source": "Giao ra đây."},
        ]

        def fake_gemini(prompt, document="", stop=None, **kwargs):
            return {
                "translations": [
                    {"id": 1, "text": "Không mày thì ai."},
                    {"id": 2, "text": "Giao ra đây."},
                ]
            }, {"model": "mock"}

        with patch.object(viet742, "gemini", side_effect=fake_gemini):
            patches, fixed, total = viet742.polish_with_gemini(
                rows, {"cloud_sub": True}, {}, batch_size=80
            )
        # Pre-clean reduced 4 raw OCR rows -> 2 clean cues before calling Gemini
        self.assertEqual(total, 2)
        self.assertEqual(len(patches), 2)

    def test_batch741_guarded_export_wires_4layer_qc(self):
        b = (ROOT / "output741.py").read_text(encoding="utf-8")
        self.assertIn("report = run_4layer_quality_gate(", b)
        self.assertIn('with_suffix(".qc4layer.json")', b)
        gated = b.index("qc4layer = staged_quality_gate(")
        self.assertLess(gated, b.index("with zipfile.ZipFile", gated))
        self.assertLess(gated, b.index("folder.rename(final)", gated))
        self.assertIn('f"{label}_theo_ban_dung.srt"', b)
        js = (ROOT / "web" / "app741.js").read_text(encoding="utf-8")
        for key in ("qc_auto_srt", "qc_auto_blur", "qc_use_qwen_vl"):
            self.assertIn(key, js)


if __name__ == "__main__":
    unittest.main()
