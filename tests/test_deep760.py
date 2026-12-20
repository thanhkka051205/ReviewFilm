import os
import pathlib
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import deep_anime753
import providers742


class TestDeep760AutoDefaults(unittest.TestCase):
    def test_version_760(self):
        self.assertEqual(deep_anime753.ENGINE_VERSION, "7.64")
        self.assertEqual(deep_anime753.PROMPT_VERSION, "deep_yt_v762")

    def test_providers_default_is_dynamic_auto(self):
        tok = providers742.batch_model.set("")
        try:
            with patch.dict(os.environ, {"GEMINI_SUB_MODEL": ""}, clear=False):
                self.assertEqual(providers742.model(), "auto")
        finally:
            providers742.batch_model.reset(tok)

        tok = providers742.batch_model.set("auto")
        try:
            with patch.dict(os.environ, {"GEMINI_SUB_MODEL": ""}, clear=False):
                self.assertEqual(providers742.model(), "auto")
        finally:
            providers742.batch_model.reset(tok)

    def test_fallback_order_prioritizes_strong_models(self):
        rows = [{"id": name, "price":"dual", "status":"listed"} for name in (
            "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.5-flash",
        )]
        with patch("model_access.per_key", return_value=({"mock":rows},0)):
            got = providers742.listed_candidates764("auto", {"gemini_free_confirmed764":True}, ["mock"])
        self.assertEqual(got[0][0], "gemini-3.6-flash")

    def test_shotcraft_header_is_dynamic_not_744(self):
        src = (ROOT / "shotcraft744.py").read_text(encoding="utf-8")
        self.assertNotIn("REVIEW STUDIO 7.44", src)
        self.assertIn("_da_ver.ENGINE_VERSION", src)


if __name__ == "__main__":
    unittest.main()
