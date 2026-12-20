import tempfile
import unittest
from pathlib import Path
from unittest import mock

import batch741
import preset750
import providers742
import viet742


class TestBatch750(unittest.TestCase):
    def test_preset_save_list_overwrite_delete(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(preset750.list_presets(root), [])
            saved = preset750.save_preset(
                root,
                "Anime 9:16 Clone",
                {"ratio": "9:16", "framing": "fill_blur", "voice_provider": "vieneu_clone", "mask": True, "ignored": 123},
            )
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["opts"]["voice_provider"], "vieneu_clone")
            self.assertNotIn("ignored", saved[0]["opts"])
            # Overwrite same name
            preset750.save_preset(root, "Anime 9:16 Clone", {"ratio": "16:9", "voice_provider": "vieneu_clone"})
            listed = preset750.list_presets(root)
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["opts"]["ratio"], "16:9")
            # Delete
            preset750.delete_preset(root, "Anime 9:16 Clone")
            self.assertEqual(preset750.list_presets(root), [])

    def test_auto_clean_ocr_cues_filters_junk_and_duplicates(self):
        rows = [
            {"id": "1", "start": 0.0, "end": 0.5, "source": "Này.", "text": "Này."},
            {"id": "2", "start": 0.5, "end": 0.75, "source": "Này.", "text": "Này."},  # dup
            {"id": "3", "start": 1.0, "end": 1.2, "source": "rỊ", "text": "rỊ"},  # junk
            {"id": "4", "start": 1.5, "end": 1.7, "source": "ỊI", "text": "ỊI"},  # junk
            {"id": "5", "start": 2.0, "end": 2.2, "source": "* A-=.", "text": "* A-=."},  # junk
            {"id": "6", "start": 2.5, "end": 3.0, "source": "Ừ.", "text": "Ừ."},  # valid short
            {"id": "7", "start": 3.5, "end": 4.2, "source": "Hả?", "text": "Hả?"},  # valid short
            {"id": "8", "start": 5.0, "end": 6.0, "source": "Rein.", "text": "Rein."},  # valid name
        ]
        kept, removed = viet742.auto_clean_ocr_cues(rows)
        self.assertEqual(removed, 4)
        self.assertEqual([r["source"] for r in kept], ["Này.", "Ừ.", "Hả?", "Rein."])

    def test_gemini_retries_503_and_falls_back_model(self):
        calls = []

        def fake_post(url, env, header, payload):
            calls.append(url)
            if len(calls) <= 2:
                raise ValueError("GEMINI · HTTP 503 · Dịch vụ tạm thời không đáp ứng.")
            return {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": '{"translations":[{"id":1,"text":"Này."}]}'}]},
                    }
                ]
            }

        with mock.patch.object(providers742, "post", side_effect=fake_post), mock.patch.object(
            providers742.time, "sleep", return_value=None
        ):
            out, _ = providers742.gemini("test prompt")
        self.assertEqual(out["translations"][0]["text"], "Này.")
        self.assertGreaterEqual(len(calls), 3)
        self.assertNotEqual(calls[0], calls[2])

    def test_settings_accepts_vieneu_clone(self):
        cfg = batch741.settings(
            {
                "voice_provider": "vieneu_clone",
                "voice_model": "VieNeu-TTS v3 Turbo",
                "ref": "my_voice.wav",
                "reference_text": "Xin chào các bạn.",
                "consent": True,
                "cit_threads": 4,
            }
        )
        self.assertEqual(cfg["voice_provider"], "vieneu_clone")
        self.assertEqual(cfg["voice_model"], "VieNeu-TTS v3 Turbo")
        self.assertEqual(cfg["ref"], "my_voice.wav")
        self.assertTrue(cfg["consent"])
        self.assertEqual(cfg["cit_threads"], 4)


if __name__ == "__main__":
    unittest.main()
