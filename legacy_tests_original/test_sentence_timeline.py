import base64
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from config import OmniVoiceConfig, ReviewConfig, VideoOutputConfig
from review_timeline import (
    Timeline,
    clip_for_cut,
    export_timeline,
    output_spans,
    prepare_timeline,
    preview_cut,
    render_cut,
    validate_project,
)
from scene_extractor import HighlightClip
from script_generator import ReviewScript, ScriptSegment
from subtitle_engine import build_cues_for_segments
from tts_omnivoice import OmniVoiceSynthesizer
from video_assembler import _probe_streams


HAS_FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def signal(seconds, rate=24000):
    return (0.1 * np.sin(np.arange(round(seconds * rate)) * (2 * np.pi * 330 / rate))).astype(np.float32)


class SentenceTimelineTests(unittest.TestCase):
    @unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg")
    def test_match_edit_preview_partial_render_export_and_resume(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "phim.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=160x96:rate=24:duration=44",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=200:duration=2",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-c:a",
                    "aac",
                    str(source),
                ],
                check=True,
                capture_output=True,
            )
            cfg = ReviewConfig(
                input_video=source,
                output_dir=root,
                duration_mode="manual",
                target_duration_sec=30,
                video=VideoOutputConfig(
                    intro_title_card=True, outro_cta_card=True, width=160, height=96, fps=24, run_visual_qa=False
                ),
            )
            cfg.llm.api_key = "test-only"
            # This test mocks the individual synthesis path. Batch IO is tested independently.
            cfg.omnivoice.mode = "local"
            cfg.subtitles.extra_langs = []
            original = ReviewScript(
                "Phim",
                "vi",
                30,
                segments=[
                    ScriptSegment(1, [1], "Lan mở cửa. Minh bước vào.", 12),
                    ScriptSegment(2, [2], "Lan đưa chìa khóa. Minh rời nhà.", 12),
                ],
            )
            scenes = [HighlightClip(1, 0, 14, 1), HighlightClip(2, 24, 38, 1)]
            evidence = {
                "1": {"visual_description": "Lan mở cửa rồi Minh bước vào."},
                "2": {"visual_description": "Lan đưa chìa khóa rồi Minh rời nhà."},
            }
            replies = {
                "matches": [
                    {"id": 1, "clip_id": 1, "start": 1.0, "reason": "Lan mở cửa"},
                    {"id": 2, "clip_id": 1, "start": 6.5, "reason": "Minh vào phòng"},
                    {"id": 3, "clip_id": 2, "start": 25.0, "reason": "Lan đưa chìa khóa"},
                    {"id": 4, "clip_id": 2, "start": 31.0, "reason": "Minh rời nhà"},
                ]
            }
            timeline_path = root / "timeline.json"
            with (
                patch("review_timeline._call_llm_json", return_value=replies),
                patch(
                    "tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance",
                    return_value=(signal(5.5), 5.5),
                ) as provider,
            ):
                project = prepare_timeline(cfg, original, scenes, evidence, timeline_path)
                self.assertEqual(provider.call_count, 4)
                prepared_again = prepare_timeline(cfg, original, scenes, evidence, timeline_path)
                self.assertEqual(prepared_again.cuts, project.cuts)
                self.assertEqual(provider.call_count, 4)

            self.assertEqual([row.clip_id for row in project.cuts], [1, 1, 2, 2])
            self.assertEqual(project.cuts[2].source_in, 25)
            with self.assertRaisesRegex(ValueError, "nằm trong phim"):
                clip_for_cut(cfg, project, 1, 41, 65)
            first = output_spans(cfg, project)[0]
            first_length = first[1] - first[0]
            initial = render_cut(cfg, project, project.cuts[0], first_length, True)
            edited = clip_for_cut(cfg, project, 1, 14.0, 19.75)
            self.assertIsNone(edited.clip_id)
            preview = preview_cut(cfg, project, 1, edited)
            preview_streams = _probe_streams(preview, None)
            self.assertTrue(any(stream["codec_type"] == "audio" for stream in preview_streams))
            project.cuts[1] = edited
            project.save(timeline_path)
            resumed = Timeline.load(timeline_path)
            self.assertTrue(resumed.cuts[1].approved)
            self.assertEqual(resumed.cuts[1].source_in, 14)
            validate_project(cfg, resumed, original)
            with self.assertRaisesRegex(ValueError, "thay đổi"):
                validate_project(cfg.model_copy(update={"target_duration_sec": 50}), resumed, original)
            self.assertEqual(initial, render_cut(cfg, resumed, resumed.cuts[0], first_length, True))
            stamp = initial.stat().st_mtime_ns
            movie, srts = export_timeline(cfg, resumed)
            self.assertEqual(stamp, initial.stat().st_mtime_ns)
            durations = {s["codec_type"]: float(s["duration"]) for s in _probe_streams(movie, None)}
            self.assertAlmostEqual(durations["video"], 30.0, places=1)
            self.assertAlmostEqual(durations["audio"], 30.0, places=1)
            self.assertIn("Lan mở cửa", srts["vi"].read_text(encoding="utf-8"))
            cues = build_cues_for_segments(resumed.script.segments, time_offset_sec=3.0)
            self.assertAlmostEqual(cues[0].start, 3.0, places=2)
            self.assertTrue(all(a.end <= b.start for a, b in zip(cues, cues[1:])))

    def test_batch_continues_after_missing_file_and_reuses_completed_script(self):
        from timeline_ui import _batch_jobs

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Phim.mp4"
            source.write_bytes(b"test source, media steps mocked")
            source.with_suffix(".srt").write_text("test", encoding="utf-8")
            source.with_suffix(".characters.json").write_text(
                '[{"name":"Lan","role":"Người giữ chìa khóa"}]',
                encoding="utf-8",
            )
            observed = []

            def make_config(folder, *args):
                observed.append(args)
                return ReviewConfig(input_video=Path(args[1]), output_dir=folder, target_duration_sec=30)

            original = ReviewScript("Phim", "vi", 30, segments=[ScriptSegment(1, [1], "Lan mở cửa.", 23)])
            draft = SimpleNamespace(cuts=[SimpleNamespace(approved=False, match="Cần duyệt cảnh")])
            paths = f"{root / 'missing.mp4'}\n{source}"
            with (
                patch("timeline_ui.extract_highlights", return_value=[HighlightClip(1, 0, 14, 1)]) as highlight,
                patch(
                    "timeline_ui.analyze_clips_with_vision",
                    return_value={},
                ),
                patch("timeline_ui.generate_review_script", return_value=original) as script,
                patch(
                    "timeline_ui.prepare_timeline",
                    return_value=draft,
                ),
            ):
                status = list(
                    _batch_jobs(
                        [],
                        paths,
                        str(root / "projects"),
                        False,
                        [None, "", None, "base", "", "movie_review"],
                        make_config,
                    )
                )[-1]
                self.assertEqual([row[1] for row in status[0]], ["Cần xử lý", "Bản nháp"])
                result = list(
                    _batch_jobs(
                        [],
                        str(source),
                        str(root / "projects"),
                        False,
                        [None, "", None, "base", "", "movie_review"],
                        make_config,
                    )
                )[-1]
            self.assertEqual(result[0][0][1], "Bản nháp")
            self.assertEqual(observed[0][2], str(source.with_suffix(".srt")))
            self.assertEqual(script.call_args.args[0].character_roster[0]["name"], "Lan")
            self.assertEqual(highlight.call_count, 1)
            self.assertEqual(script.call_count, 1)

    @unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg")
    def test_openai_realtime_and_elevenlabs_request_and_normalize_audio(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            pcm = (signal(1) * 32767).astype("<i2").tobytes()
            conn = Mock()
            conn.recv.side_effect = [
                json.dumps({"type": "response.output_audio.delta", "delta": base64.b64encode(pcm).decode()}),
                json.dumps({"type": "response.done", "response": {"status": "completed"}}),
            ]
            module = SimpleNamespace(
                create_connection=Mock(return_value=conn), WebSocketTimeoutException=TimeoutError
            )
            with patch.dict(sys.modules, {"websocket": module}):
                synth = OmniVoiceSynthesizer(
                    OmniVoiceConfig(
                        mode="openai_tts",
                        openai_tts_model="gpt-realtime-2.1-mini",
                        openai_tts_key="test",
                        speed=1.0,
                    )
                )
                duration, _ = synth.synthesize_segment_with_timings(
                    "Lan mở cửa.", "default", "neutral", 0, root / "openai.wav"
                )
            self.assertAlmostEqual(duration, 1.0, places=2)
            request = json.loads(conn.send.call_args.args[0])
            self.assertEqual(request["response"]["input"][0]["content"][0]["text"], "Lan mở cửa.")
            conn.close.assert_called_once()

            buf = io.BytesIO()
            sf.write(buf, signal(1, 16000), 16000, format="WAV")
            cfg = OmniVoiceConfig(
                mode="elevenlabs_tts", elevenlabs_voice_id="voice_test", elevenlabs_api_key="test", speed=1.0
            )
            with patch(
                "tts_omnivoice.requests.post", return_value=SimpleNamespace(ok=True, content=buf.getvalue())
            ) as post:
                duration, _ = OmniVoiceSynthesizer(cfg).synthesize_segment_with_timings(
                    "Minh bước vào.",
                    "default",
                    "neutral",
                    0,
                    root / "eleven.wav",
                )
            self.assertAlmostEqual(duration, 1.0, places=2)
            self.assertIn("/text-to-speech/voice_test", post.call_args.args[0])
            self.assertEqual(sf.info(root / "eleven.wav").samplerate, 24000)


if __name__ == "__main__":
    unittest.main()
