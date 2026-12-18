"""Subtitle editor/translation contracts plus real FFmpeg exports.

Model responses are mocked explicitly. These tests do not measure Vietnamese
recognition/translation accuracy or substitute for human review of a real film.
"""
from copy import deepcopy
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from config import RenderCancelledError
import subtitle_workbench739 as sw


SRT = "1\n00:00:00,200 --> 00:00:01,200\nChào bạn!\n\n2\n00:00:01,500 --> 00:00:02,500\nTôi là An.\n"


class FakeHost:
    def __init__(self, root, source=None, duration=3):
        self.root = root
        self.mutex = threading.RLock()
        self.locked = set()
        self.pid = "a" * 32
        self.p = root / self.pid
        self.p.mkdir()
        self.source = self.p / "Film.mp4"
        if source:
            shutil.copyfile(source, self.source)
        else:
            self.source.write_bytes(b"fixture-media-identity")
        self.write_json(self.p / "state.json", {"id": self.pid, "name": "Fixture", "original": self.source.name,
            "seconds": duration, "settings": {}, "files": [], "draft": []})

    def folder(self, pid):
        if pid != self.pid:
            raise ValueError("unknown project")
        return self.p

    def state(self, p):
        return self.read(p / "state.json")

    def read(self, p, default=None):
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

    def write_json(self, p, data):
        temp = p.with_suffix(".part")
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        temp.replace(p)

    def saved(self, p, files):
        return [{"name": x.name, "url": f"/media/{p.name}/{x.name}"} for x in files if x.is_file()]


class Parsing(unittest.TestCase):
    def test_srt_vietnamese_multiline(self):
        rows = sw.parse_subtitles(SRT.replace("Chào bạn!", "Chào bạn!\nBạn khỏe không?"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["text"], "Chào bạn!\nBạn khỏe không?")
        self.assertEqual(rows[1]["start"], 1.5)

    def test_utf8_bom_and_crlf(self):
        self.assertEqual(sw.parse_subtitles(sw.decode_text(("\ufeff" + SRT.replace("\n", "\r\n")).encode())), sw.parse_subtitles(SRT))

    def test_utf16_keeps_accents(self):
        self.assertEqual(sw.decode_text(SRT.encode("utf-16")), SRT)

    def test_unknown_encoding_rejected(self):
        with self.assertRaises(HTTPException):
            sw.decode_text(b"\x81\x82abc")

    def test_malformed_cue_not_silently_skipped(self):
        with self.assertRaises(HTTPException):
            sw.parse_subtitles(SRT + "\n3\nnot a time\nLost text")

    def test_invalid_minutes_rejected(self):
        with self.assertRaises(HTTPException):
            sw.parse_subtitles(SRT.replace("00:00:01,200", "00:67:01,200"))

    def test_vtt_settings_entities_and_note(self):
        text = "WEBVTT\n\nNOTE comment\nignore this\n\nfirst\n00:00.200 --> 00:01.200 align:start\n<i>Tôi &amp; bạn</i>\n"
        self.assertEqual(sw.parse_subtitles(text, ".vtt"), [{"start": .2, "end": 1.2, "text": "Tôi & bạn"}])

    def test_ass_text_commas_and_override_tags(self):
        text = "[Script Info]\nTitle: test\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:00.20,0:00:01.20,Default,,0,0,0,,{\\i1}Chào, bạn{\\i0}\\NThật vui!"
        self.assertEqual(sw.parse_subtitles(text, ".ass")[0]["text"], "Chào, bạn\nThật vui!")

    def test_ass_missing_format_rejected(self):
        with self.assertRaises(HTTPException):
            sw.parse_subtitles("[Events]\nDialogue: 0,0:00:00.20,0:00:01.20,Default,,0,0,0,,Chào", ".ass")

    def test_timestamp_rounding_carries(self):
        self.assertEqual(sw.format_time(59.9996), "00:01:00,000")
        self.assertEqual(sw.format_time(3599.9996, "vtt"), "01:00:00.000")
        self.assertEqual(sw.format_time(59.996, "ass"), "0:01:00.00")

    def test_glossary_formats(self):
        self.assertEqual(sw.parse_glossary("Yuki = Yuki\nKyoufu: Nỗi sợ"), {"Yuki": "Yuki", "Kyoufu": "Nỗi sợ"})
        self.assertEqual(sw.parse_glossary("A => B"), {"A": "B"})
        self.assertEqual(sw.parse_glossary("A → B"), {"A": "B"})
        self.assertEqual(sw.parse_glossary([{"source": "A", "target": "B"}]), {"A": "B"})
        with self.assertRaises(HTTPException):
            sw.parse_glossary("missing separator")

    def test_conflicting_duplicate_glossary_does_not_silently_pick_last(self):
        for value in ("Yuki = Tuyết\nYuki = Dũng", "A\u0301 = Một\nÁ = Hai",
                      [{"source": "A", "target": "B"}, {"source": "A", "target": "C"}]):
            with self.subTest(value=value), self.assertRaises(HTTPException):
                sw.parse_glossary(value)
        self.assertEqual(sw.parse_glossary("Yuki = Tuyết\nYuki = Tuyết"), {"Yuki": "Tuyết"})


class Workspace(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.host = FakeHost(Path(self.temp.name))
        self.p = self.host.p
        self.w = sw.Workbench(self.host)

    def import_vi(self):
        return self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="vi", target_language="vi")

    def approve(self, doc):
        for cue in doc["cues"]:
            cue["reviewed"] = True
        return self.w.save(self.p, doc)

    def test_new_document_has_no_fake_transcript(self):
        doc = self.w.public(self.p)
        self.assertEqual(doc["cues"], [])
        self.assertFalse(doc["qa"]["ready"])
        self.assertEqual(doc["revision"], 0)

    def test_source_only_import_keeps_translation_empty(self):
        doc = self.w.import_rows(self.p, [{"start": 0, "end": 1, "text": "Hello"}], source_language="en")
        self.assertEqual(doc["cues"][0]["source"], "Hello")
        self.assertEqual(doc["cues"][0]["text"], "")
        self.assertEqual(doc["qa"]["empty_targets"], 1)

    def test_same_language_import_copies_but_does_not_approve(self):
        doc = self.import_vi()
        self.assertEqual(doc["cues"][0]["source"], doc["cues"][0]["text"])
        self.assertEqual(doc["qa"]["unreviewed"], 2)

    def test_target_import_matches_timing_and_preserves_source(self):
        source = [{"start": .2, "end": 1.2, "text": "Hello"}, {"start": 1.5, "end": 2.5, "text": "I am An."}]
        before = self.w.import_rows(self.p, source, source_language="en")
        after = self.w.import_rows(self.p, sw.parse_subtitles(SRT), track="target")
        self.assertEqual([c["id"] for c in before["cues"]], [c["id"] for c in after["cues"]])
        self.assertEqual(after["cues"][1]["source"], "I am An.")
        self.assertEqual(after["cues"][1]["text"], "Tôi là An.")

    def test_target_import_rejects_guessing_different_cue_counts(self):
        self.import_vi()
        prior = (self.p / sw.DOCUMENT).read_bytes()
        with self.assertRaises(HTTPException):
            self.w.import_rows(self.p, [{"start": 0, "end": 2, "text": "Merged translation"}], track="target")
        self.assertEqual((self.p / sw.DOCUMENT).read_bytes(), prior)

    def test_target_import_rejects_wrong_timing(self):
        self.import_vi()
        rows = sw.parse_subtitles(SRT)
        rows[0]["start"] += .02
        with self.assertRaises(HTTPException):
            self.w.import_rows(self.p, rows, track="target")

    def test_target_only_then_source_pairs_exactly(self):
        self.w.import_rows(self.p, sw.parse_subtitles(SRT), track="target", source_language="en")
        english = sw.parse_subtitles(SRT.replace("Chào bạn!", "Hello!").replace("Tôi là An.", "I am An."))
        doc = self.w.import_rows(self.p, english, track="source")
        self.assertEqual(doc["cues"][0]["text"], "Chào bạn!")
        self.assertEqual(doc["cues"][0]["source"], "Hello!")

    def test_editor_rejects_stale_revision_without_loss(self):
        doc = self.import_vi()
        self.approve(deepcopy(doc))
        prior = (self.p / sw.DOCUMENT).read_bytes()
        with self.assertRaises(HTTPException) as caught:
            self.w.save(self.p, doc)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual((self.p / sw.DOCUMENT).read_bytes(), prior)

    def test_review_invalidated_after_text_or_timing_edit(self):
        doc = self.approve(self.import_vi())
        doc["cues"][0]["text"] = "Chào An!"
        doc["cues"][1]["start"] = 1.6
        doc = self.w.save(self.p, doc)
        self.assertEqual(doc["qa"]["unreviewed"], 2)

    def test_review_invalidated_when_language_changes(self):
        doc = self.approve(self.import_vi())
        doc["source_language"] = "en"
        doc = self.w.save(self.p, doc)
        self.assertEqual(doc["qa"]["unreviewed"], 2)

    def test_numeric_boundaries_rejected(self):
        doc = self.import_vi()
        for field, value in [("start", float("nan")), ("start", float("inf")), ("start", True), ("start", -1), ("end", .1), ("end", 3.5), ("end", "bad")]:
            with self.subTest(field=field, value=value), self.assertRaises(HTTPException):
                candidate = deepcopy(doc)
                candidate["cues"][0][field] = value
                self.w.save(self.p, candidate)

    def test_duplicate_ids_rejected(self):
        doc = self.import_vi()
        doc["cues"][1]["id"] = doc["cues"][0]["id"]
        with self.assertRaises(HTTPException):
            self.w.save(self.p, doc)

    def test_shorter_than_srt_precision_rejected(self):
        doc = self.import_vi()
        doc["cues"][0].update(start=.20001, end=.20002)
        with self.assertRaises(HTTPException):
            self.w.save(self.p, doc)

    def test_overlapping_dialogue_warns_without_retiming(self):
        doc = self.import_vi()
        doc["cues"][1]["start"] = 1.0
        after = self.w.save(self.p, doc)
        self.assertEqual(after["cues"][1]["start"], 1)
        self.assertIn("overlap", [i["code"] for i in after["cues"][1]["issues"]])

    def test_out_of_order_stays_visible_and_export_blocked(self):
        doc = self.import_vi()
        doc["cues"].reverse()
        after = self.w.save(self.p, doc)
        self.assertFalse(after["qa"]["structural_ok"])
        with self.assertRaises(HTTPException):
            self.w.export(self.p, {"strict": False})

    def test_glossary_warning_does_not_overwrite_translation(self):
        doc = self.import_vi()
        doc["glossary"] = {"An": "Ân"}
        after = self.w.save(self.p, doc)
        self.assertEqual(after["cues"][1]["text"], "Tôi là An.")
        self.assertIn("glossary", [i["code"] for i in after["cues"][1]["issues"]])

    def test_strict_export_requires_review(self):
        self.import_vi()
        with self.assertRaises(HTTPException) as caught:
            self.w.export(self.p, {"strict": True})
        self.assertEqual(caught.exception.status_code, 409)

    def test_draft_export_marked_and_exact_text(self):
        doc = self.import_vi()
        out = self.w.export(self.p, {"strict": False})
        self.assertTrue(out["draft"])
        self.assertIn("nhap", out["files"][0]["name"])
        self.assertEqual(sw.parse_subtitles((self.p / out["files"][0]["name"]).read_text()), sw.parse_subtitles(SRT))
        self.assertEqual(self.w.public(self.p)["revision"], doc["revision"])

    def test_approved_exports_srt_vtt_ass_roundtrip(self):
        self.approve(self.import_vi())
        for fmt in ("srt", "vtt", "ass"):
            with self.subTest(format=fmt):
                out = self.w.export(self.p, {"strict": True, "format": fmt})
                path = self.p / out["files"][0]["name"]
                self.assertEqual(sw.parse_subtitles(path.read_text(), "." + fmt), sw.parse_subtitles(SRT))
        self.assertEqual(len(self.w.public(self.p)["files"]), 3)

    def test_source_export_never_fills_empty_translation(self):
        self.w.import_rows(self.p, [{"start": 0, "end": 1, "text": "Hello"}], source_language="en")
        out = self.w.export(self.p, {"track": "source", "strict": True})
        self.assertIn("Hello", (self.p / out["files"][0]["name"]).read_text())
        with self.assertRaises(HTTPException):
            self.w.export(self.p, {"track": "target", "strict": False})

    def test_source_change_blocks_save_and_export(self):
        doc = self.import_vi()
        self.host.source.write_bytes(b"different source video")
        self.assertTrue(self.w.public(self.p)["stale_source"])
        with self.assertRaises(HTTPException):
            self.w.save(self.p, doc)
        with self.assertRaises(HTTPException):
            self.w.export(self.p, {"strict": False})

    def test_reimport_after_source_change_keeps_archive(self):
        self.import_vi()
        self.host.source.write_bytes(b"new source")
        after = self.import_vi()
        self.assertFalse(after["stale_source"])
        self.assertTrue(list((self.p / "lich_su_phu_de739").glob("*.json")))

    def test_edit_invalidates_export_listing_not_historical_file(self):
        doc = self.import_vi()
        out = self.w.export(self.p, {"strict": False})
        self.assertEqual(len(self.w.public(self.p)["files"]), 1)
        doc["cues"][0]["text"] = "Xin chào!"
        self.w.save(self.p, doc)
        self.assertEqual(self.w.public(self.p)["files"], [])
        self.assertTrue((self.p / out["files"][0]["name"]).is_file())

    def test_busy_lock_prevents_changes_and_releases_on_failure(self):
        self.host.locked.add(self.host.pid)
        with self.assertRaises(HTTPException):
            with self.w.edit(self.host.pid):
                self.fail("must not acquire")
        self.host.locked.clear()
        with self.assertRaises(RuntimeError):
            with self.w.edit(self.host.pid):
                raise RuntimeError("failed mutation")
        self.assertNotIn(self.host.pid, self.host.locked)

    def test_adoption_marks_incomplete_extraction(self):
        from subtitle732 import fingerprint
        (self.p / "input.srt").write_text(SRT)
        self.host.write_json(self.p / "subtitle_report732.json", {"source": fingerprint(self.host.source), "primary": "screen", "complete": False, "approximate_screen_timing": True})
        doc = self.w.adopt(self.p, {})
        self.assertFalse(doc["provenance"]["complete"])
        self.assertTrue(doc["provenance"]["approximate_timing"])
        doc = self.approve(doc)
        with self.assertRaises(HTTPException):
            self.w.export(self.p, {"strict": True})
        self.assertTrue(self.w.export(self.p, {"strict": False})["draft"])

    def test_adoption_refuses_stale_generated_srt(self):
        (self.p / "loi_thoai_goc.srt").write_text(SRT)
        self.host.write_json(self.p / "subtitle_report732.json", {"source": [1, 2, "old"], "complete": True})
        with self.assertRaises(HTTPException):
            self.w.adopt(self.p, {"track": "speech"})

    def test_explicit_import_does_not_inherit_previous_failed_ocr(self):
        from subtitle732 import fingerprint
        (self.p / "input.srt").write_text(SRT)
        self.host.write_json(self.p / "subtitle_report732.json", {
            "source": fingerprint(self.host.source), "primary": "screen",
            "complete": False, "approximate_screen_timing": True,
            "tracks": {"speech": {"asr_quality": {"warnings": [{"start": 0, "end": 3}]}}}})
        doc = self.w.adopt(self.p, {"track": "imported", "source_language": "vi", "target_language": "vi"})
        self.assertEqual(doc["provenance"]["kind"], "import")
        self.assertTrue(doc["provenance"]["complete"])
        self.assertFalse(doc["provenance"]["approximate_timing"])
        self.assertFalse(doc["provenance"]["asr"])
        self.assertEqual(doc["qa"]["document_errors"], [])
        self.approve(doc)
        self.assertFalse(self.w.export(self.p, {"strict": True})["draft"])

    def test_explicit_import_uses_saved_languages_without_old_report(self):
        (self.p / "input.srt").write_text(SRT)
        state = self.host.state(self.p)
        state["settings"].update(source_language="vi", target_language="en", dialogue_lang="auto")
        self.host.write_json(self.p / "state.json", state)
        doc = self.w.adopt(self.p, {"track": "imported"})
        self.assertEqual((doc["source_language"], doc["target_language"]), ("vi", "en"))
        self.assertEqual(doc["cues"][0]["text"], "")

    def test_explicit_import_requires_uploaded_input_not_generated_copy(self):
        (self.p / "source_accurate.srt").write_text(SRT)
        with self.assertRaises(HTTPException) as error:
            self.w.adopt(self.p, {"track": "imported"})
        self.assertEqual(error.exception.status_code, 409)

    def test_embedded_adoption_uses_selected_track_language_not_ocr_setting(self):
        from subtitle732 import fingerprint
        (self.p / "source_embedded.srt").write_text(SRT)
        state = self.host.state(self.p)
        state["settings"].update(source_language="auto", subtitle_screen_lang="vi")
        self.host.write_json(self.p / "state.json", state)
        self.host.write_json(self.p / "subtitle_report732.json", {
            "source": fingerprint(self.host.source), "primary": "embedded",
            "complete": True, "tracks": {"embedded": {"language": "ja"}}})
        doc = self.w.adopt(self.p, {"track": "embedded"})
        self.assertEqual(doc["source_language"], "ja")
        self.assertEqual(doc["cues"][0]["text"], "")

    def test_asr_uncertainty_flags_only_intersecting_cues(self):
        doc = self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="vi", provenance={
            "complete": True, "asr": {"warnings": [{"start": 1.4, "end": 2.8, "status": "second_pass_disagreement"}]}})
        self.assertNotIn("asr_uncertain", [i["code"] for i in doc["cues"][0]["issues"]])
        self.assertIn("asr_uncertain", [i["code"] for i in doc["cues"][1]["issues"]])
        self.assertTrue(doc["qa"]["document_warnings"])

    def test_sampled_ocr_timing_is_visible_for_every_cue(self):
        doc = self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="vi", provenance={"complete": True, "approximate_screen_timing": True})
        self.assertTrue(all("approximate_timing" in [i["code"] for i in c["issues"]] for c in doc["cues"]))
        self.assertTrue(doc["qa"]["document_warnings"])

    def test_import_translation_keeps_incomplete_source_and_ocr_warning(self):
        self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="en", provenance={"complete": False, "approximate_screen_timing": True})
        doc = self.w.import_rows(self.p, sw.parse_subtitles(SRT), track="target", provenance={"kind": "import", "complete": True})
        self.assertFalse(doc["provenance"]["complete"])
        self.assertTrue(doc["provenance"]["approximate_screen_timing"])
        self.assertTrue(doc["qa"]["document_warnings"])
        self.approve(doc)
        with self.assertRaises(HTTPException):
            self.w.export(self.p, {"strict": True})


class Translation(Workspace):
    # Inherit only fixtures/helpers; avoid duplicating Workspace tests in counts.
    def english(self):
        rows = sw.parse_subtitles(SRT.replace("Chào bạn!", "Hello!").replace("Tôi là An.", "I am An."))
        return self.w.import_rows(self.p, rows, source_language="en", target_language="vi")

    def test_ollama_keeps_source_time_and_reviewed_rows(self):
        doc = self.english()
        doc["cues"][0].update(text="Chào bạn!", reviewed=True)
        before = self.w.save(self.p, doc)
        response = json.dumps({"translations": [{"id": before["cues"][1]["id"], "text": "Tôi là An."}]})
        with patch("offline736.installed", return_value="local-digest"), patch("offline736.chat", return_value=response) as chat:
            self.w.translate(self.p, {"source_language": "en", "target_language": "vi"}, lambda *a: None, threading.Event())
        after = self.w.public(self.p)
        self.assertTrue(after["cues"][0]["reviewed"])
        self.assertFalse(after["cues"][1]["reviewed"])
        self.assertEqual(after["cues"][1]["source"], "I am An.")
        self.assertEqual(after["cues"][1]["start"], before["cues"][1]["start"])
        self.assertNotIn('"source": "Hello!"', chat.call_args.args[1])

    def test_bad_id_translation_retries_then_keeps_document(self):
        self.english()
        before = (self.p / sw.DOCUMENT).read_bytes()
        response = json.dumps({"translations": [{"id": "wrong", "text": "Chào"}]})
        with patch("offline736.installed", return_value="local-digest"), patch("offline736.chat", return_value=response) as chat:
            with self.assertRaises(HTTPException):
                self.w.translate(self.p, {"source_language": "en"}, lambda *a: None, threading.Event())
        self.assertEqual(chat.call_count, 2)
        self.assertEqual((self.p / sw.DOCUMENT).read_bytes(), before)

    def test_translation_auto_language_requires_explicit_source(self):
        self.english()
        with self.assertRaises(HTTPException):
            self.w.translate(self.p, {"source_language": "auto"}, lambda *a: None, threading.Event())

    def test_missing_local_model_no_cloud_fallback(self):
        self.english()
        with patch("offline736.installed", return_value=None), patch("offline736.chat") as chat:
            with self.assertRaises(HTTPException):
                self.w.translate(self.p, {}, lambda *a: None, threading.Event())
        chat.assert_not_called()

    def test_cancel_after_model_response_does_not_commit(self):
        doc = self.english()
        before = (self.p / sw.DOCUMENT).read_bytes()
        stop = threading.Event()
        def response(*args, **kwargs):
            stop.set()
            return json.dumps({"translations": [{"id": c["id"], "text": "Đã dịch"} for c in doc["cues"]]})
        with patch("offline736.installed", return_value="local-digest"), patch("offline736.chat", side_effect=response):
            with self.assertRaises(RenderCancelledError):
                self.w.translate(self.p, {}, lambda *a: None, stop)
        self.assertEqual((self.p / sw.DOCUMENT).read_bytes(), before)

    def test_same_language_no_model(self):
        self.import_vi()
        with patch("offline736.chat", side_effect=AssertionError("must not load model")):
            self.w.translate(self.p, {"source_language": "vi", "target_language": "vi"}, lambda *a: None, threading.Event())
        self.assertEqual(self.w.public(self.p)["qa"]["unreviewed"], 2)

    def test_m2m100_adapter_order_and_progress(self):
        self.english()
        seen = []
        def translate(rows, source, target, **kw):
            self.assertEqual((source, target), ("en", "vi"))
            kw["cb"](.5, "Half")
            return [{"id": c["id"], "text": "Bản dịch", "warnings": []} for c in rows]
        with patch.dict(sys.modules, {"translation739": SimpleNamespace(translate_rows=translate)}):
            self.w.translate(self.p, {"engine": "m2m100"}, lambda n, m: seen.append(n), threading.Event())
        self.assertIn(.47, seen)
        self.assertFalse(any(c["reviewed"] for c in self.w.public(self.p)["cues"]))

    def test_m2m100_unknown_token_warning_survives_until_review(self):
        self.english()
        warning = "Bộ dịch gặp từ không nhận diện; cần đối chiếu câu nguồn."
        def translate(rows, source, target, **kw):
            return [{"id": c["id"], "text": "Bản dịch", "warnings": [warning] if i == 0 else []}
                    for i, c in enumerate(rows)]
        with patch.dict(sys.modules, {"translation739": SimpleNamespace(translate_rows=translate)}):
            self.w.translate(self.p, {"engine": "m2m100"}, lambda *a: None, threading.Event())
        doc = self.w.public(self.p)
        issues = [issue for issue in doc["cues"][0]["issues"] if issue["code"] == "translation_uncertain"]
        self.assertEqual([issue["message"] for issue in issues], [warning])
        self.assertNotIn("translation_uncertain", [issue["code"] for issue in doc["cues"][1]["issues"]])
        self.approve(doc)
        reviewed = self.w.public(self.p)
        self.assertNotIn("translation_uncertain", [issue["code"] for issue in reviewed["cues"][0]["issues"]])
        self.assertTrue(reviewed["provenance"]["translation"]["warnings"])

    def test_reordered_translation_is_rejected(self):
        expected = [{"id": "one"}, {"id": "two"}]
        with self.assertRaises(HTTPException):
            sw.validate_translations([{"id": "two", "text": "Hai"}, {"id": "one", "text": "Một"}], expected)

    def test_new_glossary_cannot_silently_keep_old_review_flags(self):
        doc = self.english()
        doc["cues"][0].update(text="Chào bạn!", reviewed=True)
        self.w.save(self.p, doc)
        with self.assertRaises(HTTPException) as exc:
            self.w.translate(self.p, {"glossary": "An = Ân"}, lambda *a: None, threading.Event())
        self.assertEqual(exc.exception.status_code, 409)
        self.assertTrue(self.w.public(self.p)["cues"][0]["reviewed"])


# unittest discovers inherited methods too. Attach fixture helpers explicitly so
# the reported count contains each distinct contract once.
for _name in list(Workspace.__dict__):
    if _name.startswith("test_"):
        setattr(Translation, _name, None)


class Routes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.host = FakeHost(Path(self.temp.name))
        self.app = FastAPI()
        sw.register(self.app, self.host)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.url = f"/api/workbench/{self.host.pid}/subtitles"

    def test_multipart_import_get_edit_export(self):
        r = self.client.post(self.url + "/import?source_language=vi", files={"file": ("sample.srt", SRT.encode(), "application/x-subrip")})
        self.assertEqual(r.status_code, 200, r.text)
        doc = self.client.get(self.url).json()
        for cue in doc["cues"]:
            cue["reviewed"] = True
        r = self.client.post(self.url, json=doc)
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(self.url + "/export", json={"strict": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["files"][0]["name"], "phu_de_739.srt")

    def test_http409_for_stale_revision(self):
        self.client.post(self.url + "/import?source_language=vi", files={"file": ("sample.srt", SRT.encode())})
        doc = self.client.get(self.url).json()
        doc["revision"] = 0
        self.assertEqual(self.client.post(self.url, json=doc).status_code, 409)

    def test_http422_for_import_mismatch(self):
        self.client.post(self.url + "/import?source_language=en", files={"file": ("sample.srt", SRT.encode())})
        mismatch = SRT.replace("00:00:00,200", "00:00:00,500")
        r = self.client.post(self.url + "/import?track=target", files={"file": ("target.srt", mismatch.encode())})
        self.assertEqual(r.status_code, 422)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/ffprobe required")
class RealRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root_temp = tempfile.TemporaryDirectory()
        cls.fixture = Path(cls.root_temp.name) / "source.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=12:d=3",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3",
            "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000:duration=3",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-threads", "1",
            "-c:a", "aac", "-metadata:s:a:0", "language=jpn", "-metadata:s:a:1", "language=vie", str(cls.fixture)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.root_temp.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.host = FakeHost(Path(self.temp.name), self.fixture)
        self.p = self.host.p
        self.w = sw.Workbench(self.host)
        doc = self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="vi", target_language="vi")
        for cue in doc["cues"]:
            cue["reviewed"] = True
        self.w.save(self.p, doc)

    def render(self, mode, **body):
        return self.w.render(self.p, {"mode": mode, "strict": True, **body}, lambda *a: None, threading.Event())

    @staticmethod
    def video_hashes(path):
        result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-f", "framemd5", "-"], capture_output=True, check=True, text=True)
        return [x.rsplit(",", 1)[-1].strip() for x in result.stdout.splitlines() if not x.startswith("#")]

    def test_soft_preserves_decoded_video_and_two_audio_tracks(self):
        result = self.render("soft")
        target = self.p / result["files"][0]["name"]
        self.assertEqual(self.video_hashes(self.host.source), self.video_hashes(target))
        streams = sw.probe(target)["streams"]
        self.assertEqual(len([x for x in streams if x["codec_type"] == "audio"]), 2)
        self.assertEqual(len([x for x in streams if x["codec_type"] == "subtitle"]), 1)
        self.assertEqual(result["video_mode"], "stream_copy")
        recovered = subprocess.run(["ffmpeg", "-v", "error", "-i", str(target), "-map", "0:s:0", "-f", "srt", "-"], capture_output=True, check=True, text=True).stdout
        self.assertIn("Chào bạn!", recovered)

    def test_burn_keeps_size_frames_audio_and_draws_text(self):
        result = self.render("burn")
        target = self.p / result["files"][0]["name"]
        self.assertEqual(target.suffix, ".mp4")
        self.assertEqual(len(self.video_hashes(target)), len(self.video_hashes(self.host.source)))
        info = sw.probe(target)
        video = next(x for x in info["streams"] if x["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (320, 180))
        self.assertEqual(video["avg_frame_rate"], "12/1")
        self.assertEqual(len([x for x in info["streams"] if x["codec_type"] == "audio"]), 2)
        pixels = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.7", "-i", str(target), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        whites = sum(min(pixels[i:i+3]) > 180 for i in range(0, len(pixels), 3))
        self.assertGreater(whites, 5, "burned-in white caption should be visible on blue video")

    def test_cancel_preserves_previous_output(self):
        target = self.p / "vietsub_soft_739.mkv"
        target.write_bytes(b"previous output")
        stop = threading.Event()
        stop.set()
        with self.assertRaises(RenderCancelledError):
            self.w.render(self.p, {"mode": "soft"}, lambda *a: None, stop)
        self.assertEqual(target.read_bytes(), b"previous output")

    def test_failed_full_qa_preserves_previous_output(self):
        target = self.p / "vietsub_soft_739.mkv"
        target.write_bytes(b"previous output")
        with patch.object(sw, "verify_render", side_effect=HTTPException(422, "bad output")):
            with self.assertRaises(HTTPException):
                self.render("soft")
        self.assertEqual(target.read_bytes(), b"previous output")
        self.assertEqual(list(self.p.glob("_subtitle_export739_*")), [])

    def test_soft_converts_existing_mov_text_subtitle_without_losing_it(self):
        sub = self.p / "old.srt"
        sub.write_text(SRT)
        rebuilt = self.p / "with_sub.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(self.host.source), "-i", str(sub),
            "-map", "0", "-map", "1:0", "-c", "copy", "-c:s", "mov_text", str(rebuilt)], check=True)
        rebuilt.replace(self.host.source)
        doc = self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="vi")
        for cue in doc["cues"]:
            cue["reviewed"] = True
        self.w.save(self.p, doc)
        result = self.render("soft")
        streams = sw.probe(self.p / result["files"][0]["name"])["streams"]
        self.assertEqual(len([x for x in streams if x["codec_type"] == "subtitle"]), 2)

    def test_non_mp4_audio_burn_uses_mkv_without_lossy_recode(self):
        original = self.p / "flac.mkv"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(self.host.source), "-map", "0", "-c:v", "copy", "-c:a", "flac", str(original)], check=True)
        state = self.host.state(self.p)
        state["original"] = original.name
        self.host.write_json(self.p / "state.json", state)
        doc = self.w.import_rows(self.p, sw.parse_subtitles(SRT), source_language="vi")
        for cue in doc["cues"]:
            cue["reviewed"] = True
        self.w.save(self.p, doc)
        result = self.render("burn")
        self.assertTrue(result["files"][0]["name"].endswith(".mkv"))
        codecs = [x["codec_name"] for x in sw.probe(self.p / result["files"][0]["name"])["streams"] if x["codec_type"] == "audio"]
        self.assertEqual(codecs, ["flac", "flac"])


if __name__ == "__main__":
    unittest.main()
