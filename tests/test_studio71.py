"""Regression checks for scene 11, dynamic Gemini Auto and live job timing."""

from importlib.util import find_spec
import unittest
from pathlib import Path
import json
import threading
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

import config
from config import ReviewConfig, LLMConfig
import script_generator as sg
from source_context import validate_rows
from studio_scene_ids import bind_scene, writer_contract
from studio_eta import JobClock
import studio_models as models
import studio_server as server
import studio_quota as quota


def scene(i):
    return dict(
        clip_index=i, playback_duration_sec=5, dialogue_context=f"[1.00–4.00s] Lan tìm thấy chìa khóa số {i}."
    )


def segment(i):
    return dict(clip_indices=[i], narration_text=f"Lan nhặt được chìa khóa mang số {i}.", evidence_id="D1")


class Scenes(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.cfg = ReviewConfig(
            input_video=self.path / "x.mp4",
            output_dir=self.path,
            grounded=True,
            llm=LLMConfig(provider="gemini", api_key="test-71", model="auto"),
        )
        self.opts = dict(grounded=True, ai_rpm=0, retries=0)

    def test_id_shapes_are_exact(self):
        for value in (
            11,
            "11",
            "[11]",
            11.0,
            "11.00",
            ["11"],
            [11.0],
            "Cảnh 11",
            ["clip_11"],
            [[11]],
            {"clip_index": "11"},
        ):
            with self.subTest(value=value):
                row = dict(segment(11), clip_indices=value)
                bind_scene(row, [scene(11)], True)
                self.assertEqual(row["clip_indices"], [11])
                self.assertIs(type(row["clip_indices"][0]), int)
                validate_rows([row], [scene(11)])

    def test_no_guessing_wrong_or_fractional_ids(self):
        for value in (
            True,
            False,
            11.2,
            "11-13",
            "Cảnh 11 và 13",
            "dòng 12345",
            [11, 11],
            1,
            12,
            {"id": 11, "time": 9},
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bind_scene(dict(segment(11), clip_indices=value), [scene(11)], True)
        with self.assertRaises(ValueError):
            bind_scene(dict(segment(11), clip_index=12), [scene(11), scene(12)], True)

    def test_unique_proof_or_single_local_reference(self):
        r = dict(segment(11), clip_indices=None, evidence="chìa khóa số 11")
        bind_scene(r, [scene(10), scene(11)], True)
        self.assertEqual(r["clip_indices"], [11])
        r = dict(narration_text="Lan nhặt chìa khóa.", evidence_id="D1")
        with self.assertRaises(ValueError):
            bind_scene(r, [scene(10), scene(11)], True)
        bind_scene(r, [scene(11)], True)
        self.assertEqual(r["clip_indices"], [11])
        with self.assertRaises(ValueError):
            bind_scene(dict(evidence="Lan tìm thấy"), [scene(10), scene(11)], True)
        with self.assertRaises(ValueError):
            bind_scene(dict(evidence_id="V9"), [scene(11)], True)

    def test_repair_for_lone_11_then_reuse(self):
        calls = []

        def reply(cfg, prompt, query):
            calls.append(json.loads(query))
            if len(calls) == 1:
                return {"segments": [segment(1)]}
            return {"segments": [dict(segment(11), clip_indices="[11]")]}

        data = dict(available_clips=[scene(11)])
        with quota.session(self.opts, self.path), patch("script_generator._send_json", side_effect=reply):
            rows = sg._write_blocks(self.cfg, "", data, 24, None)
        self.assertIn("cảnh 11", calls[-1]["repair"])
        self.assertEqual(rows[0]["clip_indices"], [11])
        self.assertEqual(len(calls), 2)
        with (
            quota.session(dict(self.opts, resume=True), self.path),
            patch("script_generator._send_json", side_effect=AssertionError),
        ):
            self.assertEqual(sg._write_blocks(self.cfg, "", data, 24, None), rows)

    def test_locked_repair_can_omit_indices_only_with_evidence(self):
        good = {"narration_text": "Lan tìm chìa khóa số 11.", "evidence_id": "D1"}

        def send(cfg, prompt, body):
            request = json.loads(body)
            if not request.get("repair"):
                return {"segments": [dict(good, clip_indices="id??")]}
            rule, schema = writer_contract(body)
            self.assertIn("cảnh 11", rule)
            self.assertNotIn("clip_indices", schema["properties"]["segments"]["items"]["properties"])
            return {"segments": [good]}

        with quota.session(self.opts, self.path), patch("script_generator._send_json", side_effect=send):
            out = sg._write_blocks(self.cfg, "", dict(available_clips=[scene(11)]), 20, None)
        self.assertEqual(out[0]["clip_indices"], [11])
        self.assertIn("khóa số 11", out[0]["evidence"])

    def test_93_scene_resume_at_11(self):
        data = dict(available_clips=[scene(i) for i in range(1, 94)])
        asked = []

        def reply(cfg, prompt, query):
            ids = [item["clip_index"] for item in json.loads(query)["available_clips"]]
            asked.append(ids)
            if 11 in ids:
                if len(ids) > 1:
                    raise TimeoutError("timeout")
                if not resumed:
                    raise ConnectionError()
                return {"segments": [dict(segment(11), clip_indices=11)]}
            return {"segments": [segment(i) for i in ids]}

        resumed = False
        with (
            quota.session(self.opts, self.path),
            patch("script_generator._send_json", side_effect=reply),
            self.assertRaises(quota.ScriptPause),
        ):
            sg._write_blocks(self.cfg, "", data, 1500, None)
        asked.clear()
        resumed = True
        with (
            quota.session(dict(self.opts, resume=True), self.path) as j,
            patch("script_generator._send_json", side_effect=reply),
        ):
            rows = sg._write_blocks(self.cfg, "", data, 1500, None)
        self.assertGreater(j.hits, 0)
        self.assertEqual(asked[0], [11])
        self.assertEqual([r["clip_indices"] for r in rows], [[i] for i in range(1, 94)])
        self.assertTrue(all(min(b) >= 11 for b in asked))

    def test_resume_gemini_to_auto_exact_project_only(self):
        old = ["gemini","base","gemini-3.5-flash-lite",0.25,"prompt","movie1"]
        auto = [*old[:2],"auto",*old[3:]]
        with quota.session(self.opts,self.path):
            quota.cache("ai",old,lambda:{"proof":"Lan"})
            quota.cache("frame6",[[42,7,"x.mp4","vi","gemini","base","gemini-3.8-flash","v"],11],lambda:"frame")
        with quota.session(dict(self.opts,resume=True),self.path) as job:
            job.prior_models=(old[2],"gemini-3.8-flash")
            self.assertEqual(quota.cache("ai",auto,lambda:None),{"proof":"Lan"})
            self.assertEqual(quota.cache("frame6",[[42,7,"x.mp4","vi","gemini","base","auto","v"],11],lambda:None),"frame")
            self.assertIsNone(quota.cache("ai",[*auto[:-1],"movie2"],lambda:None))
            self.assertEqual(job.hits,2)

    @unittest.skipUnless(find_spec("google.genai"), "Cần SDK google-genai thật để kiểm thử schema/kết nối giả lập")
    def test_schema_only_for_writing(self):
        from google.genai import types

        rule, schema = writer_contract(
            json.dumps(dict(previous_text="", available_clips=[dict(scene(11), evidence_ids=["D1"])]))
        )
        self.assertIn("[11]", rule)
        typed = types.Schema.model_validate(schema)
        seg = typed.properties["segments"].items
        self.assertIn("clip_indices", seg.required)
        self.assertEqual(seg.properties["clip_indices"].max_items, 1)
        self.assertEqual(seg.properties["clip_indices"].items.type.value, "INTEGER")
        self.assertIsNone(writer_contract('{"studio":482}')[1])

    @unittest.skipUnless(find_spec("google.genai"), "Cần SDK google-genai thật để kiểm thử schema/kết nối giả lập")
    def test_schema_unsupported_retries_only_on_schema_error(self):
        cfg = self.cfg.llm.model_copy(update=dict(model="gemini-3.5-flash-lite"))
        body = json.dumps(dict(previous_text="", available_clips=[scene(11)]))
        ok = Mock(text='{"segments":[]}')
        with (
            patch("google.genai.Client"),
            patch(
                "script_generator.gemini_generate_with_fallback",
                side_effect=[RuntimeError("400 unsupported response_schema"), ok],
            ) as gen,
        ):
            sg._send_json(cfg, "write", body)
            self.assertTrue(gen.call_args_list[0].args[-1].response_schema)
            self.assertIsNone(gen.call_args_list[1].args[-1].response_schema)
        with (
            patch("google.genai.Client"),
            patch("script_generator.gemini_generate_with_fallback", side_effect=RuntimeError("429")) as gen,
            self.assertRaises(RuntimeError),
        ):
            sg._send_json(cfg, "write", body)
        self.assertEqual(gen.call_count, 1)


class Models(TestCase):
    def setUp(self):
        for obj, field in (
            (config, "_DISCOVER_CACHE"),
            (config, "_DEAD_MODELS"),
            (quota, "_cooling"),
            (quota, "_next"),
        ):
            patcher = patch.object(obj, field, {})
            patcher.start()
            self.addCleanup(patcher.stop)
        self.key = "AIza" + "a" * 24
        self.key2 = "AQ." + "b" * 24

    def page(self, names, token=None):
        r = Mock()
        r.json.return_value = {
            "models": [
                {"name": "models/" + name, "supportedGenerationMethods": ["generateContent"]} for name in names
            ]
            + [{"name": "models/gemini-8", "supportedGenerationMethods": ["embedContent"]}],
            "nextPageToken": token,
        }
        return r

    def test_version_numeric_and_filter(self):
        with patch(
            "requests.get",
            side_effect=[
                self.page(["gemini-3.8-flash", "gemini-4-live", "gemini-4-tts", "gemini-4-image"], "p2"),
                self.page(["gemini-3.10-flash", "gemini-4-neon", "gemini-4-carbon", "gemini-2.0-flash"]),
            ],
        ) as req:
            ids = config.discover_gemini_models(self.key)
            self.assertEqual(ids, ["gemini-4-neon", "gemini-4-carbon", "gemini-3.10-flash", "gemini-3.8-flash"])
            self.assertEqual(ids, config.discover_gemini_models(self.key))
            self.assertEqual(req.call_count, 2)
            self.assertEqual(req.call_args.kwargs["params"]["pageToken"], "p2")

    def test_keys_separate_and_force_refresh(self):
        keys = self.key + "," + self.key2
        with patch(
            "requests.get",
            side_effect=[
                self.page(["gemini-3-flash"]),
                self.page(["gemini-3.5-flash"]),
                self.page(["gemini-3.6-flash"]),
                self.page(["gemini-3.5-flash"]),
            ],
        ) as req:
            res = models.discover(dict(writer="gemini", writer_key=keys), "model")
            self.assertEqual([x[0] for x in res["items"]], ["auto", "gemini-3.5-flash", "gemini-3-flash"])
            self.assertEqual(
                config.gemini_pairs("auto", [self.key, self.key2])[0], ("gemini-3.5-flash", self.key2)
            )
            models.discover(dict(writer="gemini", writer_key=keys), "model")
            self.assertEqual(config.gemini_pairs("auto", [self.key, self.key2])[0], ("gemini-3.6-flash", self.key))
            self.assertEqual(
                [c.kwargs["headers"]["x-goog-api-key"] for c in req.call_args_list], [self.key, self.key2] * 2
            )

    def test_auto_keeps_success_after_other_model_cooldown_expires(self):
        cfg = LLMConfig(provider="gemini", model="auto", api_key=self.key)
        clock = [1000]
        seen = []

        def call():
            seen.append(quota.current_model())
            if len(seen) == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED requests per minute")
            return "ok"

        with (
            patch("requests.get", return_value=self.page(["gemini-3.5-flash", "gemini-4-hydrogen"])),
            patch("time.monotonic", side_effect=lambda: clock[0]),
            quota.session(dict(ai_rpm=0, retries=0)),
        ):
            quota.ai_call(cfg, "Kịch bản", call)
            quota.ai_call(cfg, "Kịch bản", call)
            clock[0] += 60
            quota.ai_call(cfg, "Kịch bản", call)
        self.assertEqual(
            seen, ["gemini-4-hydrogen", "gemini-3.5-flash", "gemini-3.5-flash", "gemini-3.5-flash"]
        )


class Timing(TestCase):
    def setUp(self):
        self.t = 0
        self.c = JobClock(
            "script", dict(vision=False, ai_audit=False), dict(seconds=1116, subs="input.srt"), lambda: self.t
        )

    def test_poll_moves_when_no_more_messages(self):
        self.c.units("write", 0, 93, span=7)
        j = dict(rows=[dict(_clock=self.c)], stop=threading.Event())
        a = server.result(j)["rows"][0]
        self.t = 3
        b = server.result(j)["rows"][0]
        self.assertEqual(b["elapsed_sec"], 3)
        self.assertEqual(a["eta_sec"] - b["eta_sec"], 3)
        self.assertNotIn("_clock", b)
        json.dumps(server.result(j))
        self.t = 10
        self.c.units("write", 7, 93)
        measured = self.c.snapshot()
        self.assertEqual(measured["eta_state"], "measured")
        self.assertEqual(measured["eta_sec"], 123)

    def test_cached_prefix_does_not_distort_rate(self):
        self.c.units("write", 0, 93)
        self.t = 1
        self.c.units("write", 10, 93, cached=True)
        self.t = 5
        self.c.units("write", 11, 93)
        self.assertEqual(self.c.snapshot()["eta_sec"], 328)
        self.t += 2
        self.c.units("write", 11, 93, span=1)
        self.assertEqual(self.c.snapshot()["eta_sec"], 326)

    def test_explicit_wait_and_overrun(self):
        self.c.units("write", 0, 93)
        self.c.waiting(25)
        self.t = 12
        self.assertEqual(self.c.snapshot()["wait_sec"], 13)
        self.assertEqual(self.c.snapshot()["eta_state"], "waiting")
        self.t = 42
        self.assertEqual(self.c.snapshot()["eta_state"], "overdue")
        self.c.units("write", 7, 93)
        self.assertEqual(self.c.snapshot()["eta_state"], "measured")
        self.assertEqual(self.c.snapshot()["unit_done"], 7)
