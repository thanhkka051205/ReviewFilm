import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from config import ReviewConfig, VideoOutputConfig, OmniVoiceConfig, VoiceProfile
from review_timeline import export_timeline, prepare_timeline
from scene_extractor import (
    HighlightClip,
    compute_auto_target_duration,
    detect_hardsub_region,
    select_compliant_highlights,
)
from script_generator import (
    ReviewScript,
    ScriptSegment,
    parse_srt_file,
    _story_bounds,
    _write_blocks,
    embedded_subtitles,
)
from subtitle_engine import build_cues_for_segments, write_srt
from tts_omnivoice import OmniVoiceSynthesizer, _reference_stats, synthesize_script_audio
from video_assembler import _probe_streams

FF = shutil.which("ffmpeg") and shutil.which("ffprobe")


def tone(duration):
    return (0.12 * np.sin(440 * np.pi * np.arange(round(duration * 24000)) / 24000)).astype("float32")


def fixture(path, labels=False):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=640x360:r=12:d=16"]
    if labels:
        cmd.extend(
            [
                "-vf",
                "drawtext=text='A subtitle on the bottom':fontsize=25:fontcolor=white:borderw=2:x=(w-text_w)/2:y=311",
            ]
        )
    subprocess.run(cmd + ["-c:v", "libx264", "-preset", "ultrafast", str(path)], check=True, capture_output=True)


class AutoStudioTests(unittest.TestCase):
    def test_auto_budgets_do_not_depend_on_coverage(self):
        for weight in (5, 60, 90):
            self.assertTrue(480 <= compute_auto_target_duration(1500, weight) <= 540)
            self.assertTrue(900 <= compute_auto_target_duration(3600, weight) <= 1200)
        self.assertGreater(compute_auto_target_duration(7200), 1200)
        self.assertLess(compute_auto_target_duration(20), 20)

    def test_natural_audio_never_padded_to_manual_example(self):
        with TemporaryDirectory() as t:
            cfg = ReviewConfig(input_video=Path("a.mp4"), target_duration_sec=240)
            script = ReviewScript("A", "vi", 240, segments=[ScriptSegment(1, [1], "Lan đã tới.", 4)])
            with patch("tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance", return_value=(tone(4.23), 4.23)):
                synthesize_script_audio(script, cfg.omnivoice, Path(t), review_cfg=cfg)
            self.assertAlmostEqual(script.segments[0].actual_audio_sec, 4.23, places=3)
            self.assertFalse(cfg.subtitles.burn_in or cfg.video.intro_title_card or cfg.video.outro_cta_card)

    def test_timestamps_preserve_words_and_punctuation(self):
        with TemporaryDirectory() as d:
            text = "Còn đúng 3,5 giây, Minh phải chạy qua cánh cửa bên trái trước khi lối ra khép lại."
            seg = ScriptSegment(1, [1], text, 3, actual_audio_sec=8.177)
            cues = build_cues_for_segments([seg], time_offset_sec=1.023)
            data = parse_srt_file(write_srt(cues, Path(d) / "a.srt"))
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["text"], text)
            self.assertAlmostEqual(data[0]["end"], 9.2)

    def test_no_discard_of_true_opening_or_post_credit_scene(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "movie.mp4"
            path.touch()
            cfg = ReviewConfig(input_video=path)
            cfg.llm.api_key = "mock"
            edge = [
                {"start": 0, "end": 9, "text": "Minh bước vào nhà."},
                {"start": 91, "end": 95, "text": "Trailer"},
                {"start": 96, "end": 100, "text": "Minh xuất hiện trở lại."},
            ]
            result = {
                "skip": [
                    {"start": 91, "end": 95, "confidence": 0.99, "evidence": "Trailer"},
                    {"start": 0, "end": 9, "confidence": 0.5, "evidence": "Không rõ"},
                    {"start": 30, "end": 60, "confidence": 0.99, "evidence": "Sai"},
                ]
            }
            with (
                patch("script_generator.get_video_duration", return_value=100),
                patch("script_generator._call_llm_json", return_value=result),
            ):
                self.assertEqual(_story_bounds(cfg, [], edge, {}), [(91.0, 95.0)])
            cfg.llm.api_key = None
            with patch("script_generator.get_video_duration", return_value=100):
                self.assertEqual(_story_bounds(cfg, [], edge, {}), [])

    def test_long_generation_carries_cast_and_context(self):
        with TemporaryDirectory() as d:
            cfg = ReviewConfig(input_video=Path("x"), output_dir=Path(d))
            payload = {
                "available_clips": [{"clip_index": i, "playback_duration_sec": 9} for i in range(1, 20)],
                "long_movie_plot_summary": "Minh mở cửa.",
            }
            seen = []

            def writer(_, system, request):
                data = json.loads(request)
                seen.append(data)
                return {
                    "cast": [{"name": "Minh", "role": "chủ nhà", "evidence": "Minh mở cửa."}],
                    "segments": [
                        {"clip_indices": [c["clip_index"]], "narration_text": "Minh mở cửa."}
                        for c in data["available_clips"]
                    ],
                }

            with patch("script_generator._call_llm_json", side_effect=writer):
                rows = _write_blocks(cfg, "", payload, 650, None)
            self.assertEqual(len(rows), 19)
            self.assertTrue(seen[-1]["last_block"])
            self.assertEqual(seen[-1]["verified_cast"][0]["name"], "Minh")
            self.assertIn("Minh mở cửa.", seen[-1]["previous_text"])

    def test_single_sentence_edit_and_audit(self):
        from review_timeline import change_sentence, audio_differences

        script = ReviewScript("A", "vi", 30, segments=[ScriptSegment(1, [1], "Lan chạy. Minh đứng yên.", 3)])
        group = SimpleNamespace(
            position=lambda i: i - 1,
            cuts=[SimpleNamespace(parent_id=1)] * 2,
            script=SimpleNamespace(
                segments=[SimpleNamespace(narration_text=t) for t in ["Lan chạy.", "Minh đứng yên."]]
            ),
        )
        result = change_sentence(script, group, 1, "Lan bước qua cửa")
        self.assertEqual(result.segments[0].narration_text, "Lan bước qua cửa. Minh đứng yên.")
        self.assertEqual(audio_differences("Minh bước qua cửa.", "minh bước qua cửa"), [])
        self.assertEqual(audio_differences("Minh đứng yên.", "Mình đứng yên"), [("minh", "mình")])

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_asr_audit_uses_pcm_and_preserves_approved_script(self):
        from review_timeline import verify_narration
        import sys

        with TemporaryDirectory() as d:
            root = Path(d)
            sample = root / "line.wav"
            sf.write(sample, tone(2), 24000)
            script = ReviewScript(
                "T",
                "vi",
                2,
                segments=[ScriptSegment(1, [1], "Minh về.", 2, actual_audio_sec=2, audio_path=str(sample))],
            )
            model = Mock()
            model.transcribe.return_value = (
                [
                    SimpleNamespace(
                        end=2,
                        words=[
                            SimpleNamespace(start=0.1, end=0.4, word="Bình"),
                            SimpleNamespace(start=0.45, end=1.0, word="về."),
                        ],
                    )
                ],
                None,
            )
            with patch.dict(sys.modules, {"faster_whisper": SimpleNamespace(WhisperModel=lambda *a, **kw: model)}):
                rows = verify_narration(
                    ReviewConfig(input_video=Path("x"), output_dir=root), SimpleNamespace(script=script)
                )
            self.assertEqual(len(model.transcribe.call_args.args[0]), 32000)
            self.assertEqual(rows[0][1], "Minh về.")
            self.assertIn("bình", rows[0][-1])
            self.assertEqual(script.segments[0].narration_text, "Minh về.")

    def test_short_audio_does_not_break_scene_scoring(self):
        with np.errstate(all="raise"):
            rows = select_compliant_highlights(
                320.0, 128.0, [], np.array([0.35]), ReviewConfig(input_video=Path("a")).clips
            )
        self.assertTrue(rows and all(np.isfinite(r.score) for r in rows))

    def test_episode_sort_and_batch_limit(self):
        from timeline_ui import _episode_key, _batch_jobs
        import gradio as gr

        order = sorted([Path("Tập 10.mp4"), Path("Tập 2.mp4"), Path("Tập 1.mp4")], key=_episode_key)
        self.assertEqual([p.stem for p in order], ["Tập 1", "Tập 2", "Tập 10"])
        with self.assertRaises(gr.Error):
            next(_batch_jobs([f"{i}.mp4" for i in range(21)], "", "unused", True, [], None))

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_clone_change_and_silence(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "sample.wav"
            synth = OmniVoiceSynthesizer(OmniVoiceConfig(mode="local"), cache_dir=Path(d))
            profile = VoiceProfile(ref_audio=str(p), ref_text="Đây là mẫu thử.")
            synth._model = Mock()
            synth._model.create_voice_clone_prompt.side_effect = lambda **kw: object()
            sf.write(p, tone(3), 24000)
            first = synth._get_voice_clone_prompt(profile)
            self.assertIs(synth._get_voice_clone_prompt(profile), first)
            sf.write(p, tone(3) * 0.6, 24000)
            self.assertIsNot(synth._get_voice_clone_prompt(profile), first)
            sf.write(p, np.zeros(72000), 24000)
            with self.assertRaises(ValueError):
                _reference_stats(p)

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_embedded_subtitle_and_clipping(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "source.mp4"
            fixture(source)
            self.assertEqual(detect_hardsub_region(source), (0, 0))
            subtitle = root / "input.srt"
            subtitle.write_text("1\n00:00:01,000 --> 00:00:03,000\nCâu trong phim.\n", encoding="utf-8")
            movie = root / "track.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    str(source),
                    "-i",
                    str(subtitle),
                    "-c:v",
                    "copy",
                    "-c:s",
                    "mov_text",
                    str(movie),
                ],
                check=True,
            )
            self.assertEqual(embedded_subtitles(movie, root)[0]["text"], "Câu trong phim.")

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_auto_timeline_distinct_ranges_and_series(self):
        from timeline_ui import join_series

        with TemporaryDirectory() as d:
            root = Path(d)
            source = root / "source.mp4"
            fixture(source)
            cfg = ReviewConfig(
                input_video=source,
                output_dir=root,
                target_duration_sec=240,
                video=VideoOutputConfig(
                    width=180, height=320, smart_face_reframe=False, crop_remove_hardsub=False, run_visual_qa=False
                ),
            )
            cfg.llm.api_key = "mock"
            script = ReviewScript(
                "Tên phim", "vi", 240, segments=[ScriptSegment(1, [1], "Minh đến. Lan mở cửa.", 9, pause_ms=20)]
            )
            evidence = {"1": {"visual_description": "Minh đến. Lan mở cửa."}}
            reply = {"matches": [{"id": i, "clip_id": 1, "start": 0, "reason": "Minh tới cửa"} for i in (1, 2)]}
            with (
                patch("tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance", return_value=(tone(1.4), 1.4)),
                patch("review_timeline._call_llm_json", return_value=reply),
            ):
                project = prepare_timeline(
                    cfg, script, [HighlightClip(1, 0, 14, 1)], evidence, root / "timeline.json"
                )
            self.assertGreaterEqual(project.cuts[1].source_in, project.cuts[0].source_out)
            movie, sub = export_timeline(cfg, project, allow_draft=True)
            streams = {r["codec_type"]: float(r["duration"]) for r in _probe_streams(movie, None)}
            self.assertEqual(set(streams), {"video", "audio"})
            self.assertLess(abs(streams["audio"] - 2.84), 0.06)
            self.assertLess(abs(streams["video"] - streams["audio"]), 0.07)
            outputs = join_series([(movie, sub["vi"])] * 3, root / "series")
            cues = parse_srt_file(Path(outputs[1]))
            self.assertEqual(len(cues), 6)
            self.assertAlmostEqual(cues[4]["start"], streams["video"] * 2, places=2)
            self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(cues, cues[1:])))


if __name__ == "__main__":
    unittest.main()
