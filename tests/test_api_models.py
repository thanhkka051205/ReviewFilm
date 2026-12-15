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
        self.assertIn("task-123", studio_models.safe_error(RuntimeError("Lỗi task-123 khi chạy model")))
        self.assertNotIn("AIzaSecretKey123456", studio_models.safe_error(RuntimeError("key=AIzaSecretKey123456")))

        with patch.dict(studio_models.WRITERS, {"ollama": ("Ollama", "OLLAMA_API_KEY", "http://127.0.0.1:11434", ["qwen3:8b"])}):
            cfg = studio_models.writer({"writer": "ollama"})
            self.assertEqual(cfg.base_url, "http://127.0.0.1:11434/v1")

        gem_reply = Mock()
        gem_reply.json.return_value = {
            "models": [
                {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/imagen-3.0-generate-002", "supportedGenerationMethods": ["generateContent"]},
            ]
        }
        with patch("studio_models.requests.get", return_value=gem_reply) as get_mock:
            res = studio_models.discover({"writer": "gemini", "writer_key": "k"}, "model")
        self.assertEqual(res["items"], [["auto", "auto (Tự chọn model khả dụng)"], ["gemini-3.6-flash", "gemini-3.6-flash"]])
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

    def test_gemini_generate_falls_back_to_latest_alternative_on_503(self):
        client = Mock()
        client.models.generate_content.side_effect = [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            SimpleNamespace(text='{"studio": 482}'),
        ]
        with patch("config.time.sleep"):
            resp = config.gemini_generate_with_fallback(
                client, "gemini-3.1-pro-preview", "hi", None, allow_model_fallback=True
            )
        self.assertEqual(resp.text, '{"studio": 482}')
        self.assertEqual(client.models.generate_content.call_args_list[-1].kwargs["model"], config.GEMINI_MODEL_CASCADE[0])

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


    def test_safe_error_handles_cancelled_error(self):
        import asyncio
        self.assertIn("bị ngắt", studio_models.safe_error(asyncio.CancelledError()))

    def test_edge_tts_retries_cancelled_error_and_recovers(self):
        import asyncio
        from tempfile import TemporaryDirectory
        import numpy as np
        import tts_omnivoice

        attempts = {"n": 0}

        class FakeCommunicate:
            def __init__(self, text, voice, **kwargs):
                self.text = text

            async def save(self, out_path):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise asyncio.CancelledError()
                Path(out_path).write_bytes(b"fake-mp3-data")

        with TemporaryDirectory() as d:
            out_wav = Path(d) / "seg.wav"
            with patch.dict(sys.modules, {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}):
                with patch("tts_omnivoice.time.sleep"):
                    with patch("tts_omnivoice._read_audio", return_value=(np.zeros(2400, dtype=np.float32), 0.1)):
                        arr, dur = tts_omnivoice._synth_edge_tts_wav("Xin chào", "vi-VN-NamMinhNeural", 1.0, out_wav)
            self.assertEqual(attempts["n"], 2)
            self.assertEqual(dur, 0.1)


    def test_v2_prompts_and_donghua_genre_loaded(self):
        import review_prompt
        self.assertIn("donghua_3d", review_prompt.GENRES)
        self.assertIn("hư ảnh", review_prompt.genre_prompt("donghua_3d").lower())
        self.assertIn("ANIME NHẬT BẢN", review_prompt.genre_prompt("anime_recap").upper())

    def test_vision_partial_missing_does_not_crash_require_all(self):
        from tempfile import TemporaryDirectory
        from scene_extractor import HighlightClip
        import vision_analyzer

        with TemporaryDirectory() as d:
            vid = Path(d) / "clip.mp4"
            vid.write_bytes(b"fake")
            clips = [HighlightClip(1, 0.0, 2.0, 1.0), HighlightClip(2, 2.0, 4.0, 1.0)]
            cfg = config.LLMConfig(provider="gemini", model="gemini-3.8-flash", api_key="k", enable_vision=True)
            f1 = Path(d) / "f1_0.5s.jpg"
            f1.write_bytes(b"jpg")
            with (
                patch("vision_analyzer.extract_clip_keyframes", return_value=[f1]),
                patch("vision_analyzer._describe_batch_gemini", side_effect=[{1: "0.5s Hai người đối diện."}, {}]),
            ):
                out = vision_analyzer.analyze_clips_with_vision(vid, clips, cfg, Path(d), require_all=True)
            self.assertEqual(out[1], "0.5s Hai người đối diện.")
            self.assertIn("Khung hình", out[2])

    def test_extract_accurate_source_srt_word_timestamps(self):
        from tempfile import TemporaryDirectory
        import numpy as np
        import script_generator

        fake_words = [
            SimpleNamespace(word="Vương", start=0.10, end=0.35),
            SimpleNamespace(word="Lâm", start=0.36, end=0.60),
            SimpleNamespace(word="đứng", start=0.62, end=0.85),
            SimpleNamespace(word="dậy.", start=0.86, end=1.15),
            SimpleNamespace(word="Ai", start=1.50, end=1.70),
            SimpleNamespace(word="đó?", start=1.72, end=2.05),
        ]
        fake_segs = [SimpleNamespace(start=0.10, end=2.05, text="Vương Lâm đứng dậy. Ai đó?", words=fake_words)]

        class FakeWhisper:
            def __init__(self, *a, **kw):
                pass
            def transcribe(self, audio, **kw):
                return iter(fake_segs), SimpleNamespace(language="vi")

        with TemporaryDirectory() as d:
            vid = Path(d) / "Tien_Nghich.mp4"
            vid.write_bytes(b"fake")
            pcm = np.zeros(16000, dtype=np.float32).tobytes()
            with (
                patch("script_generator.embedded_subtitles", return_value=[]),
                patch("config.run_cancellable_subprocess", return_value=SimpleNamespace(returncode=0, stdout=pcm)),
                patch.dict(sys.modules, {"faster_whisper": SimpleNamespace(WhisperModel=FakeWhisper)}),
            ):
                res = script_generator.extract_accurate_source_srt(vid, Path(d))
            self.assertEqual(res["cues"], 2)
            self.assertTrue((Path(d) / "input.srt").is_file())
            self.assertTrue((Path(d) / "Tien_Nghich_goc_chuan.srt").is_file())
            parsed = script_generator.parse_srt_file(Path(d) / "input.srt")
            self.assertEqual([x["text"] for x in parsed], ["Vương Lâm đứng dậy.", "Ai đó?"])
            self.assertAlmostEqual(parsed[0]["start"], 0.1, places=2)
            self.assertAlmostEqual(parsed[1]["start"], 1.5, places=2)




    def test_gemini_model_sorting_newest_to_oldest_and_cascade_on_429(self):
        import studio_quota as quota

        sample = [
            "gemini-3.1-pro-preview",
            "gemini-3.8-flash-lite",
            "gemini-2.5-flash",
            "gemini-4.0-flash",
            "gemini-3.8-flash",
            "gemini-3.6-flash",
            "gemini-3.1-flash-lite",
        ]
        ordered = sorted(sample, key=config.gemini_model_sort_key)
        self.assertEqual(
            ordered,
            [
                "gemini-4.0-flash",
                "gemini-3.8-flash",
                "gemini-3.8-flash-lite",
                "gemini-3.6-flash",
                "gemini-3.1-flash-lite",
                "gemini-3.1-pro-preview",
                "gemini-2.5-flash",
            ],
        )

        cfg = config.LLMConfig(provider="gemini", model="gemini-2.5-flash", api_key="legacy-test-key")
        called = []

        def fake_call():
            m = quota.current_model(cfg.model)
            called.append(m)
            if m == "gemini-2.5-flash":
                raise RuntimeError("429 RESOURCE_EXHAUSTED requests/day daily limit")
            if m == "gemini-2.5-flash-lite":
                raise RuntimeError("404 NOT_FOUND is not found for API version")
            if m == "gemini-2.5-pro":
                return {"ok": True, "used": m}
            raise RuntimeError("429 RESOURCE_EXHAUSTED daily")

        with patch("config.discover_gemini_models", return_value=["gemini-4-neon", "gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"]), quota.session({"retries": 2, "ai_rpm": 0}, Path(".")):
            res1 = quota.ai_call(cfg, "Đọc hình 1-6", fake_call)
            self.assertEqual(res1, {"ok": True, "used": "gemini-2.5-pro"})
            called_second = []
            def fake_call_2():
                m = quota.current_model(cfg.model)
                called_second.append(m)
                return {"ok": True, "used": m}
            res2 = quota.ai_call(cfg, "Đọc hình 7-12", fake_call_2)
            self.assertEqual(res2, {"ok": True, "used": "gemini-2.5-pro"})
            self.assertEqual(called_second, ["gemini-2.5-pro"])

    def test_gemini_auto_model_resolves_without_passing_literal_auto(self):
        import studio_quota as quota

        cfg = config.LLMConfig(provider="gemini", model="auto", api_key="test-key")
        seen = []

        def fake_call():
            m = quota.current_model(cfg.model)
            seen.append(m)
            return {"ok": m}

        with quota.session({"retries": 1}, Path(".")):
            res = quota.ai_call(cfg, "Kịch bản", fake_call)
        self.assertEqual(seen[0], config.GEMINI_MODEL_CASCADE[0])
        self.assertNotEqual(seen[0], "auto")
        self.assertEqual(res, {"ok": config.GEMINI_MODEL_CASCADE[0]})

    def test_generic_character_labels_are_flagged_for_replacement(self):
        for bad in (
            "Nam nhân mặc trang phục xanh đứng giữa không gian.",
            "Lão giả áo đỏ giơ tay ra.",
            "Nam tử tóc trắng bước lên.",
            "Nhân vật áo sáng đứng trên đầu rồng.",
        ):
            self.assertIsNotNone(script_generator.GENERIC_FORBIDDEN_RE.search(bad), bad)
        self.assertIsNone(script_generator.GENERIC_FORBIDDEN_RE.search("Vương Lâm bước lên đối mặt Thác Sâm."))

    def test_extract_srt_fallback_on_called_process_error_and_transcribe_ref(self):
        import subprocess
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as d:
            vid = Path(d) / "Conan_1223.mp4"
            vid.write_bytes(b"fake")
            wav = bytes([0] * 3200)
            calls = []

            def fake_subproc(cmd, **kw):
                calls.append(cmd)
                if len(calls) == 1:
                    raise subprocess.CalledProcessError(1, cmd, stderr="bad filter")
                return SimpleNamespace(returncode=0, stdout=wav, stderr=b"")

            class FakeWhisper:
                def __init__(self, *a, **kw):
                    pass

                def transcribe(self, audio, **kw):
                    seg = SimpleNamespace(
                        start=0.2,
                        end=1.2,
                        text="Conan phá án.",
                        words=[
                            SimpleNamespace(start=0.2, end=0.6, word=" Conan"),
                            SimpleNamespace(start=0.6, end=1.2, word=" phá án."),
                        ],
                    )
                    return [seg], SimpleNamespace(language="vi")

            with (
                patch("script_generator.embedded_subtitles", return_value=[]),
                patch("config.run_cancellable_subprocess", side_effect=fake_subproc),
                patch.dict(sys.modules, {"faster_whisper": SimpleNamespace(WhisperModel=FakeWhisper)}),
            ):
                res = script_generator.extract_accurate_source_srt(vid, Path(d))
                self.assertEqual(len(calls), 2)
                self.assertEqual(res["cues"], 1)
                txt = script_generator.transcribe_reference_audio(vid)
                self.assertEqual(txt, "Conan phá án.")

    def test_vision_empty_batch_falls_back_or_fills_without_crashing(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as d:
            vid = Path(d) / "conan.mp4"
            vid.write_bytes(b"fake")
            clips = [
                SimpleNamespace(index=1, start=0.0, end=5.0),
                SimpleNamespace(index=2, start=10.0, end=15.0),
            ]
            cfg = config.LLMConfig(provider="gemini", model="gemini-3.8-flash", api_key="k", enable_vision=True)

            def fake_desc(c, sel, lang, lines=None):
                m = vision_analyzer.quota.current_model(c.model)
                if m == "gemini-3.8-flash":
                    return {}
                return {p[0]: f"{clips[p[0]-1].start:.2f}s Conan chạy tới." for p in sel}

            with (
                patch("vision_analyzer.extract_clip_keyframes", return_value=[Path(d) / "f.jpg"]),
                patch("vision_analyzer._describe_batch_gemini", side_effect=fake_desc),
            ):
                out = vision_analyzer.analyze_clips_with_vision(vid, clips, cfg, Path(d), batch_size=1, require_all=True)
            self.assertEqual(len(out), 2)
            self.assertIn("Conan", out[1])

if __name__ == "__main__":
    unittest.main()
