"""Model failures and recovery. All network services are replaced with deterministic responses."""

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_studio5 as v5
from test_auto_studio import FF, tone
from config import LLMConfig, RenderCancelledError, ReviewConfig
from board_import import read_board
from scene_extractor import HighlightClip
from script_generator import _write_blocks, parse_srt_file
from source_context import validate_rows
import studio_server as server
import studio_quota as quota
import vision_analyzer as vision


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source.mp4"
        self.source.touch()
        self.llm = LLMConfig(provider="gemini", model="mock6", api_key="local-test", enable_vision=True)
        self.clips = [HighlightClip(i, i * 3, i * 3 + 3, 1.0) for i in range(1, 5)]
        self.opts = {"grounded": True, "ai_rpm": 0, "retries": 0}

    def run_vision(self, **kwargs):
        return vision.analyze_clips_with_vision(
            self.source, self.clips, self.llm, self.root, require_all=True, **kwargs
        )

    def test_partial_only_retry_missing_timeouts_and_cache(self):
        seen = []

        def read(cfg, pairs, lang):
            ids = [k for k, _ in pairs]
            seen.append(ids)
            if len(seen) == 1:
                raise TimeoutError("deadline exceeded")
            return {k: "An kéo cửa." for k in ids}

        with (
            patch.object(vision, "extract_clip_keyframes", return_value=[Path("1.jpg")] * 3) as decode,
            patch.object(vision, "_describe_batch_gemini", side_effect=read),
            quota.session(self.opts, self.root) as job,
        ):
            self.assertEqual(len(self.run_vision()), 4)
            self.assertEqual(seen, [[1, 2, 3, 4], [1, 2], [3, 4]])
            self.assertEqual(self.run_vision()[1], "An kéo cửa.")
            self.assertEqual(job.hits, 4)
            self.assertEqual(decode.call_count, 4)
            self.clips[1] = HighlightClip(2, 6.2, 9, 1.0)
            self.run_vision()
            self.assertEqual(seen[-1], [2])

    def test_visual_mapping_never_by_position(self):
        batch = [(4, [Path("f_2.200s.jpg")]), (7, [Path("f_4.200s.jpg")])]
        parse = vision._extract_descriptions
        self.assertEqual(
            parse(
                {
                    "scenes": [
                        {"id": "C07", "visual": "An cười."},
                        {"clip_id": 4, "observations": [{"description": "Lan bước ra."}]},
                    ]
                },
                batch,
            ),
            {7: "An cười.", 4: "Lan bước ra."},
        )
        self.assertEqual(parse({"descriptions": {"4.2s": "Lan đi."}}, batch), {7: "4.2s Lan đi."})
        self.assertEqual(parse([{"visual": "Không có mã."}, {"clip_id": 22, "text": "Bị lẫn."}], batch), {})
        self.assertEqual(parse({"4.2s": "Mơ hồ."}, batch + [(9, [Path("b_4.2s.jpg")])]), {})

    def test_auth_cancel_not_swallowed(self):
        for exc in [RenderCancelledError("Dừng"), RuntimeError("401 invalid api key")]:
            with (
                patch.object(vision, "extract_clip_keyframes", return_value=[Path("a")]),
                patch.object(vision, "_describe_batch_gemini", side_effect=exc) as mock,
                quota.session(self.opts, self.root),
                self.assertRaises(type(exc)),
            ):
                self.run_vision()
            self.assertEqual(mock.call_count, 1)

    def test_writer_split_then_reuse_and_keep_continuity(self):
        cfg = ReviewConfig(input_video=self.source, output_dir=self.root, grounded=True, llm=self.llm)
        data = {
            "available_clips": [
                dict(clip_index=i, playback_duration_sec=4, dialogue_context="[1.00–2.00s] An mở cửa.")
                for i in range(1, 5)
            ]
        }
        seen = []

        def send(cfg, system, query):
            payload = json.loads(query)
            ids = [c["clip_index"] for c in payload["available_clips"]]
            seen.append(ids)
            if len(ids) > 2:
                raise TimeoutError("deadline")
            if ids[0] == 3:
                self.assertIn("An mở cửa", payload["previous_text"])
            return {"segments": [dict(clip_index=k, narration_text="An mở cửa.", evidence_id="D1") for k in ids]}

        with patch("script_generator._send_json", side_effect=send), quota.session(self.opts, self.root):
            rows = _write_blocks(cfg, "", data, 60, None)
        self.assertEqual(seen, [[1, 2, 3, 4], [1, 2], [3, 4]])
        self.assertEqual([r["segment_id"] for r in rows], [1, 2, 3, 4])
        self.assertEqual(rows[-1]["evidence"], "An mở cửa.")
        with (
            patch("script_generator._send_json", side_effect=AssertionError("Đã có dữ liệu")),
            quota.session(dict(self.opts, resume=True), self.root),
        ):
            self.assertEqual(rows, _write_blocks(cfg, "", data, 60, None))

    def test_invalid_reference_and_foreign_quote_rejected(self):
        group = [
            dict(clip_index=1, visual_description="2.1s An kéo cửa."),
            dict(clip_index=2, dialogue_context="Lan bước vào."),
        ]
        for ref in [
            dict(evidence_id="D1"),
            dict(evidence_id="V2"),
            dict(evidence="Lan bước vào", evidence_id="V1"),
        ]:
            with self.assertRaises(ValueError):
                validate_rows([dict(clip_indices=[1], narration_text="An kéo cửa.", **ref)], group)

    def test_board_valid_and_wrong_film_rejected(self):
        # Generate a 67-row board with the same time limits, no removed sample file required.
        data = {
            "scenes": [
                dict(
                    source_file="Bản thử.mp4",
                    source_in_ms=4000 + i * 7900,
                    source_out_ms=529000 if i == 66 else 11500 + i * 7900,
                    narration=f"An đọc đến trang thứ {i + 1}.",
                )
                for i in range(67)
            ]
        }
        cfg = ReviewConfig(
            input_video=self.root / ("Film_" + data["scenes"][0]["source_file"]), output_dir=self.root
        )
        sc, clips, ev = read_board(data, cfg, 538.076)
        self.assertEqual((len(sc.segments), len(clips), len(ev)), (67, 67, 67))
        self.assertEqual((clips[0].start, clips[-1].end), (4, 529))
        with self.assertRaises(ValueError):
            read_board(data, cfg, 440)
        with self.assertRaises(ValueError):
            read_board(
                data, cfg.model_copy(update={"input_video": self.root / "Film_Tiên Nghịch tập 170.mp4"}), 538.076
            )
        broken = copy.deepcopy(data)
        broken["scenes"][1]["source_in_ms"] = 4000
        with self.assertRaises(ValueError):
            read_board(broken, cfg, 538.076)
        with self.assertRaises(ValueError):
            read_board(dict(data, voiceover="Lời khác."), cfg, 538.076)


@unittest.skipUnless(FF, "requires FFmpeg")
class Studio6(unittest.TestCase):
    setUp = v5.Grounded.setUp
    run_job = v5.Grounded.run_job
    upload = v5.Grounded.upload

    def test_timeout_missing_and_resume_real_frame_and_final_srt(self):
        self.upload(
            "1\n00:00:01,000 --> 00:00:04,000\nAn mở cửa.\n\n2\n00:00:09,000 --> 00:00:12,000\nLan đứng yên.\n"
        )
        opts = dict(self.s, story_url="", skip="off", genre="anime_recap")
        ids = []

        def read(cfg, pairs, lang, lines):
            ids.append([i for i, p in pairs])
            return {1: "1.6s An mở cửa."} if len(ids) == 1 else {}

        with (
            patch.object(vision, "_describe_batch_gemini", side_effect=read),
            patch("script_generator._send_json", side_effect=TimeoutError("ReadTimeout")) as ask,
        ):
            job = self.run_job(opts)
        self.assertFalse(job["ok"])
        self.assertTrue(job["recoverable"], job)
        self.assertEqual(server.state(self.p)["recovery"]["reason"], "script")
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(ids, [[1, 2], [2]])
        self.assertFalse((self.p / "script.json").exists())

        def send(cfg, system, query):
            req = json.loads(query)
            self.assertNotIn("NO_VISUAL", query)
            self.assertNotIn("Khung hình chưa đọc được", query)
            return {
                "segments": [
                    dict(
                        clip_indices=[c["clip_index"]],
                        narration_text="An mở cửa." if c["clip_index"] == 1 else "Lan đứng yên.",
                        evidence_id="D1",
                    )
                    for c in req["available_clips"]
                ]
            }

        with (
            patch.object(vision, "_describe_batch_gemini", side_effect=read),
            patch("script_generator._send_json", side_effect=send),
            patch("review_timeline._call_llm_json", return_value={"matches": []}),
            patch("tts_omnivoice._synth_edge_tts_wav", return_value=(tone(1.5), 1.5)),
            patch(
                "edge_batch.synthesize",
                side_effect=lambda lines, *args: [
                    (tone(1.5), [dict(text=t, start_offset=0, end_offset=1.4)]) for t in lines
                ],
            ),
        ):
            done = self.run_job(dict(opts, resume=True))
        self.assertTrue(done.get("ok"), done)
        self.assertTrue(done["data"]["draft"])
        self.assertEqual(ids, [[1, 2], [2], [2], [2]])
        info = server.project(self.p)
        self.assertEqual(info["missing"], [2])
        self.assertEqual(info["cuts"][1]["observations"], "")
        self.assertEqual(
            [c["text"] for c in parse_srt_file(self.p / done["data"]["srt"])], ["An mở cửa.", "Lan đứng yên."]
        )

    def test_all_vision_timeout_preserves_prior_draft(self):
        done = self.run_job(dict(self.s, writer="manual", manual="Bản đã lưu."), "script")
        self.assertTrue(done["ok"])
        prior = (self.p / "script.json").read_bytes()
        with (
            patch.object(vision, "_describe_batch_gemini", side_effect=TimeoutError),
            patch("script_generator._send_json") as writer,
        ):
            job = self.run_job(dict(self.s, story_url="", source_audio="dubbed"), "script")
        self.assertTrue(job["recoverable"], job)
        self.assertEqual(server.state(self.p)["recovery"]["reason"], "vision")
        self.assertEqual((self.p / "script.json").read_bytes(), prior)
        writer.assert_not_called()

    def test_save_and_delete_contract(self):
        endpoint = "/api/project/" + self.pid
        resp = self.client.post(endpoint + "/save", json={"settings": dict(self.s, title="Tên mới")})
        self.assertEqual(resp.json()["project"]["name"], "Tên mới")
        self.assertNotIn("writer_key", resp.json()["project"]["settings"])
        self.assertEqual(self.client.delete(endpoint, headers={"Origin": "https://example.org"}).status_code, 403)
        self.assertEqual(self.client.delete(endpoint).status_code, 200)
        self.assertFalse(self.p.exists())

    def test_voice_fallback_saved_for_next_export(self):
        from types import SimpleNamespace

        opts = dict(self.s, writer="manual", manual="An đóng cửa.", voice_provider="gemini_tts", voice_key="test")
        self.assertTrue(self.run_job(opts, "script")["ok"])
        tried = []

        def layout(cfg, *args):
            mode = cfg.omnivoice.mode
            tried.append(mode)
            if mode == "gemini_tts":
                raise quota.QuotaStop("Giọng đọc", "Gemini", "daily")
            if mode == "edge_tts":
                raise TimeoutError("Edge")
            return SimpleNamespace(cuts=[])

        with (
            patch("studio_server.layout", side_effect=layout),
            patch("studio_server.catalog", return_value={"piper": True}),
        ):
            result = self.run_job(opts, "voice")
        self.assertTrue(result["ok"], result)
        self.assertEqual(tried, ["gemini_tts", "edge_tts", "piper_tts"])
        self.assertEqual(server.state(self.p)["settings"]["voice_provider"], "piper_tts")
        self.assertEqual(result["data"]["effective_voice"]["voice"], server.PIPER)

    def test_cancel_does_not_switch_voice(self):
        opts = dict(self.s, writer="manual", manual="An đóng cửa.", voice_provider="gemini_tts", voice_key="test")
        with patch("studio_server.layout", side_effect=RenderCancelledError("Dừng")) as layout:
            result = self.run_job(opts)
        self.assertFalse(result["ok"])
        self.assertEqual(layout.call_count, 1)
        self.assertNotIn("recovery", server.state(self.p))

    def test_encoder_falls_back_only_after_hardware_error(self):
        import subprocess
        import video_assembler as va

        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            "source",
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p2",
            "-cq",
            "18",
            "-c:a",
            "aac",
            "output",
        ]
        with (
            patch.object(va, "_HW_ENCODER_CACHE", "h264_nvenc"),
            patch.object(
                va, "run_cancellable_subprocess", side_effect=[subprocess.CalledProcessError(1, cmd), None]
            ) as call,
        ):
            va._run_ffmpeg(cmd)
            self.assertIn("libx264", call.call_args.args[0])
            self.assertNotIn("p2", call.call_args.args[0])
            self.assertEqual(va._HW_ENCODER_CACHE, "")
