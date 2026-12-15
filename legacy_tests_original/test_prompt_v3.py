"""Studio 3. No provider credentials or copyrighted footage are used."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from config import ReviewConfig, VideoOutputConfig
from review_prompt import GENRES, PROFILES, PROMPT_VERSION, match_prompt, writer_prompt
from review_timeline import prepare_timeline, export_timeline, change_sentence
from scene_extractor import HighlightClip
from script_generator import (
    generate_review_script,
    ReviewScript,
    ScriptSegment,
    _write_blocks,
    _deduplicate_adjacent_sentences,
    parse_srt_file,
)
from story_outputs import deliver_documents, units, parse_stamp
from test_auto_studio import fixture, tone, FF
from video_assembler import _probe_streams


def table(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class TestNewGuide(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = ReviewConfig(
            input_video=self.root / "tap01.mp4",
            output_dir=self.root,
            target_duration_sec=15,
            content_type="wuxia",
            video=VideoOutputConfig(
                width=180, height=320, smart_face_reframe=False, crop_remove_hardsub=False, run_visual_qa=False
            ),
        )
        self.cfg.llm.api_key = "mock"
        self.cfg.llm.enable_web_search = False
        self.cfg.ad_skip_mode = "off"
        self.clips = [HighlightClip(1, 0, 4, 1), HighlightClip(2, 12, 16, 1)]
        self.transcript = [{"start": 1, "end": 2, "text": "An, trả lại lá thư."}]
        self.frames = {1: "An đặt lá thư lên bàn.", 2: "Bình nhận ra nét chữ."}
        self.original = "An đặt lá thư lên bàn, Bình liền nhận ra nét chữ."
        self.reply = {
            "question": "Ai đã viết thư?",
            "genre": "Kiếm hiệp",
            "checks": ["Cần xác nhận người viết."],
            "open_threads": ["Bức thư chưa có chữ ký."],
            "cast": [
                {"name": "An", "address": "sư muội", "evidence": "An, trả lại lá thư."},
                {"name": "Tên bịa", "evidence": "trả lại lá thư."},
            ],
            "segments": [
                {
                    "clip_indices": [1, 2],
                    "narration_text": self.original,
                    "pivot": "từ không có",
                    "pause_ms": 210,
                    "parts": [
                        {"text": "An đặt lá thư lên bàn,", "clip_index": 1, "pivot": "lá thư", "pause_ms": 0},
                        {
                            "text": "Bình liền nhận ra nét chữ.",
                            "clip_index": 2,
                            "pivot": "nhận ra",
                            "sound": "Nghỉ sau ý này",
                        },
                    ],
                }
            ],
        }

    def generate(self, visual=True):
        with patch("script_generator._call_llm_json", return_value=self.reply) as call:
            result = generate_review_script(
                self.cfg, self.clips, transcript=self.transcript, visual_descriptions=self.frames if visual else {}
            )
        self.last_request = call.call_args.args
        return ReviewScript.from_dict(json.loads(json.dumps(result.to_dict())))

    def evidence(self):
        return json.loads((self.root / "scene_evidence.json").read_text(encoding="utf-8"))

    def test_profiles_in_live_writer_and_matcher_exclude_sample_plots(self):
        for genre in [*GENRES, "movie_review"]:
            with self.subTest(genre=genre):
                self.cfg.content_type = genre
                result = self.generate()
                self.assertEqual(result.notes["version"], PROMPT_VERSION)
                self.assertEqual(self.last_request[1].count("Cái cúc áo thứ Bảy"), 0)
                self.assertNotIn("60%", self.last_request[1] + self.last_request[2])
                self.assertEqual(json.loads(self.last_request[2])["content_type"], genre)
                for rules in [writer_prompt(self.cfg), self.last_request[1], match_prompt(genre)]:
                    for code, profile in PROFILES.items():
                        self.assertEqual(profile in rules, genre in (code, "movie_review"))
                    self.assertNotIn("VÍ DỤ 1", rules)
                    self.assertNotIn("Nam đặt kéo", rules)
                self.assertIn("câu hỏi trung tâm", self.last_request[1])
                self.assertIn("từ khóa làm đổi nghĩa", match_prompt(genre))

    def test_clean_draft_and_verified_names(self):
        script = self.generate()
        self.assertEqual([p["name"] for p in script.notes["cast"]], ["An"])
        self.assertEqual(script.segments[0].editorial["pivot"], "")
        docs = deliver_documents(self.root / "Draft.txt", script, self.evidence())
        self.assertEqual(Path(docs[0]).read_text(encoding="utf-8"), self.original)
        rows = table(docs[1])
        self.assertEqual([r["Mã câu"] for r in rows], ["1.1", "1.1"])
        self.assertEqual([r["Mã cảnh"] for r in rows], ["1", "2"])
        self.assertEqual([r["Nghỉ (ms)"] for r in rows], ["0", "210"])
        self.assertEqual(rows[1]["Từ khóa đổi hình"], "nhận ra")
        self.assertIn("chưa căn giờ", rows[0]["Mốc review"])
        report = Path(docs[2]).read_text(encoding="utf-8")
        for item in ("Tên bịa", "sư muội", "chưa có chữ ký", "Ai đã viết thư?"):
            self.assertIn(item, report)
        self.assertFalse(list(self.root.glob("*.srt")))

    def test_misaligned_parts_never_replace_approved_words(self):
        for wrong in [{"text": "Đổi thành câu khác."}, {"clip_index": 99}, {"clip_index": 1}]:
            self.reply["segments"][0]["parts"][1] = {"text": "Bình liền nhận ra nét chữ.", "clip_index": 2, **wrong}
            script = self.generate()
            pieces = list(units(script.segments[0], "vi"))
            self.assertEqual(len(pieces), 1)
            self.assertEqual(pieces[0][0], self.original)

    def test_no_visual_means_no_verified_picture(self):
        script = self.generate(visual=False)
        docs = deliver_documents(self.root / "NoVision.txt", script, self.evidence())
        self.assertTrue(all("chưa xác minh" in r["Vào nguồn"] for r in table(docs[1])))
        self.cfg.input_video.touch()
        with (
            patch("review_timeline.get_video_duration", return_value=16),
            patch("review_timeline._call_llm_json") as match,
            patch("tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance", return_value=(tone(1), 1)),
        ):
            project = prepare_timeline(self.cfg, script, self.clips, self.evidence(), self.root / "timeline.json")
        match.assert_not_called()
        self.assertTrue(all(not c.match.startswith("AI ·") for c in project.cuts))

    def test_memory_crosses_block_and_episode(self):
        self.cfg.series_context = json.dumps(
            {
                "previous": {"episode": 1, "last_clip": 48, "open_threads": ["Tìm người viết."]},
                "episode": 2,
                "total": 3,
            }
        )
        data = {
            "available_clips": [
                {"clip_index": i, "playback_duration_sec": 7, "dialogue_context": "An, trả lại lá thư."}
                for i in range(1, 16)
            ]
        }
        seen = []

        def write(_, system, request):
            body = json.loads(request)
            seen.append(body)
            return {
                **self.reply,
                "segments": [
                    {"clip_indices": [c["clip_index"]], "narration_text": "An cầm thư."}
                    for c in body["available_clips"]
                ],
            }

        with patch("script_generator._call_llm_json", side_effect=write):
            _write_blocks(self.cfg, "", data, 240, None)
        self.assertFalse(seen[0]["first_block"] or seen[-1]["last_episode"])
        self.assertEqual(seen[0]["story_memory"]["last_clip"], 48)
        self.assertEqual(seen[1]["story_memory"]["last_clip"], 14)
        self.assertEqual(seen[1]["story_memory"]["open_threads"], self.reply["open_threads"])
        self.assertEqual(seen[1]["verified_cast"][0]["address"], "sư muội")
        self.assertEqual(seen[1]["story_memory"]["question"], self.reply["question"])

    def test_no_repeated_boundary_and_legacy_json(self):
        old = ReviewScript.from_dict(
            {
                "movie_title": "Tập cũ",
                "language": "vi",
                "target_duration_sec": 90,
                "segments": [
                    {
                        "segment_id": 1,
                        "clip_indices": [1],
                        "narration_text": "An cầm thư.",
                        "estimated_duration_sec": 1,
                    }
                ],
            }
        )
        result = _deduplicate_adjacent_sentences(
            old.segments
            + [ScriptSegment(2, [2], "An cầm thư.", 1), ScriptSegment(3, [3], "An cầm thư. Bình quay lại.", 2)]
        )
        self.assertEqual([r.narration_text for r in result], ["An cầm thư.", "Bình quay lại."])
        self.assertEqual(result[0].clip_indices, [1, 2])
        draft = deliver_documents(self.root / "legacy.txt", old, {})
        self.assertTrue(all(Path(p).is_file() for p in draft))

    def test_ui_preview(self):
        from app_ui import preview_script_docs

        script = self.generate()
        raw = json.dumps(script.to_dict(), ensure_ascii=False)
        draft, files, status = preview_script_docs(str(self.root), raw)
        self.assertEqual(draft, self.original)
        self.assertEqual(len(files), 3)
        self.assertIn("Kiếm hiệp", status)
        self.assertFalse(preview_script_docs(str(self.root), raw[:-1])[1])

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_two_angles_one_sentence_ffmpeg_and_series(self):
        from timeline_ui import join_series

        fixture(self.cfg.input_video)
        script = self.generate()
        reply = {
            "matches": [
                {"id": 1, "clip_id": 1, "start": 1.0, "reason": "đặt thư"},
                {"id": 2, "clip_id": 2, "start": 13.0, "reason": "nhận ra"},
            ]
        }
        with (
            patch("tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance", return_value=(tone(1.112), 1.112)),
            patch("review_timeline._call_llm_json", return_value=reply) as match,
        ):
            project = prepare_timeline(self.cfg, script, self.clips, self.evidence(), self.root / "timeline.json")
        groups = json.loads(match.call_args.args[-1])
        self.assertEqual([[x["clip_id"] for x in g["allowed_scenes"]] for g in groups], [[1], [2]])
        self.assertEqual([c.clip_id for c in project.cuts], [1, 2])
        movie, subs = export_timeline(self.cfg, project)
        timings = {x["codec_type"]: float(x["duration"]) for x in _probe_streams(movie, None)}
        rows = table(subs["_table"])
        self.assertEqual(len(rows), 2)
        self.assertAlmostEqual(parse_stamp(rows[-1]["Ra review"]), timings["video"], places=2)
        self.assertEqual(rows[0]["Ra review"], rows[1]["Vào review"])
        self.assertEqual(rows[0]["Mã câu"], rows[1]["Mã câu"])
        self.assertEqual(movie.with_suffix(".txt").read_text(encoding="utf-8"), self.original)
        cues = parse_srt_file(subs["vi"])
        self.assertEqual(" ".join(c["text"] for c in cues), self.original)
        self.assertLessEqual(cues[-1]["end"], min(timings.values()))
        self.assertLessEqual(cues[0]["end"], cues[1]["start"])
        merged = join_series([(movie, subs["vi"])] * 2, self.root / "series")
        self.assertEqual(len(merged), 5)
        combined = table(merged[3])
        self.assertEqual(len(combined), 4)
        self.assertEqual(combined[2]["Mã câu"], "T2.1.1")
        self.assertAlmostEqual(parse_stamp(combined[2]["Vào review"]), timings["video"], places=2)
        self.assertEqual(Path(merged[2]).read_text(encoding="utf-8"), self.original + "\n\n" + self.original)
        changed = change_sentence(script, project, 2, "Bình nhận ra nét chữ")
        pieces = list(units(changed.segments[0], "vi"))
        self.assertEqual(len(pieces), 2)
        self.assertEqual(pieces[1][0], "Bình nhận ra nét chữ.")
        self.assertEqual(pieces[1][1], [2])
