import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
import script_generator
import studio_models
import tts_omnivoice
import vision_analyzer


class ApiModelsTests(unittest.TestCase):
    def test_extract_json_object_variants(self):
        self.assertEqual(config.extract_json_object('{"studio": 482}'), {"studio": 482})
        self.assertEqual(config.extract_json_object('```json\n{"studio": 482}\n```'), {"studio": 482})
        self.assertEqual(config.extract_json_object('Here is the result:\n{"studio": 482}\nDone.'), {"studio": 482})

    def test_gemini_generate_retries_429_and_fails_fast_on_zero_quota(self):
        client = Mock()
        client.models.generate_content.side_effect = [
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            SimpleNamespace(text='{"studio": 482}'),
        ]
        with patch("config.time.sleep") as sleeper:
            resp = config.gemini_generate_with_fallback(client, "gemini-3.8-flash", "hi", None)
        self.assertEqual(resp.text, '{"studio": 482}')
        self.assertEqual(client.models.generate_content.call_count, 2)
        sleeper.assert_called_once()

        client2 = Mock()
        client2.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED: limit: 0")
        with patch("config.time.sleep") as sleeper2:
            with self.assertRaises(RuntimeError):
                config.gemini_generate_with_fallback(client2, "gemini-3.1-pro-preview", "hi", None)
        self.assertEqual(client2.models.generate_content.call_count, 1)
        sleeper2.assert_not_called()

    def test_call_llm_json_openrouter_prefix_429_retry_and_response_format_fallback(self):
        cfg = config.LLMConfig(
            provider="openai_compatible",
            model="openai/gpt-5.4-mini",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
        )
        err_400 = RuntimeError("400 response_format json_object is not supported")
        err_400.status_code = 400
        err_429 = RuntimeError("429 rate limit exceeded")
        err_429.status_code = 429
        ok_resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='```json\n{"studio": 482}\n```'))])

        fake_client = Mock()
        fake_client.chat.completions.create.side_effect = [err_429, err_400, ok_resp]
        with patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=lambda **kw: fake_client)}), patch("time.sleep"):
            out = script_generator._call_llm_json(cfg, "sys", "usr")
        self.assertEqual(out, {"studio": 482})
        first_call = fake_client.chat.completions.create.call_args_list[0].kwargs
        self.assertNotIn("temperature", first_call)
        last_call = fake_client.chat.completions.create.call_args_list[-1].kwargs
        self.assertNotIn("response_format", last_call)

    def test_vision_openai_prefix_and_fallback(self):
        cfg = config.LLMConfig(
            provider="openai_compatible",
            model="openai/gpt-5.4-mini",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
        )
        ok_resp = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"descriptions": {"1": "red box"}}'))]
        )
        fake_client = Mock()
        fake_client.chat.completions.create.return_value = ok_resp
        with patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=lambda **kw: fake_client)}):
            out = vision_analyzer._describe_batch_openai(cfg, [(1, [])], "en")
        self.assertEqual(out, {1: "red box"})
        kwargs = fake_client.chat.completions.create.call_args.kwargs
        self.assertNotIn("temperature", kwargs)

    def test_studio_models_safe_error_ollama_url_and_discover(self):
        self.assertIn("HTTP 429", studio_models.safe_error(RuntimeError("RESOURCE_EXHAUSTED")))
        self.assertIn("quota", studio_models.safe_error(RuntimeError("429 RESOURCE_EXHAUSTED limit: 0")))

        with patch.dict(studio_models.WRITERS, {"ollama": ("Ollama", "OLLAMA_API_KEY", "http://127.0.0.1:11434", ["qwen3:8b"])}):
            cfg = studio_models.writer({"writer": "ollama"})
            self.assertEqual(cfg.base_url, "http://127.0.0.1:11434/v1")

        gem_reply = Mock()
        gem_reply.json.return_value = {
            "models": [
                {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/imagen-3.0-generate-002", "supportedGenerationMethods": ["generateContent"]},
            ]
        }
        with patch("studio_models.requests.get", return_value=gem_reply) as get_mock:
            res = studio_models.discover({"writer": "gemini", "writer_key": "k"}, "model")
        self.assertEqual(res["items"], [["gemini-3.8-flash", "gemini-3.8-flash"]])
        self.assertEqual(get_mock.call_args.kwargs["params"], {"pageSize": 1000})

    def test_post_audio_retries_429_with_retry_after(self):
        r429 = SimpleNamespace(ok=False, status_code=429, headers={"Retry-After": "1"})
        r200 = SimpleNamespace(ok=True, status_code=200, headers={})
        with patch("tts_omnivoice.requests.post", side_effect=[r429, r200]) as post_mock, patch("tts_omnivoice.time.sleep"):
            res = tts_omnivoice._post_audio("https://example.com/tts")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(post_mock.call_count, 2)


    def test_vision_extract_descriptions_handles_timestamp_and_prefixed_keys(self):
        self.assertEqual(
            vision_analyzer._extract_descriptions({"descriptions": {"10.0s": "A solid red rectangle"}}, [(1, [])]),
            {1: "A solid red rectangle"},
        )
        self.assertEqual(
            vision_analyzer._extract_descriptions({"descriptions": {"clip_index: 2": "Two characters"}}, [(2, [])]),
            {2: "Two characters"},
        )
        self.assertEqual(
            vision_analyzer._extract_descriptions({"1": "Direct dict"}, [(1, [])]),
            {1: "Direct dict"},
        )

    def test_gemini_generate_falls_back_to_lighter_model_on_503(self):
        client = Mock()
        client.models.generate_content.side_effect = [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            SimpleNamespace(text='{"studio": 482}'),
        ]
        with patch("config.time.sleep"):
            resp = config.gemini_generate_with_fallback(
                client, "gemini-3.1-pro-preview", "hi", None, allow_model_fallback=True
            )
        self.assertEqual(resp.text, '{"studio": 482}')
        self.assertEqual(client.models.generate_content.call_args_list[-1].kwargs["model"], "gemini-3.5-flash-lite")

    def test_split_api_keys_and_multi_key_rotation(self):
        self.assertEqual(config.split_api_keys("key1, key2\nkey3"), ["key1", "key2", "key3"])
        c1 = Mock()
        c1.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
        c2 = Mock()
        c2.models.generate_content.return_value = SimpleNamespace(text='{"studio": 482}')
        with patch.dict(sys.modules, {"google": SimpleNamespace(genai=SimpleNamespace(Client=lambda **kw: c2))}):
            resp = config.gemini_generate_with_fallback(
                c1, "gemini-3.6-flash", "hi", None, api_keys=["key1", "key2"]
            )
        self.assertEqual(resp.text, '{"studio": 482}')
        self.assertEqual(c1.models.generate_content.call_count, 1)
        self.assertEqual(c2.models.generate_content.call_count, 1)

if __name__ == "__main__":
    unittest.main()
