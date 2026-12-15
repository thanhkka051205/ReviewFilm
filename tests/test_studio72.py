import json
import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from dataclasses import replace
import numpy as np
import soundfile as sf
import studio_server as ui
import studio_publish as yt
import studio_recording as rec
import studio_arc
import review_timeline as t
from script_generator import ReviewScript, ScriptSegment
from config import ReviewConfig, RenderCancelledError


class Saved(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = p = Path(temp.name)
        self.movie = p / "film.mp4"
        self.movie.write_bytes(b"test")
        self.cfg = ReviewConfig(
            input_video=self.movie, output_dir=p, duration_mode="auto"
        )
        self.sc = ReviewScript(
            "Phim",
            "vi",
            4,
            segments=[
                ScriptSegment(1, [1], "Lan quay lại.", 2),
                ScriptSegment(2, [2], "An mở cửa.", 2),
            ],
        )
        (p / "timeline_audio").mkdir()
        segments = []
        for s in self.sc.segments:
            wav = p / "timeline_audio" / f"{s.segment_id}.wav"
            sf.write(wav, np.zeros(48000), 24000)
            segments.append(replace(s, audio_path=str(wav), actual_audio_sec=2))
        self.wav = wav
        self.tl = t.Timeline(
            t._source_signature(self.movie),
            "v71",
            10,
            replace(self.sc, segments=segments),
            [t.TimelineCut(i, i, i, i * 2, i * 2 + 2, "ok", True) for i in [1, 2]],
            [],
        )
        ui.write_json(
            p / "state.json",
            dict(
                id=p.name,
                original="film.mp4",
                target=10,
                name="Thử",
                seconds=10,
                subs="",
                draft=[],
                spans=[[0, 2], [2, 4]],
            ),
        )
        ui.write_json(p / "script.json", self.sc.to_dict())
        self.tl.save(p / "timeline.json")

    def verify(self, **kw):
        t.validate_project(self.cfg, self.tl, self.sc, saved_audio=True, **kw)

    def test_restore_timeline_before_hashes(self):
        d = ui.read(self.p / "timeline.json")
        del d["recording"]
        ui.write_json(self.p / "timeline.json", d)
        self.tl = t.Timeline.load(self.p / "timeline.json")
        self.cfg.video.fps = 25
        self.verify()

    def test_preview_does_not_need_voice(self):
        with (
            patch("studio_server.preview_cut", return_value=self.p / "x.mp4"),
            patch("studio_server.voice", side_effect=AssertionError()),
        ):
            ans = ui.single(
                self.p,
                dict(writer="manual", voice_provider="local", sid=1, cin=2, cout=4),
                "preview",
                lambda *a: None,
                None,
            )
        self.assertIn("x.mp4", ans["preview"])

    def test_new_source(self):
        self.movie.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "phim nguồn"):
            self.verify()

    def test_missing(self):
        self.wav.unlink()
        with self.assertRaisesRegex(ValueError, "Câu 2"):
            self.verify()

    def test_replaced_same_duration(self):
        self.tl.recording["2"] = rec.digest(self.wav)
        sf.write(self.wav, np.ones(48000) * 0.1, 24000)
        with self.assertRaisesRegex(ValueError, "Câu 2"):
            self.verify()

    def test_changed_text(self):
        self.sc.segments[1].narration_text = "An đi về."
        with self.assertRaisesRegex(ValueError, "Câu 2"):
            self.verify()

    def test_outside(self):
        path = self.p / "bad.wav"
        path.write_bytes(self.wav.read_bytes())
        self.tl.script.segments[0].audio_path = str(path)
        with self.assertRaisesRegex(ValueError, "Câu 1"):
            self.verify()

    def test_cancel(self):
        e = threading.Event()
        e.set()
        with self.assertRaises(RenderCancelledError):
            self.verify(stop=e)

    def test_target(self):
        self.cfg.duration_mode = "manual"
        self.cfg.target_duration_sec = 240
        with self.assertRaisesRegex(ValueError, "Xuất theo bản thu"):
            self.verify(manual=True)
        self.verify()

    def test_one_line(self):
        self.cfg.omnivoice.mode = "local"
        before = rec.digest(self.wav)
        changed = t.change_sentence(self.sc, self.tl, 1, "Lan trở về.")
        with patch(
            "tts_omnivoice.OmniVoiceSynthesizer._synth_single_utterance",
            return_value=(np.sin(np.arange(42000) * 0.03) * 0.1, 1.75),
        ) as provider:
            rec.reread(self.cfg, self.tl, changed, 1, None)
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(rec.digest(self.wav), before)
        self.assertEqual(self.tl.script.segments[0].narration_text, "Lan trở về.")

    def test_voice_srt_keeps_input(self):
        original = self.p / "input.srt"
        original.write_text("đã lưu", encoding="utf8")

        def extract(video, path, **kw):
            self.assertTrue(kw["speech_only"])
            self.assertEqual(kw["track"], 1)
            file = path / "x.srt"
            file.write_text("1\n00:00:00,000 --> 00:00:01,000\nmới\n", encoding="utf8")
            return dict(srt_path=file, cues=1)

        with patch("studio_server.extract_accurate_source_srt", side_effect=extract):
            ui.single(
                self.p,
                dict(audio_track=1, writer="manual"),
                "voice_srt",
                lambda *a: None,
                None,
            )
        self.assertEqual(original.read_text(encoding="utf8"), "đã lưu")
        self.assertEqual(
            (self.p / "loi_thoai_goc.srt").read_text(encoding="utf8"), "1\n00:00:00,000 --> 00:00:01,000\nmới\n"
        )
        self.assertTrue(ui.state(self.p)["spans"])

    def test_compare(self):
        r = Mock()
        r.json.return_value = dict(
            items=[
                dict(snippet=dict(title="An mở cửa")),
                dict(snippet=dict(title="An đi về")),
            ]
        )
        with (
            patch.dict(os.environ, YOUTUBE_API_KEY="testing"),
            patch("requests.get", return_value=r) as call,
        ):
            scores, note = yt.compare(["An", "mở cửa", "x", "y"], None)
            self.assertEqual(call.call_count, 3)
            self.assertEqual(scores, [("x", 0, 2), ("mở cửa", 1, 2), ("An", 2, 2)])

    def test_no_key_no_call(self):
        with (
            patch.dict(os.environ, YOUTUBE_API_KEY=""),
            patch("requests.get", side_effect=AssertionError()),
        ):
            self.assertFalse(yt.compare(["abc"], None)[0])

    def test_chapters(self):
        blocks = [dict(first=i, last=i, story=str(i)) for i in range(40)]
        chapters = studio_arc.acts(blocks)
        self.assertEqual(len(chapters), 10)
        self.assertEqual(chapters[-1]["last"], 39)
        self.assertIn("nhân vật", studio_arc.guidance("character", "Lan"))

    def test_season(self):
        ids = ["a" * 32, "b" * 32]
        for k, n in zip(ids, [10, 2]):
            p = self.p / k
            p.mkdir()
            ui.write_json(
                p / "state.json", dict(name=f"Tập {n}", seconds=600, target=200)
            )

        def task(p, opts, action, cb, stop, context):
            num = json.loads(context)["episode"]
            self.assertEqual(action, "script")
            if num == 2:
                self.assertEqual(
                    json.loads(context)["previous"]["history"][0]["episode"], 1
                )
            self.sc.segments[0].narration_text = ui.state(p)["name"] + "."
            ui.write_json(p / "script.json", self.sc.to_dict())
            return {"hint": "ok"}

        with (
            patch.object(ui, "ROOT", self.p),
            patch.object(ui, "single", side_effect=task),
            patch.object(ui.POOL, "submit", side_effect=lambda f, *args: f(*args)),
        ):
            jid = ui.run("script", dict(ids=ids.copy(), writer="gemini", series=True))[
                "id"
            ]
            j = ui.jobs.pop(jid)
            self.assertNotIn("error", j)
            self.assertTrue(all(r.get("ok") for r in j["rows"]), j)
            self.assertTrue(
                (self.p / ids[1] / "Kich_ban_ca_mua.txt")
                .read_text(encoding="utf-8-sig")
                .startswith("Tập 2.")
            )

    def test_overlapping_windows(self):
        from types import SimpleNamespace as Obj

        model = Mock()

        def block(times):
            w = [Obj(word=name, start=t, end=t + 0.2) for name, t in times]
            return [Obj(words=w, text="test", start=0, end=6)], Obj(language="en")

        model.transcribe.side_effect = [
            block([("Lan", 3.6), ("An", 4.1)]),
            block([("Lan", 1.6), ("An", 2.1)]),
        ]
        out, lang = studio_arc.listen(
            model, np.zeros(8 * 16000), {}, None, None, window=4
        )
        self.assertEqual([w.word for s in out for w in s.words], ["Lan", "An"])
        self.assertAlmostEqual(out[-1].words[-1].start, 4.1)

    def test_ai_pair_fallback(self):
        self.cfg.llm.api_key = "fake"

        def cover(movie, time, text, label, path, stop):
            path.write_bytes(b"x")

        with (
            patch.object(yt, "cover", side_effect=cover),
            patch.object(
                yt,
                "_call_llm_json",
                return_value={
                    "pairs": [
                        dict(clip=888, title="Bịa"),
                        dict(clip=2, title="An mở cửa", hook="Sau cánh cửa"),
                    ]
                },
            ),
        ):
            docs, msg = yt.build(
                self.cfg,
                self.sc,
                [dict(index=i, start=i, end=i + 1) for i in [1, 2]],
                dict(yt_ai=True),
                lambda *a: None,
                None,
            )
        txt = docs[-1].read_text(encoding="utf-8-sig")
        self.assertNotIn("Bịa", txt)
        self.assertIn("Sau cánh cửa", txt)
        self.assertEqual(len(docs), 4)
