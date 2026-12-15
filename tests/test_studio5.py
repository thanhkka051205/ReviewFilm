"""Network-free regressions for the source, model, recovery and speech paths."""

import json, os, threading, unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient

from test_auto_studio import fixture, tone, FF
import edge_batch, source_context, studio_quota as quota, studio_server as server, studio_models
from script_generator import parse_srt_file, load_source_dialogue


class Checks(unittest.TestCase):
    @unittest.skipUnless(find_spec("google.genai"), "Cần SDK google-genai thật để kiểm thử schema/kết nối giả lập")
    def test_gemini_vision_independent_from_screenplay(self):
        for color, ok in (("RED", True), ("xanh", False), ("UNKNOWN", False)):
            with self.subTest(color=color), patch("google.genai.Client") as make:
                gen = make.return_value.models.generate_content
                gen.side_effect = [
                    SimpleNamespace(text='{"studio":482}'),
                    SimpleNamespace(text=json.dumps({"descriptions": {"1": color}})),
                ]
                result = studio_models.check_writer(
                    dict(
                        writer="gemini",
                        model_policy="manual",
                        model="gemini-3.5-flash-lite",
                        writer_key="test",
                        vision_model="gemini-3.6-flash",
                        vision=True,
                    )
                )
                self.assertEqual(not result.get("partial"), ok)
                call = gen.call_args.kwargs
                self.assertEqual(call["model"], "gemini-3.6-flash")
                self.assertIn("dominant color", call["contents"][0])
                self.assertNotRegex(call["contents"][0].lower(), r"\bred\b|dialogue|scene")
                self.assertTrue(call["contents"][-1].inline_data.data.startswith(b"\xff\xd8"))

    def test_only_public_articles(self):
        with patch("socket.getaddrinfo", return_value=[(None, None, None, "", ("127.0.0.1", 443))]):
            for u in ("http://example.org", "https://a:b@example.org", "https://example.org/abc"):
                with self.assertRaises(ValueError):
                    source_context.address(u)
        with patch("socket.getaddrinfo", return_value=[(None, None, None, "", ("93.184.216.34", 443))]):
            self.assertEqual(source_context.address("https://example.org/tập 1#xx")[2], "/t%E1%BA%ADp%201")
        parser = source_context.Article()
        parser.feed("<nav>chọn</nav><article>An chạy ra cửa.</article><script>test</script>")
        self.assertEqual(parser.body, ["An chạy ra cửa."])

    def test_no_borrowed_evidence(self):
        clips = [
            dict(
                clip_index=1,
                dialogue_context="[2.00–5.00s] Đứng lại! | [5.00–7.00s] 你是谁？",
                visual_description="1.200s Cửa khép. 6.100s Một người quay lưng.",
            ),
            dict(clip_index=2, visual_description="Lan lên tàu."),
        ]
        for quote in ["Lan lên tàu", "lại 5 00", "2.00–5.00s", "cửa", ""]:
            with self.assertRaises(ValueError):
                source_context.validate_rows(
                    [dict(clip_indices=[1], evidence=quote, narration_text="An gọi lớn.")], clips
                )
        source_context.validate_rows(
            [dict(clip_indices=[1], evidence="你是谁", narration_text="Có tiếng hỏi danh tính.")], clips
        )
        self.assertAlmostEqual(source_context.evidence_anchor(clips[0], "Đứng lại", 4, 8), 4.5)
        self.assertAlmostEqual(source_context.evidence_anchor(clips[0], "Một người quay lưng", 4, 8), 6.1)

    def test_edge_boundaries(self):
        events = [
            dict(text=w, offset=i * 3_000_000, duration=2_000_000) for i, w in enumerate(["Mở", "cửa", "Ai", "đó"])
        ]
        lines = ["Mở cửa!", "Ai đó?"]
        parts = edge_batch.partition(lines, events, tone(1.3))
        self.assertEqual([cues[0]["text"] for _, cues in parts], lines)
        for audio, cues in parts:
            self.assertTrue(0 <= cues[0]["start_offset"] < cues[0]["end_offset"] <= len(audio) / 24000)
        for broken in [events[:-1], list(reversed(events)), [dict(events[0], text="Đóng")] + events[1:]]:
            with self.assertRaises(edge_batch.AmbiguousBoundary):
                edge_batch.partition(lines, broken, tone(1.3))
        self.assertEqual([len(b) for b in edge_batch.batches(list(enumerate(lines * 4)))], [4, 4])

    def test_quota_does_not_reattempt_zero(self):
        call = Mock(side_effect=RuntimeError("429 RESOURCE_EXHAUSTED limit: 0"))
        with TemporaryDirectory() as t, quota.session({"retries": 4}, Path(t)):
            for _ in range(2):
                with self.assertRaises(quota.QuotaStop) as ctx:
                    quota.controlled(call, stage="Giọng đọc", service="test", model="test", key="test-key")
                self.assertEqual(ctx.exception.reason, "zero")
                self.assertNotIn("test-key", str(ctx.exception))
            self.assertEqual(call.call_count, 1)

    def test_srt_vietnamese_windows(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "Tập 3.srt"
            text = (
                "1\r\n0:00:01,5 --> 0:00:02.00\r\nAn đẩy cửa.\r\n2\r\n00:00:02,120 --> 00:00:03,100\r\nAi đó?\r\n"
            )
            for enc in ("utf-8-sig", "utf-16"):
                p.write_bytes(text.encode(enc))
                result = parse_srt_file(p)
                self.assertEqual([x["text"] for x in result], ["An đẩy cửa.", "Ai đó?"])
                self.assertEqual(result[0]["start"], 1.5)
            p.write_bytes(b"\x88\x89")
            with self.assertRaises(ValueError):
                parse_srt_file(p)

    def test_public_config(self):
        with patch.dict(
            os.environ,
            LLM_PROVIDER="gemini",
            LLM_MODEL="gemini-3.5-flash-lite",
            LLM_VISION_MODEL="models/gemini-3.8-flash",
            GEMINI_API_KEY="private-key",
        ):
            d = server.defaults()
            self.assertEqual((d["model_policy"], d["model"], d["vision_model"]), ("latest", "auto", ""))
            self.assertNotIn("private-key", str(d))


@unittest.skipUnless(FF, "requires FFmpeg")
class Grounded(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        p = patch.object(server, "ROOT", root)
        p.start()
        self.addCleanup(p.stop)
        self.client = TestClient(server.app, base_url="http://127.0.0.1", headers={"x-studio": "4"})
        self.addCleanup(self.client.close)
        src = root / "test.mp4"
        fixture(src)
        self.pid = self.client.post("/api/video", files={"file": ("Bản thử.mp4", src.read_bytes())}).json()["id"]
        self.p = server.folder(self.pid)
        self.s = dict(
            writer="gemini",
            writer_key="test",
            voice_provider="edge_tts",
            vision=True,
            grounded=True,
            story_url="https://example.org/film",
            story_context="An là người trực ca.",
            crop="off",
            resize=360,
            ai_rpm=0,
            volume=100,
        )

    def upload(self, srt):
        res = self.client.post("/api/srt/" + self.pid, files={"file": ("test.srt", srt.encode())})
        self.assertEqual(res.status_code, 200, res.text)

    def run_job(self, opts, action="auto", group="test"):
        job = dict(
            group=group, action=action, ids=[self.pid], series=False, stop=threading.Event(), rows=[{}], done=False
        )
        server.work(job, opts)
        return job["rows"][0]

    def test_skip_old_review_without_srt(self):
        with patch("script_generator.transcribe_video_whisper", side_effect=AssertionError):
            row = self.run_job(dict(self.s, source_audio="dubbed", story_url="", vision=False), "script")
        self.assertFalse(row["ok"])
        self.assertIn("Nguồn đã lồng tiếng", row["message"])

    def test_mismatched_srt(self):
        wrong = "1\n00:01:02,000 --> 00:01:03,000\nSai giờ.\n"
        good = "1\n00:00:01,000 --> 00:00:02,000\nAn mở cửa.\n"
        self.upload(good)
        before = (self.p / "input.srt").read_bytes()
        res = self.client.post("/api/srt/" + self.pid, files={"file": ("wrong.srt", wrong.encode())})
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual((self.p / "input.srt").read_bytes(), before)
        # Also protect against a mismatched SRT saved by a legacy build.
        (self.p / "input.srt").write_text(wrong, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SRT"):
            load_source_dialogue(server.config(self.p, self.s))

    def test_source_to_speech(self):
        self.upload(
            "1\n00:00:06,000 --> 00:00:07,900\nAn mở cửa.\n\n2\n00:00:09,000 --> 00:00:12,000\nLan đứng yên.\n"
        )

        def vision(cfg, batch, lang, lines):
            self.assertEqual(len(batch), 2)
            self.assertTrue(all(len(paths) == 3 for _, paths in batch))
            self.assertNotIn("Lan", str(lines[1]))
            self.assertIn("Lan", str(lines[2]))
            return {1: "6.4s An kéo cánh cửa.", 2: "[CONFLICT] SUB Lan chạy đi."}

        prompts = []

        def writer(cfg, system, prompt):
            q = json.loads(prompt)
            prompts.append(q)
            self.assertIn("trực ca", q["reference_only"])
            self.assertIn("sân ga", q["reference_only"])
            self.assertEqual([i["clip_index"] for i in q["available_clips"]], [1])
            self.assertNotIn("Lan", q["available_clips"][0]["dialogue_context"])
            return dict(
                segments=[
                    dict(
                        clip_indices=[1],
                        narration_text="An mở cửa.",
                        evidence="An mở cửa" if q.get("repair") else "sân ga",
                    )
                ]
            )

        with (
            patch("script_generator.transcribe_video_whisper", side_effect=AssertionError),
            patch("source_context.article", return_value="Bên sân ga."),
            patch("vision_analyzer._describe_batch_gemini", side_effect=vision),
            patch("script_generator._send_json", side_effect=writer),
            patch(
                "review_timeline._call_llm_json",
                return_value={"matches": [dict(id=1, clip_id=1, start=0.01, reason="Mở cửa")]},
            ),
            patch("tts_omnivoice._synth_edge_tts_wav", return_value=(tone(1.7), 1.7)),
        ):
            row = self.run_job(self.s)
        self.assertTrue(row.get("ok"), row)
        self.assertEqual(len(prompts), 2)
        self.assertIn("xung đột", row["message"])
        info = server.project(self.p)
        self.assertEqual(info["source_kind"], "SRT đính kèm")
        c = info["cuts"][0]
        self.assertEqual(c["proof"], "An mở cửa")
        self.assertTrue(c["source_in"] <= 6.95 <= c["source_out"], c)
        self.assertEqual(parse_srt_file(self.p / row["data"]["srt"])[0]["text"], "An mở cửa.")
        self.assertEqual(server.config(self.p, self.s).video.orig_audio_volume, 0)
        self.upload("1\n00:00:02,000 --> 00:00:03,000\nLời mới.\n")
        self.assertIn("thay SRT", self.run_job(self.s, "export")["message"])

    def test_edge_interrupt_resume(self):
        opts = dict(self.s, writer="manual", manual="Một tiếng chuông vang lên.\nAn mở cửa.\nLan bước ra.")
        with patch("edge_batch.synthesize", side_effect=RuntimeError("Edge mất kết nối.")):
            row = self.run_job(opts)
        self.assertTrue(row.get("recoverable"), row)
        self.assertTrue(server.state(self.p)["recovery"]["audio"])
        with (
            patch("studio_server.new_script", side_effect=AssertionError("must reuse script")),
            patch(
                "edge_batch.synthesize",
                side_effect=lambda lines, *a: [
                    (tone(1.4), [dict(text=x, start_offset=0, end_offset=1.3)]) for x in lines
                ],
            ) as syn,
        ):
            row = self.run_job(dict(opts, resume=True))
        self.assertTrue(row.get("ok"), row)
        self.assertEqual(syn.call_count, 1)
        self.assertFalse(server.state(self.p)["recovery"])
