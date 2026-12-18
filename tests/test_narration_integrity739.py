"""Actual PCM/SRT identity checks; TTS inference is explicitly stubbed.

These tests certify stale-artifact rejection and sample timing, not pronunciation
quality or installed Windows voice engines.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from config import RenderCancelledError
import narration739 as narration


class Host:
    def __init__(self, root):
        self.root = root
        self.data = {"name": "Thử giọng"}

    def state(self, p):
        return self.data

    def update(self, p, **values):
        self.data.update(values)
        return self.data

    @staticmethod
    def read(path, default=None):
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default

    @staticmethod
    def write_json(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def saved(p, paths):
        return [{"name": path.name, "path": str(path.relative_to(p))} for path in paths]

    def storage(self):
        directory = self.root / "uploads"
        directory.mkdir(exist_ok=True)
        return directory

    def audio_file(self, token):
        path = self.storage() / token
        if not path.is_file():
            raise ValueError("Cần nạp lại tệp âm thanh.")
        return path

    @staticmethod
    def config(p, settings, needs_voice):
        return SimpleNamespace(omnivoice=SimpleNamespace(mode=settings["voice_provider"], device="cpu"))


def pcm(path, frames=2401, rate=24000, channels=1, value=1):
    with wave.open(str(path), "wb") as dst:
        dst.setnchannels(channels)
        dst.setsampwidth(2)
        dst.setframerate(rate)
        dst.writeframes(struct.pack("<h", value) * frames * channels)
    return path


class NarrationIntegrity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.p = self.root / "project"
        self.p.mkdir()
        self.host = Host(self.root)
        self.directory = self.p / ("narration739_" + "a" * 12)
        self.directory.mkdir()
        self.wav = pcm(self.directory / "Thuyet_minh.wav")
        self.srt = self.directory / "Thuyet_minh.srt"
        self.srt.write_text("1\n00:00:00,000 --> 00:00:00,100\nXin chào.\n", encoding="utf-8")
        self.script = "Xin chào."
        self.settings = {"voice_provider": "piper_tts", "voice": "test"}
        self.manifest = {"schema": 1, "seconds": 2401/24000,
                         "signature": narration.signature(self.script, self.settings),
                         "fingerprints": narration.artifact_fingerprints(self.directory),
                         "input_fingerprints": {}, "voice_provider": "piper_tts"}
        self.save_manifest()
        self.host.update(self.p, narration739={"directory": self.directory.name})

    def save_manifest(self):
        self.host.write_json(self.directory / "narration.json", self.manifest)

    def reuse(self):
        return narration.saved_narration(self.host, self.p, self.settings, self.script)

    def test_valid_sample_accurate_artifacts_reused(self):
        before = self.wav.read_bytes(), self.srt.read_bytes()
        directory, manifest = self.reuse()
        self.assertEqual(directory, self.directory)
        self.assertEqual(manifest["fingerprints"]["Thuyet_minh.wav"]["frames"], 2401)
        self.assertEqual(manifest["seconds"], 2401/24000)
        self.assertEqual(before, (self.wav.read_bytes(), self.srt.read_bytes()))

    def test_identical_bytes_with_new_mtime_still_reusable(self):
        self.wav.write_bytes(self.wav.read_bytes())
        self.srt.write_bytes(self.srt.read_bytes())
        self.assertEqual(self.reuse()[0], self.directory)

    def test_same_length_pcm_payload_tampering_rejected(self):
        size = self.wav.stat().st_size
        pcm(self.wav, value=2)
        self.assertEqual(self.wav.stat().st_size, size)
        with self.assertRaisesRegex(ValueError, "đã thay đổi.*Tạo lại giọng"):
            self.reuse()

    def test_same_length_srt_text_tampering_rejected(self):
        before = self.srt.read_bytes()
        self.srt.write_text(self.srt.read_text(encoding="utf-8").replace("chào", "cháo"), encoding="utf-8")
        self.assertEqual(len(before), self.srt.stat().st_size)
        with self.assertRaisesRegex(ValueError, "đã thay đổi.*Tạo lại giọng"):
            self.reuse()

    def test_changed_script_rejected(self):
        self.script = "Câu khác."
        with self.assertRaisesRegex(ValueError, "Lời hoặc thiết lập giọng đã đổi"):
            self.reuse()

    def test_changed_voice_settings_rejected(self):
        self.settings["speed"] = 1.2
        with self.assertRaisesRegex(ValueError, "Lời hoặc thiết lập giọng đã đổi"):
            self.reuse()

    def test_missing_artifacts_require_recreation(self):
        for path in (self.wav, self.srt):
            with self.subTest(name=path.name):
                data = path.read_bytes()
                path.unlink()
                with self.assertRaisesRegex(ValueError, "Tạo lại giọng"):
                    self.reuse()
                path.write_bytes(data)

    def test_missing_old_manifest_fingerprints_require_recreation(self):
        self.manifest.pop("fingerprints")
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "Thiếu dấu vân tay.*Tạo lại giọng"):
            self.reuse()

    def test_invalid_fingerprint_values_rejected(self):
        original = self.manifest["fingerprints"]["Thuyet_minh.wav"].copy()
        for key, value in (("sha256", "bad"), ("size", True), ("size", 0),
                           ("frames", "2401"), ("samplerate", False), ("channels", 0)):
            with self.subTest(field=key, value=value):
                self.manifest["fingerprints"]["Thuyet_minh.wav"] = dict(original, **{key: value})
                self.save_manifest()
                with self.assertRaisesRegex(ValueError, "Tạo lại giọng"):
                    self.reuse()

    def test_frame_count_independent_of_hash_is_verified(self):
        self.manifest["fingerprints"]["Thuyet_minh.wav"]["frames"] += 1
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            self.reuse()

    def test_changed_wav_sample_rate_rejected(self):
        pcm(self.wav, rate=16000)
        with self.assertRaisesRegex(ValueError, "mono 24 kHz"):
            self.reuse()

    def test_changed_wav_channels_rejected(self):
        pcm(self.wav, channels=2)
        with self.assertRaisesRegex(ValueError, "mono 24 kHz"):
            self.reuse()

    def test_malformed_wav_rejected(self):
        self.wav.write_bytes(b"corrupted file")
        with self.assertRaisesRegex(ValueError, "Không đọc được.*Tạo lại giọng"):
            self.reuse()

    def test_inconsistent_duration_rejected(self):
        for value in (0, .2, None, True, "0.100", float("nan")):
            with self.subTest(value=value):
                self.manifest["seconds"] = value
                self.save_manifest()
                with self.assertRaisesRegex(ValueError, "Thời lượng.*Tạo lại giọng"):
                    self.reuse()

    def test_invalid_manifest_type_rejected(self):
        self.host.write_json(self.directory / "narration.json", [])
        with self.assertRaisesRegex(ValueError, "Hồ sơ.*Tạo lại giọng"):
            self.reuse()

    def test_signature_includes_external_recording_and_srt_tokens(self):
        for key in ("take", "take_srt"):
            with self.subTest(key=key):
                self.assertNotEqual(narration.signature(self.script, {key: "old"}),
                                    narration.signature(self.script, {key: "new"}))

    def test_hash_validation_is_cancellable(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(RenderCancelledError):
            narration.saved_narration(self.host, self.p, self.settings, self.script, stop=stop)

    def test_export_srt_rejects_modified_audio(self):
        pcm(self.wav, value=3)
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            narration.export_srt(self.host, self.p, self.settings, self.script, lambda *a: None, None)

    def external(self):
        self.settings = {"voice_provider": "external", "language": "vi",
                         "take": "b" * 32 + ".wav", "take_srt": "c" * 32 + ".srt"}
        pcm(self.host.storage() / self.settings["take"])
        (self.host.storage() / self.settings["take_srt"]).write_bytes(self.srt.read_bytes())
        self.manifest.update(signature=narration.signature(self.script, self.settings),
                             voice_provider="external",
                             input_fingerprints=narration._input_fingerprints(self.host, self.settings))
        self.save_manifest()

    def test_external_recording_valid_reuse(self):
        self.external()
        self.assertEqual(self.reuse()[0], self.directory)

    def test_external_recording_in_place_change_with_preserved_mtime_rejected(self):
        self.external()
        take = self.host.storage() / self.settings["take"]
        before = take.stat()
        pcm(take, value=2)
        os.utime(take, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(take.stat().st_size, before.st_size)
        self.assertEqual(take.stat().st_mtime_ns, before.st_mtime_ns)
        with self.assertRaisesRegex(ValueError, "Bản thu ngoài.*đã thay đổi"):
            self.reuse()

    def test_external_source_srt_change_rejected(self):
        self.external()
        path = self.host.storage() / self.settings["take_srt"]
        path.write_text(path.read_text(encoding="utf-8").replace("chào", "cháo"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SRT nguồn đã thay đổi"):
            self.reuse()

    def test_missing_external_fingerprint_rejected(self):
        self.external()
        self.manifest.pop("input_fingerprints")
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "Thiếu dấu vân tay bản thu ngoài"):
            self.reuse()

    def test_missing_external_upload_requires_recreation(self):
        self.external()
        (self.host.storage() / self.settings["take"]).unlink()
        with self.assertRaisesRegex(ValueError, "tạo lại giọng"):
            self.reuse()

    def test_without_settings_still_checks_external_bytes(self):
        self.external()
        self.assertEqual(narration.saved_narration(self.host, self.p)[0], self.directory)
        pcm(self.host.storage() / self.settings["take"], value=8)
        with self.assertRaisesRegex(ValueError, "đã thay đổi"):
            narration.saved_narration(self.host, self.p)

    def test_generation_publishes_fingerprints_and_uses_content_keyed_external_cache(self):
        self.external()
        caches = []

        def synthesize(script, cfg, cache, progress, stop, **kwargs):
            caches.append(Path(cache))
            cache.mkdir(parents=True, exist_ok=True)
            for i, seg in enumerate(script.segments, 1):
                seg.audio_path = str(pcm(cache / f"{i}.wav", frames=2401))
                progress(i, len(script.segments), "")
            return script

        with patch("tts_omnivoice.synthesize_script_audio", side_effect=synthesize):
            narration.generate(self.host, self.p, self.settings, self.script, lambda *a: None, None)
            first, manifest = self.reuse()
            self.assertEqual(manifest["fingerprints"], narration.artifact_fingerprints(first))
            self.assertEqual(manifest["seconds"], 2401/24000)
            self.assertTrue(manifest["input_fingerprints"]["take"]["sha256"])
            pcm(self.host.storage() / self.settings["take"], value=7)
            narration.generate(self.host, self.p, self.settings, self.script, lambda *a: None, None)
            self.assertNotEqual(caches[0], caches[1])
            self.assertEqual(self.reuse()[1]["fingerprints"], narration.artifact_fingerprints(self.reuse()[0]))


if __name__ == "__main__":
    unittest.main()
