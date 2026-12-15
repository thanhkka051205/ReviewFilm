"""Clone CPU control, timing, cancellation and reuse tests without downloading weights."""

import io
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
import soundfile as sf
try:
    import clone_cpu
    from review_timeline import fit_clone_rows
except ImportError as exc:
    raise unittest.SkipTest("Bộ clone CPU 6.1 không thuộc mã 7.20 (clone_cpu/fit_clone_rows); bản gốc giữ tại legacy_tests_original. Các test clone hiện hành vẫn chạy.") from exc
from config import OmniVoiceConfig, RenderCancelledError
from script_generator import ReviewScript, ScriptSegment
from tts_omnivoice import OmniVoiceSynthesizer, synthesize_script_audio
from test_auto_studio import tone, FF
import studio_server as server
import studio_models as models
import test_studio5 as v5


def speech(lines, notes=None):
    return ReviewScript(
        "Đọc thử",
        "vi",
        123,
        segments=[ScriptSegment(i + 1, [1], t, 1, pause_ms=80) for i, t in enumerate(lines)],
        notes=notes or {},
    )


def sample_settings(**kwargs):
    return dict(voice_provider="local", reference_text="Đây là lời trong mẫu.", consent=True, **kwargs)


class CloneCPU(unittest.TestCase):
    def test_preset_respects_gpu_and_device(self):
        for key, count in (("turbo", 6), ("fast", 8), ("standard", 12)):
            cfg = models.voice(sample_settings(clone_preset=key, clone_device="cpu", cpu_threads="4"), "test.wav")
            self.assertEqual((cfg.device, cfg.cpu_threads), ("cpu", 4))
            self.assertEqual(clone_cpu.steps(cfg, "cpu"), count)
            self.assertEqual(clone_cpu.steps(cfg, "cuda:0"), cfg.num_step)
        for bad in [
            dict(cpu_threads=-1),
            dict(cpu_threads=40),
            dict(clone_device="anything"),
            dict(clone_preset="xx"),
        ]:
            with self.assertRaises(ValueError):
                models.voice(sample_settings(**bad), "test.wav")

    def test_unsupported_bf16_cpu(self):
        self.assertEqual(clone_cpu.cpu_engine(object()), "FP32 compact")
        fake = Mock()
        fake.cpu._is_avx512_bf16_supported.return_value = True
        self.assertEqual(clone_cpu.cpu_engine(fake), "BF16")
        fake.cpu._is_avx512_bf16_supported.return_value = False
        self.assertEqual(clone_cpu.cpu_engine(fake), "FP32 compact")
        self.assertLessEqual(clone_cpu.thread_count(0), 6)
        self.assertEqual(clone_cpu.thread_count(1), 1)

    def test_cancellation_hook_removed_even_when_interrupted(self):
        stop = threading.Event()
        model = Mock()
        with self.assertRaises(RenderCancelledError), clone_cpu.generation(None, model, False, stop):
            hook = model.register_forward_pre_hook.call_args.args[0]
            hook()
            stop.set()
            hook()
            self.fail("Không kiểm tra dừng trước bước tiếp.")
        model.register_forward_pre_hook.return_value.remove.assert_called_once()

    def test_propagate_cancel_without_replacing_voice(self):
        with (
            TemporaryDirectory() as root,
            patch.object(
                OmniVoiceSynthesizer, "_synth_single_utterance", side_effect=RenderCancelledError("hủy")
            ) as speak,
        ):
            with self.assertRaises(RenderCancelledError):
                synthesize_script_audio(speech(["Nghe tôi nói."]), OmniVoiceConfig(mode="local"), Path(root))
            self.assertEqual(speak.call_count, 1)

    def test_reorder_retake_and_invalidation(self):
        cfg = OmniVoiceConfig(mode="local", clone_preset="turbo")
        with (
            TemporaryDirectory() as folder,
            patch.object(OmniVoiceSynthesizer, "_synth_single_utterance", return_value=(tone(1), 1)) as speak,
        ):
            a, b = "An dừng lại.", "Lan bước ra."

            def run(lines, config=cfg, notes=None):
                return synthesize_script_audio(
                    speech(lines, notes), config, Path(folder), output_name_prefix="test_"
                )

            first = run([a, b, a])
            self.assertEqual(speak.call_count, 2)
            self.assertAlmostEqual(sum(seg.actual_audio_sec for seg in first.segments), 3.24)
            self.assertEqual(first.segments[0].sub_timings[0]["text"], a)
            run([b, a])
            self.assertEqual(speak.call_count, 2)
            retake = dict(clone_takes={"1": dict(text=b, token="another")})
            run([b, a], notes=retake)
            run([b, a], notes=retake)
            self.assertEqual(speak.call_count, 3)
            run([b, a], cfg.model_copy(update={"clone_preset": "fast"}))
            self.assertEqual(speak.call_count, 5)
            run([b, a], cfg.model_copy(update={"ref_text": "Giọng khác."}))
            self.assertEqual(speak.call_count, 7)
            run([a, b], notes=retake)
            self.assertEqual(speak.call_count, 7)

    def test_benchmark_ignores_video_target_and_synthesizes_both_sentences(self):
        with (
            TemporaryDirectory() as root,
            patch.object(models, "require_voice"),
            patch.object(OmniVoiceSynthesizer, "_init_local"),
            patch.object(OmniVoiceSynthesizer, "_get_voice_clone_prompt"),
            patch.object(OmniVoiceSynthesizer, "_synth_single_utterance", return_value=(tone(1), 1)) as speak,
        ):
            for duration in (0, 12):
                result = models.clone_bench(sample_settings(duration=duration), Path(root), "test.wav")
                self.assertEqual(result["seconds"], 2)
                self.assertAlmostEqual(result["rtf"], result["elapsed"] / 2)
                self.assertAlmostEqual(sf.info(str(Path(root) / result["file"])).duration, 2.2)
                self.assertNotIn("reference_text", result)
            self.assertEqual(speak.call_count, 4)
            self.assertNotEqual(speak.call_args_list[0].args[0], speak.call_args_list[1].args[0])

    def test_benchmark_needs_sample_and_consent(self):
        for s in [
            dict(voice_provider="edge_tts"),
            dict(voice_provider="local"),
            dict(sample_settings(), consent=False),
        ]:
            with self.assertRaises(ValueError):
                models.clone_bench(s, Path("."), "test.wav")

    def test_no_cpu_fields_affect_other_providers(self):
        cfg = OmniVoiceConfig(mode="edge_tts")
        public = cfg.model_dump(exclude=cfg.cache_exclusions())
        self.assertTrue({"cpu_threads", "clone_preset", "api_key", "openai_tts_key"}.isdisjoint(public))
        self.assertTrue({"clone_device", "cpu_threads", "clone_preset"} <= server.PUBLIC_SETTINGS)


@unittest.skipUnless(FF, "requires FFmpeg")
class CloneWorkflow(unittest.TestCase):
    setUp = v5.Grounded.setUp
    run_job = v5.Grounded.run_job

    def test_upload_no_automatic_whisper_and_retake_exactly_one_line(self):
        with io.BytesIO() as f:
            sf.write(f, tone(4), 24000, format="WAV")
            with patch("script_generator.transcribe_reference_audio") as whisper:
                r = self.client.post("/api/audio?kind=ref", files={"file": ("mau.wav", f.getvalue())})
                self.assertEqual(r.status_code, 200)
                whisper.assert_not_called()
        opts = dict(self.s, **sample_settings(ref=r.json()["file"], clone_device="cpu", clone_preset="turbo"))
        opts.update(
            writer="manual", manual="An quay lại.\nCửa đóng rồi.", vision=False, story_url="", story_context=""
        )
        flags = []

        def speak(synth, *args):
            flags.append(synth._retake)
            return tone(1.25), 1.25

        with (
            patch.object(server, "require_voice"),
            patch.object(OmniVoiceSynthesizer, "_synth_single_utterance", speak),
        ):
            for act in ("script", "voice"):
                result = self.run_job(opts, act)
                self.assertTrue(result.get("ok"), result.get("message"))
            self.assertEqual(flags, [False, False])
            for n in (1, 2):
                result = self.run_job(dict(opts, sid=2, line="Cửa đóng rồi."), "revoice")
                self.assertTrue(result.get("ok"), result.get("message"))
                self.assertEqual(flags, [False, False] + [True] * n)
            result = self.run_job(opts, "voice")
            self.assertTrue(result.get("ok"), result.get("message"))
            self.assertEqual(len(flags), 4)


@unittest.skipUnless(FF, "requires FFmpeg")
class BoardFit(unittest.TestCase):
    def test_adjust_only_overflow_and_preserve_raw_speech(self):
        with TemporaryDirectory() as temp:
            lines = speech(["Một.", "Hai.", "Ba."]).segments
            for n, line in enumerate(lines):
                path = Path(temp) / f"{n}.wav"
                sf.write(path, tone(3), 24000)
                line.audio_path = str(path)
                line.actual_audio_sec = 3
                line.sub_timings = [dict(text=line.narration_text, start_offset=0, end_offset=2.9)]
            cfg = SimpleNamespace(duration_mode="auto", omnivoice=OmniVoiceConfig(mode="local"))
            groups = [
                (lines[0], lines[:2], [SimpleNamespace(duration=5.1)]),
                (lines[2], lines[2:], [SimpleNamespace(duration=4)]),
            ]
            original = Path(lines[0].audio_path)
            raw = original.read_bytes()
            saved = fit_clone_rows(cfg, groups)
            self.assertGreater(saved, 0)
            self.assertEqual(original.read_bytes(), raw)
            self.assertLessEqual(0.87 * (lines[0].actual_audio_sec + lines[1].actual_audio_sec), 5.1)
            self.assertLess(lines[1].sub_timings[0]["end_offset"], lines[1].actual_audio_sec)
            self.assertEqual(lines[2].actual_audio_sec, 3)
            self.assertTrue(lines[2].audio_path.endswith("2.wav"))
            self.assertTrue(lines[0].audio_path.endswith(".fit.wav"))
            self.assertEqual(fit_clone_rows(cfg, groups), 0)

    def test_manual_non_clone_and_hard_overflow(self):
        seg = speech(["Một."]).segments[0]
        seg.actual_audio_sec = 3
        groups = [(seg, [seg], [SimpleNamespace(duration=1)])]
        cfg = SimpleNamespace(duration_mode="manual", omnivoice=OmniVoiceConfig(mode="local"))
        self.assertEqual(fit_clone_rows(cfg, groups), 0)
        cfg.duration_mode = "auto"
        with self.assertRaisesRegex(ValueError, "dòng 1"):
            fit_clone_rows(cfg, groups)
        cfg.omnivoice = OmniVoiceConfig(mode="edge_tts")
        self.assertEqual(fit_clone_rows(cfg, groups), 0)
