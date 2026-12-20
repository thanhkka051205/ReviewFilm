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


class TestDeep761AutoFailover(unittest.TestCase):
    def test_version_761(self):
        self.assertEqual(deep_anime753.ENGINE_VERSION, "7.64")
        self.assertEqual(deep_anime753.PROMPT_VERSION, "deep_yt_v762")

    def test_gemini_preserves_quota_cooldown_when_scope_unknown(self):
        tok = providers742.batch_model.set("auto")
        ctx = providers742.batch_options.set({"gemini_free_confirmed764": True})
        try:
            with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic"}, clear=False), patch.object(
                providers742, "listed_candidates764",
                return_value=[("gemini-3.6-flash", {"synthetic"}), ("gemini-3.5-flash", {"synthetic"})]
            ), patch.object(providers742, "post", side_effect=providers742.Limit743("HTTP 429")) as post:
                with self.assertRaises(providers742.Limit743):
                    providers742.gemini("test", schema={"type": "object"})
                self.assertEqual(post.call_count, 1)
        finally:
            providers742.batch_options.reset(ctx)
            providers742.batch_model.reset(tok)

    def test_render_cancelled_message_is_clear(self):
        import config, studio_models
        msg = studio_models.safe_error(config.RenderCancelledError("stopped"))
        self.assertNotIn("Kiểm tra tệp, model", msg)


if __name__ == "__main__":
    unittest.main()
