"""Translation adapter contract and installer safety tests.

Inference is mocked deliberately: this suite does not download M2M100, certify
Vietnamese semantic quality, or substitute for the installer's real CPU test.
"""
from collections import OrderedDict
from contextlib import nullcontext
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

import cpu738
from config import RenderCancelledError
import setup_translation739 as setup
import translation739 as translate


class Tokenizer:
    def encode(self, text, out_type=str):
        return text.split()

    def decode(self, pieces):
        return " ".join(pieces)


class ModelFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.files = {"model.bin": b"a" * 128, "config.json": b"{}",
                      "shared_vocabulary.json": b'["</s>","__en__","__vi__"]',
                      "sentencepiece.bpe.model": b"p" * 10000}
        for name, data in self.files.items():
            (self.directory / name).write_bytes(data)
        self.manifest = dict(schema=1, model_id=translate.MODEL_ID, engine="ctranslate2",
                             quantization="int8", device="cpu", tokenizer_verified=True,
                             source_revision="a" * 40, smoke_test={"ok": True},
                             files={name: {"size": len(value), "sha256": hashlib.sha256(value).hexdigest()}
                                    for name, value in self.files.items()})
        self.write_manifest()
        minimum = patch.object(translate, "MIN_MODEL_BYTES", 128)
        minimum.start()
        self.addCleanup(minimum.stop)
        translate.clear_cache()
        self.addCleanup(translate.clear_cache)

    def write_manifest(self):
        (self.directory / translate.READY_FILE).write_text(json.dumps(self.manifest), encoding="utf-8")

    def test_status_distinguishes_missing_runtime_from_present_model(self):
        with patch.object(translate, "_dependency_available", return_value=False):
            status = translate.status(self.directory)
        self.assertTrue(status["model_ready"])
        self.assertFalse(status["installed"])
        self.assertFalse(status["ready"])

    def test_missing_marker_not_ready_even_with_files(self):
        (self.directory / translate.READY_FILE).unlink()
        self.assertFalse(translate.status(self.directory)["model_ready"])

    def test_incomplete_install_smoke_flag_rejected(self):
        self.manifest["smoke_test"]["ok"] = False
        self.write_manifest()
        self.assertFalse(translate.status(self.directory)["model_ready"])

    def test_wrong_model_identity_rejected(self):
        self.manifest["model_id"] = "other/model"
        self.write_manifest()
        self.assertFalse(translate.status(self.directory)["model_ready"])

    def test_invalid_revision_rejected(self):
        self.manifest["source_revision"] = "main"
        self.write_manifest()
        self.assertFalse(translate.status(self.directory)["model_ready"])

    def test_corrupt_marker_rejected(self):
        (self.directory / translate.READY_FILE).write_text("{oops", encoding="utf-8")
        self.assertFalse(translate.status(self.directory)["model_ready"])

    def test_truncated_file_rejected(self):
        (self.directory / "model.bin").write_bytes(b"truncated")
        self.assertFalse(translate.status(self.directory)["model_ready"])

    def test_same_size_corruption_detected_before_native_loading(self):
        (self.directory / "model.bin").write_bytes(b"z" * 128)
        with patch.object(translate, "_dependency_available", return_value=True), \
                patch.object(translate.importlib, "import_module", side_effect=AssertionError("must hash first")):
            with self.assertRaisesRegex(translate.TranslationUnavailable, "mã kiểm tra"):
                translate._load_engine(self.directory)

    def test_cancel_during_hash_prevents_loading(self):
        event = threading.Event()
        event.set()
        with patch.object(translate, "_dependency_available", return_value=True):
            with self.assertRaises(RenderCancelledError):
                translate._load_engine(self.directory, event)

    def test_native_loader_is_local_cpu_and_cached(self):
        constructor, sp_constructor = Mock(), Mock(return_value=Tokenizer())
        modules = {"ctranslate2": SimpleNamespace(Translator=constructor),
                   "sentencepiece": SimpleNamespace(SentencePieceProcessor=sp_constructor)}
        with patch.object(translate, "_dependency_available", return_value=True), \
                patch.object(translate.importlib, "import_module", side_effect=modules.__getitem__), \
                patch.object(cpu738, "slot", return_value=nullcontext()), \
                patch.object(cpu738, "inference_threads", return_value=3):
            first = translate._load_engine(self.directory)
            second = translate._load_engine(self.directory)
        self.assertIs(first, second)
        constructor.assert_called_once_with(str(self.directory), device="cpu", compute_type="int8", inter_threads=1, intra_threads=3)
        sp_constructor.assert_called_once_with(model_file=str(self.directory / "sentencepiece.bpe.model"))

    def test_native_import_error_is_reported_not_ready(self):
        with patch.object(translate, "_dependency_available", return_value=True), \
                patch.object(translate.importlib, "import_module", side_effect=OSError("DLL unavailable")), \
                patch.object(cpu738, "slot", return_value=nullcontext()):
            with self.assertRaisesRegex(translate.TranslationUnavailable, "DLL unavailable"):
                translate._load_engine(self.directory)
            status = translate.status(self.directory)
        self.assertFalse(status["ready"])
        self.assertIn("DLL unavailable", status["detail"])


class TranslationContract(unittest.TestCase):
    def setUp(self):
        self.translator = Mock()
        self.translator.translate_batch.side_effect = lambda rows, **kw: [
            SimpleNamespace(hypotheses=[[kw["target_prefix"][i][0], "Xin", "chào", "</s>"]])
            for i in range(len(rows))]
        self.engine = dict(translator=self.translator, tokenizer=Tokenizer(), translations=OrderedDict())
        for item in (patch.object(translate, "_load_engine", return_value=self.engine),
                     patch.object(cpu738, "slot", side_effect=lambda *a, **k: nullcontext()),
                     patch.object(cpu738, "inference_threads", return_value=4)):
            item.start()
            self.addCleanup(item.stop)

    def test_rows_ids_order_and_source_not_mutated(self):
        rows = [{"id": "b", "source": "Hello there"}, {"id": 2, "source": "Good morning"}]
        original = copy.deepcopy(rows)
        answer = translate.translate_rows(rows, "en", "vi")
        self.assertEqual([r["id"] for r in answer], ["b", 2])
        self.assertEqual(rows, original)
        self.assertEqual(len(answer), len(rows))

    def test_source_prefix_and_end_token_and_target_prefix(self):
        translate.translate_rows([{"id": 1, "source": "彼 は 来る"}], "ja", "vi")
        args, kwargs = self.translator.translate_batch.call_args
        self.assertEqual(args[0], [["__ja__", "彼", "は", "来る", "</s>"]])
        self.assertEqual(kwargs["target_prefix"], [["__vi__"]])
        self.assertEqual(kwargs["max_input_length"], 0)
        self.assertEqual(kwargs["beam_size"], 4)
        self.assertTrue(kwargs["return_end_token"])

    def test_same_language_never_uses_model(self):
        with patch.object(translate, "_load_engine", side_effect=AssertionError("no model needed")):
            rows = translate.translate_rows([{"id": 1, "source": "Xin chào"}], "vi-VN", "vi")
        self.assertEqual(rows[0]["text"], "Xin chào")

    def test_auto_language_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "ngôn ngữ"):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "auto", "vi")
        self.translator.translate_batch.assert_not_called()

    def test_unknown_language_rejected(self):
        with self.assertRaises(ValueError):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "xx", "vi")

    def test_duplicate_ids_rejected(self):
        with self.assertRaisesRegex(ValueError, "Trùng"):
            translate.translate_rows([{"id": 1, "source": "Hi"}, {"id": 1, "source": "Bye"}], "en", "vi")

    def test_empty_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "trống"):
            translate.translate_rows([{"id": 1, "source": " \n "}], "en", "vi")

    def test_boolean_id_rejected(self):
        with self.assertRaises(ValueError):
            translate.translate_rows([{"id": True, "source": "Hello"}], "en", "vi")

    def test_long_input_fails_without_silent_truncation(self):
        source = " ".join("x" for _ in range(translate.MAX_SOURCE_PIECES + 1))
        with self.assertRaisesRegex(ValueError, "Tách câu"):
            translate.translate_rows([{"id": 1, "source": source}], "en", "vi")
        self.translator.translate_batch.assert_not_called()

    def test_native_missing_cues_fails_whole_call(self):
        self.translator.translate_batch.side_effect = None
        self.translator.translate_batch.return_value = []
        with self.assertRaisesRegex(ValueError, "thiếu câu"):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi")

    def test_wrong_target_prefix_is_not_accepted(self):
        self.translator.translate_batch.side_effect = lambda *a, **k: [SimpleNamespace(hypotheses=[["__en__", "hello", "</s>"]])]
        with self.assertRaisesRegex(ValueError, "sai mã"):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi")

    def test_incomplete_decode_is_not_accepted(self):
        self.translator.translate_batch.side_effect = lambda *a, **k: [SimpleNamespace(hypotheses=[["__vi__", "Xin"]])]
        with self.assertRaisesRegex(ValueError, "chưa kết thúc"):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi")

    def test_empty_native_translation_is_not_accepted(self):
        self.translator.translate_batch.side_effect = lambda *a, **k: [SimpleNamespace(hypotheses=[["__vi__", "</s>"]])]
        with self.assertRaisesRegex(ValueError, "câu trống"):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi")

    def test_unknown_word_warning_retained(self):
        self.translator.translate_batch.side_effect = lambda *a, **k: [SimpleNamespace(hypotheses=[["__vi__", "<unk>", "chào", "</s>"]])]
        answer = translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi")
        self.assertTrue(answer[0]["warnings"])

    def test_identical_lines_deduplicated_and_reused(self):
        rows = [{"id": 1, "source": "Hello"}, {"id": 2, "source": "Hello"}]
        answer = translate.translate_rows(rows, "en", "vi")
        translate.translate_rows(rows, "en", "vi")
        self.translator.translate_batch.assert_called_once()
        self.assertEqual(len(self.translator.translate_batch.call_args.args[0]), 1)
        self.assertEqual([r["id"] for r in answer], [1, 2])

    def test_translation_cache_separates_languages(self):
        rows = [{"id": 1, "source": "Hello"}]
        translate.translate_rows(rows, "en", "vi")
        translate.translate_rows(rows, "en", "ja")
        self.assertEqual(self.translator.translate_batch.call_count, 2)

    def test_glossary_flags_missing_names_without_rewriting(self):
        answer = translate.translate_rows([{"id": "name", "source": "Frieren comes home"}], "en", "vi",
                                          glossary={"Frieren": "Frieren"})
        self.assertEqual(answer[0]["text"], "Xin chào")
        self.assertIn("Frieren", answer[0]["warnings"][0])

    def test_cjk_name_with_no_spaces_is_checked(self):
        answer = translate.translate_rows([{"id": 1, "source": "フリーレンが来た"}], "ja", "vi",
                                          glossary="フリーレン = Frieren")
        self.assertTrue(answer[0]["warnings"])

    def test_latin_names_do_not_match_inside_other_names(self):
        answer = translate.translate_rows([{"id": 1, "source": "Hannah is here"}], "en", "vi",
                                          glossary=[{"source": "Anna", "target": "An Na"}])
        self.assertFalse(answer[0]["warnings"])

    def test_bad_glossary_is_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError, "từ điển"):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi", glossary="wrong format")

    def test_progress_is_monotonic_fraction(self):
        progress = []
        translate.translate_rows([{"id": i, "source": f"Hello {i}"} for i in range(9)], "en", "vi",
                                  cb=lambda fraction, message: progress.append(fraction))
        self.assertEqual(progress, sorted(progress))
        self.assertEqual(progress[-1], 1)
        self.assertTrue(all(0 <= x <= 1 for x in progress))

    def test_cancel_after_native_batch_returns_no_partial_answer(self):
        stop = threading.Event()
        def response(rows, **kwargs):
            stop.set()
            return [SimpleNamespace(hypotheses=[["__vi__", "Xin", "</s>"]]) for _ in rows]
        self.translator.translate_batch.side_effect = response
        with self.assertRaises(RenderCancelledError):
            translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi", stop=stop)

    def test_cancel_while_waiting_for_model_lock(self):
        ready, release, stop = threading.Event(), threading.Event(), threading.Event()
        def owner():
            with translate._LOCK:
                ready.set()
                release.wait(3)
        thread = threading.Thread(target=owner)
        thread.start()
        self.assertTrue(ready.wait(1))
        timer = threading.Timer(0.03, stop.set)
        timer.start()
        try:
            with self.assertRaises(RenderCancelledError):
                translate.translate_rows([{"id": 1, "source": "Hello"}], "en", "vi", stop=stop)
        finally:
            release.set()
            thread.join(2)
            timer.cancel()


class InstallerSafety(unittest.TestCase):
    def test_probe_ignores_broken_launcher_and_accepts_supported_executable(self):
        valid = {"version": [3, 11, 8], "bits": 64, "exe": "/good/python"}
        with patch.object(setup, "_inspect_python", side_effect=[None, valid]), \
                patch.object(setup.shutil, "which", return_value="/candidate/python"):
            self.assertEqual(setup.choose_python(), "/good/python")

    def test_probe_rejects_unsupported_versions(self):
        info = {"version": [3, 14, 0], "bits": 64, "exe": "/bad/python"}
        with patch.object(setup, "_inspect_python", return_value=info), \
                patch.object(setup.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "3.12"):
                setup.choose_python()

    def test_importing_installer_does_not_import_torch_or_transformers(self):
        result = subprocess.run([sys.executable, "-c", "import sys;import setup_translation739,translation739;assert 'torch' not in sys.modules;assert 'transformers' not in sys.modules"],
                                cwd=setup.BASE, check=True, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)

    def test_conversion_worker_cannot_run_in_main_environment(self):
        with self.assertRaisesRegex(RuntimeError, "venv_translation739"):
            setup.convert_worker(setup.MODEL_PARENT / "fake" / "model")

    def test_runtime_check_forces_offline_environment(self):
        with patch.object(setup, "_run") as run:
            setup._runtime_check(Path("python"), Path("model"), {"HF_HUB_OFFLINE": "0"})
        self.assertEqual(run.call_args.kwargs["env"]["HF_HUB_OFFLINE"], "1")
        self.assertEqual(run.call_args.kwargs["env"]["TRANSFORMERS_OFFLINE"], "1")

    def test_runtime_packages_do_not_change_torch_paddle(self):
        with patch.object(setup, "_package_version", side_effect=["4.6.0", ""]), \
                patch.object(setup, "_run") as run:
            self.assertEqual(setup._prepare_runtime(Path("python"), {}), "4.6.0")
        commands = [list(map(str, call.args[0])) for call in run.call_args_list]
        installations = [command for command in commands if "install" in command]
        self.assertEqual(len(installations), 1)
        self.assertEqual(installations[0][-1], "sentencepiece>=0.2.0,<0.3")
        self.assertFalse(any("torch" in value or "paddle" in value for command in installations for value in command))

    def test_publish_retains_previous_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old, stage = root / "model", root / "stage"
            old.mkdir(); stage.mkdir()
            (old / "weights").write_text("old"); (stage / "weights").write_text("new")
            backup = setup._publish_model(stage, old)
            self.assertEqual((backup / "weights").read_text(), "old")
            self.assertEqual((old / "weights").read_text(), "new")

    def test_failed_publish_rolls_back_old_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old, stage = root / "model", root / "missing-stage"
            old.mkdir(); (old / "weights").write_text("old")
            with self.assertRaises(FileNotFoundError):
                setup._publish_model(stage, old)
            self.assertEqual((old / "weights").read_text(), "old")


if __name__ == "__main__":
    unittest.main(verbosity=2)
