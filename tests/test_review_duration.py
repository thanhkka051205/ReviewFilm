import base64
import io
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import soundfile as sf

from config import OmniVoiceConfig, ReviewConfig, VideoOutputConfig
from scene_extractor import HighlightClip
from script_generator import ReviewScript, ScriptSegment, generate_review_script
from tts_omnivoice import synthesize_script_audio
from video_assembler import _probe_streams, assemble_final_video, plan_segment_clip_slices


HAS_FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def sample_audio(duration, sr=24000):
    return (0.1 * np.sin(2 * np.pi * 250 * np.arange(round(sr * duration)) / sr)).astype(np.float32)


def script_for(target, count):
    return ReviewScript(
        "Test",
        "vi",
        target,
        segments=[
            ScriptSegment(idx, [idx], "Minh trở về nhà. Lan đang đứng đợi.", 12.0) for idx in range(1, count + 1)
        ],
    )


class TestReviewDuration(unittest.TestCase):
    def test_explicit_clips_are_not_stolen_from_later_segments(self):
        script = script_for(30, 2)
        clips = [
            HighlightClip(1, 0.0, 10.0, 0.9),
            HighlightClip(3, 18.0, 25.0, 0.9),
            HighlightClip(2, 33.0, 47.0, 0.9),
        ]
        plan = plan_segment_clip_slices(script, clips, speed_factor=1.12)
        self.assertEqual([clip.index for clip, _ in plan], [1, 3, 2])
        self.assertAlmostEqual(sum(duration for _, duration in plan), 24.0)

    def test_script_uses_source_ending_and_measures_its_own_estimates(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        cfg = ReviewConfig(input_video=Path("movie.mp4"), output_dir=Path(folder.name), target_duration_sec=30)
        cfg.llm.enable_web_search = False
        transcript = [
            {"start": 0, "end": 1, "text": "Minh đẩy cửa về nhà."},
            {"start": 40, "end": 42, "text": "Cuối cùng Lan tìm thấy Minh."},
        ]
        clips = [HighlightClip(1, 0, 12, 1), HighlightClip(2, 28, 42, 1)]
        sentences = [
            "Minh đẩy cửa trở về nhà sau một ngày vắng mặt.",
            "Cuối cùng Lan gặp lại Minh trước khi bộ phim khép lại.",
        ]
        result = {
            "segments": [
                {"clip_indices": [idx], "narration_text": sentence, "estimated_duration_sec": 999}
                for idx, sentence in enumerate(sentences, start=1)
            ]
        }
        with patch("script_generator._call_llm_json", return_value=result) as llm:
            script = generate_review_script(cfg, clips, transcript=transcript)
        system, request = llm.call_args.args[1:]
        self.assertIn("Tên thật chỉ xuất hiện sau lúc được tiết lộ", system)
        self.assertIn(transcript[-1]["text"], json.loads(request)["long_movie_plot_summary"])
        self.assertLess(script.segments[-1].estimated_duration_sec, 10)

    def test_ninety_seconds_cannot_silently_pass_as_four_minutes(self):
        cfg = ReviewConfig(input_video=Path("movie.mp4"), duration_mode="manual", target_duration_sec=240)
        audio = sample_audio(90)
        with (
            TemporaryDirectory() as tmp,
            patch(
                "tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance",
                return_value=(audio, 90.0),
            ),
        ):
            with self.assertRaisesRegex(ValueError, r"240s.*90\.0s"):
                synthesize_script_audio(script_for(240, 1), cfg.omnivoice, Path(tmp), review_cfg=cfg)

    @unittest.skipUnless(HAS_FFMPEG, "FFmpeg and ffprobe required")
    def test_api_and_gemini_audio_normalize_to_24khz(self):
        buf = io.BytesIO()
        sf.write(buf, sample_audio(1, 16000), 16000, format="WAV")
        audio = buf.getvalue()
        for mode in ("api", "gemini_tts"):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp, patch("tts_omnivoice.requests.post") as post:
                reply = post.return_value
                reply.ok = True
                reply.content = audio
                reply.json.return_value = {
                    "steps": [
                        {
                            "type": "model_output",
                            "content": [{"type": "audio", "data": base64.b64encode(audio).decode("ascii")}],
                        }
                    ]
                }
                cfg = OmniVoiceConfig(mode=mode, gemini_api_key="test", speed=1.0)
                script = synthesize_script_audio(script_for(30, 1), cfg, Path(tmp))
                info = sf.info(script.segments[0].audio_path)
                self.assertEqual(info.samplerate, 24000)
                self.assertAlmostEqual(info.duration, 1.0, places=2)
                post.assert_called_once()

    @unittest.skipUnless(HAS_FFMPEG, "FFmpeg and ffprobe required")
    def test_render_preserves_target_with_cards_fade_and_short_source_audio(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "source.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=160x96:rate=24:duration=36",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=5",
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
                duration_mode="manual",
                target_duration_sec=30,
                video=VideoOutputConfig(
                    intro_title_card=True,
                    outro_cta_card=True,
                    width=160,
                    height=96,
                    fps=24,
                    speed_factor=1.0,
                    xfade_sec=0.5,
                    run_visual_qa=False,
                ),
            )
            clips = [HighlightClip(1, 0, 14, 1), HighlightClip(2, 22, 36, 1)]
            script = script_for(30, 2)
            with patch(
                "tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance", return_value=(sample_audio(11.0), 11.0)
            ) as synth:
                synthesize_script_audio(script, cfg.omnivoice, folder / "tts", review_cfg=cfg)
                self.assertEqual(synth.call_count, 2)
                synth.reset_mock()
                synthesize_script_audio(script, cfg.omnivoice, folder / "tts", review_cfg=cfg)
                synth.assert_not_called()

            output = folder / "review.mp4"
            assemble_final_video(cfg, clips, script, {}, folder / "work", output)
            durations = {s["codec_type"]: float(s["duration"]) for s in _probe_streams(output, None)}
            self.assertAlmostEqual(durations["video"], 30.0, places=1)
            self.assertAlmostEqual(durations["audio"], 30.0, places=1)


if __name__ == "__main__":
    unittest.main()
