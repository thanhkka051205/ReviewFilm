import io, json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch, Mock
import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient
from config import ReviewConfig, LLMConfig, SubtitleConfig, RenderCancelledError
from script_generator import ReviewScript, ScriptSegment, parse_srt_file, embedded_subtitles
import script_quality as quality
import studio_models as models
import studio_voice7 as voice
import studio_server as srv
import subtitle_engine as subs
import tts_omnivoice as tts
from review_timeline import Timeline, TimelineCut
from board_import import read_board


class Studio7(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = ReviewConfig(
            input_video=self.root / "phim.mp4",
            output_dir=self.root,
            grounded=True,
            ai_audit=True,
            llm=LLMConfig(api_key="test"),
        )
        self.cfg.input_video.touch()
        p = patch.object(srv, "ROOT", self.root)
        p.start()
        self.addCleanup(p.stop)
        self.c = TestClient(srv.app, base_url="http://127.0.0.1", headers={"x-studio": "4"})
        self.pid = "5" * 32
        self.p = self.root / self.pid
        self.p.mkdir()
        self.lines = [
            ScriptSegment(1, [1], "An kéo cửa rồi bước vào trong nhà.", 2, editorial=dict(evidence="An kéo cửa")),
            ScriptSegment(2, [2], "An chạy.", 1, editorial=dict(evidence="An chạy")),
        ]
        self.script = ReviewScript("Phim", "vi", 4, "donghua_3d", self.lines)
        self.clips = {
            1: dict(clip_index=1, visual_description="An kéo cửa rồi bước vào trong nhà.", max_words=14),
            2: dict(clip_index=2, visual_description="An chạy ra khỏi nhà rồi lên xe.", max_words=14),
        }

    def test_catalog_matches_vendor(self):
        file = next((Path(srv.BASE) / "vendor").glob("*.whl"))
        with zipfile.ZipFile(file) as z:
            for model, name, n in [(voice.TURBO, "turbo", 25), (voice.NANO, "nano", 11)]:
                raw = json.loads(z.read("vieneu/assets/voices_v3_" + name + ".json"))
                self.assertEqual(set(raw["presets"]), set(voice.CATALOG[model]))
                self.assertEqual(len(voice.CATALOG[model]), n)
        profiles = models.catalog()["genre_voices"]
        self.assertTrue(
            all(
                x["cit_voice"] in voice.CATALOG[voice.TURBO] and 500 <= x["pause_ms"] <= 1000
                for x in profiles.values()
            )
        )
        self.assertEqual(len(set(v["cit_voice"] for v in profiles.values())), len(profiles))

    def test_cit_api_uses_desktop_clone_id(self):
        health = Mock(ok=True)
        health.json.return_value = dict(status="ok", engine="Turbo")
        names = Mock()
        names.json.return_value = [dict(id="myvoice", isCloned=True, name="ABC")]
        with patch("tts_omnivoice.requests.get", side_effect=[health, names]):
            data = tts.list_cit_voices()
        self.assertTrue(data["voices"][0]["cloned"])
        self.assertEqual(data["voices"][0]["id"], "myvoice")
        self.assertEqual(data["engine"], "Turbo")

    def test_clone_is_explicit(self):
        with self.assertRaises(ValueError):
            models.voice(dict(voice_provider="vieneu_clone"), "a.wav")
        cfg = models.voice(dict(voice_provider="vieneu_clone", consent=True), "a.wav")
        self.assertEqual(cfg.ref_audio, "a.wav")
        self.assertIsNone(models.voice(dict(voice_provider="vieneu_tts", voice="Hải Đăng"), "a.wav").ref_audio)
        with self.assertRaises(ValueError):
            models.voice(dict(voice_provider="vieneu_tts", voice="Tên chưa cài"))
        with self.assertRaises(ValueError):
            models.voice(dict(voice_provider="external"))

    def test_short_reference_no_unwanted_whisper(self):
        buf = io.BytesIO()
        sf.write(buf, np.sin(np.arange(4 * 24000) * 0.03) * 0.4, 24000, format="WAV")
        with patch("script_generator.transcribe_reference_audio") as m:
            res = self.c.post("/api/audio?kind=clone", files={"file": ("a.wav", buf.getvalue())})
            m.assert_not_called()
        self.assertEqual(res.status_code, 200, res.text)
        dv = self.c.post(
            "/api/default-voice",
            json=dict(voice_provider="vieneu_clone", voice_model=voice.NANO, consent=True, ref=res.json()["file"]),
        )
        self.assertEqual(dv.status_code, 200, dv.text)
        self.assertEqual(self.c.get("/api/init").json()["defaults"]["voice_model"], voice.NANO)

    def test_names_only_tts_changes_reading(self):
        rows, spoken = quality.lexicon("王林 | Vương Lâm\n五条悟 | Gojo | Gô jô")
        written = quality.canonical("王林 gặp 五条悟.", rows)
        self.assertEqual(written, "Vương Lâm gặp Gojo.")
        self.assertEqual(quality.substitute(written, spoken), "Vương Lâm gặp Gô jô.")
        self.assertEqual(quality.substitute("Anh An lên đường.", {"An": "A nờ"}), "Anh A nờ lên đường.")
        with self.assertRaises(ValueError):
            quality.lexicon("王林 | Vương Lâm\n王林 | Vương Minh")

    def test_transliteration_backed_by_quote(self):
        raw = [dict(name="Vương Lâm", source_name="王林", evidence="王林来了")]
        self.assertEqual(quality.grounded_cast(raw, "王林来了！", [])[0]["name"], "Vương Lâm")
        self.assertEqual(quality.grounded_cast(raw, "李四来了", []), [])

    def test_edit_only_failed_sentence(self):
        responses = [
            dict(reviews=[dict(id=1, ok=True), dict(id=2, ok=True)]),
            dict(reviews=[dict(id=2, ok=False, reason="Cụt", replacement="An chạy ra khỏi nhà rồi lên xe.")]),
        ]
        fn = Mock(side_effect=responses)
        notes = {}
        quality.audit(self.cfg, self.lines, self.clips, notes, None, fn)
        self.assertEqual(fn.call_count, 2)
        self.assertEqual([s["id"] for s in json.loads(fn.call_args.args[2])["lines"]], [2])
        self.assertEqual(self.lines[0].narration_text, "An kéo cửa rồi bước vào trong nhà.")
        self.assertEqual(self.lines[1].narration_text, "An chạy ra khỏi nhà rồi lên xe.")
        self.assertEqual([x["status"] for x in notes["audit"]], ["Đạt", "Đã viết lại"])

    def test_unverified_edits_rejected(self):
        self.lines[1].editorial["evidence"] = "Một hành động bịa"
        fn = Mock(
            return_value=dict(
                reviews=[dict(id=1, ok=True), dict(id=2, ok=False, replacement="An chạy ra khỏi nhà rồi lên xe.")]
            )
        )
        quality.audit(self.cfg, self.lines, self.clips, self.script.notes, None, fn)
        self.assertEqual(self.lines[1].narration_text, "An chạy.")
        self.assertEqual(self.script.notes["audit"][1]["status"], "Chờ duyệt")

    def test_retry_bounded_on_model_failure_and_cancel(self):
        fn = Mock(side_effect=TimeoutError())
        quality.audit(self.cfg, self.lines, self.clips, self.script.notes, None, fn)
        self.assertEqual(fn.call_count, 1)
        self.assertTrue(all(x["status"] == "Chờ duyệt" for x in self.script.notes["audit"]))
        with self.assertRaises(RenderCancelledError):
            quality.audit(self.cfg, self.lines, self.clips, {}, None, Mock(side_effect=RenderCancelledError()))

    def test_multilingual_language_selection(self):
        tracks = [
            dict(index=i, codec_name="subrip", tags=dict(language=l)) for i, l in enumerate(["vie", "jpn", "chi"])
        ]
        for lang, index in [("auto", 0), ("zh", 2), ("ja", 1)]:

            def extract(cmd, **kwargs):
                self.assertEqual(cmd[cmd.index("-map") + 1], f"0:{index}")
                Path(cmd[-1]).write_text("1\n00:00:00,000 --> 00:00:01,000\n王林\n", encoding="utf8")

            with (
                patch("subprocess.run", return_value=Mock(stdout=json.dumps(dict(streams=tracks)))),
                patch("config.run_cancellable_subprocess", side_effect=extract),
            ):
                self.assertEqual(
                    embedded_subtitles(self.cfg.input_video, self.root, prefer=lang)[0]["text"], "王林"
                )

    def test_external_alignment_and_mismatch(self):
        cues = [dict(start=0.2, end=1, text="王林来了。"), dict(start=2, end=3, text="快走！")]
        self.assertEqual(voice.match_lines(["王林来了！", "快走。"], cues, 3), [(0.2, 1.0), (2.0, 3.0)])
        with self.assertRaises(ValueError):
            voice.match_lines(["A different sentence."], cues, 4)
        cues[1]["start"] = 0.4
        with self.assertRaises(ValueError):
            voice.match_lines(["王林来了", "快走"], cues, 3)
        self.assertEqual(tts._split_sentences_for_pacing("走吧！本当？好。"), ["走吧！", "本当？", "好。"])

    def test_cue_clocks_and_partial_translation(self):
        for seg in self.lines:
            seg.actual_audio_sec = 2
            seg.sub_timings = [dict(text=seg.narration_text, start_offset=0, end_offset=1.5)]
        with patch(
            "subtitle_engine._call_llm_json",
            side_effect=[
                dict(translations=["开门", ""]),
                dict(translations=["跑出去"]),
                dict(translations=["ドアを開けた", "走った"]),
            ],
        ) as fn:
            result = subs.generate_multilingual_subtitles(
                self.script, SubtitleConfig(primary_lang="vi", extra_langs=["zh", "ja"]), self.cfg.llm, self.root
            )
        self.assertEqual(len(json.loads(fn.call_args_list[1].args[2])["segments"]), 1)
        for lang in ["vi", "zh", "ja"]:
            self.assertEqual([(x["start"], x["end"]) for x in parse_srt_file(result[lang])], [(0, 1.5), (2, 3.5)])

    def test_upload_uses_output_clock_and_keeps_previous_on_failure(self):
        seg = self.lines[0]
        seg.actual_audio_sec = 2
        seg.pause_ms = 500
        self.script.segments = [seg]
        tl = Timeline("source", "voice", 5, self.script, [TimelineCut(1, 1, 1, 0, 2.3, "test")], [])
        tl.save(self.p / "timeline.json")
        srv.write_json(self.p / "state.json", dict(spans=[[0, 2]], files=["old"]))

        def send(n):
            buf = io.BytesIO()
            sf.write(buf, 0.3 * np.sin(np.arange(n) * 0.05), 24000, format="WAV")
            return self.c.post(
                f"/api/project/{self.pid}/segment-voice?sid=1", files={"file": ("rec.wav", buf.getvalue())}
            )

        res = send(40800)
        self.assertEqual(res.status_code, 200, res.text)
        first = (self.p / "timeline.json").read_bytes()
        seg = Timeline.load(self.p / "timeline.json").script.segments[0]
        self.assertEqual(sf.info(seg.audio_path).frames, 48000)
        self.assertTrue(seg.sub_timings[0]["end_offset"] < 2)
        self.assertFalse(srv.state(self.p)["files"])
        self.assertEqual(send(140000).status_code, 400)
        self.assertEqual((self.p / "timeline.json").read_bytes(), first)

    def test_import_generated_not_bundled_episode(self):
        board = {
            "scenes": [
                dict(
                    source_file="phim.mp4",
                    narration="An bước vào phòng.",
                    source_in_ms=i * 4000,
                    source_out_ms=i * 4000 + 3500,
                )
                for i in range(93)
            ]
        }
        sc, clips, _ = read_board(board, self.cfg, 380)
        self.assertEqual(len(sc.segments), 93)
        self.assertEqual(len(clips), 93)
        board["scenes"][3]["source_file"] = "khac.mp4"
        with self.assertRaises(ValueError):
            read_board(board, self.cfg, 380)

    def test_review_cached_without_scanning_again(self):
        srv.write_json(
            self.p / "state.json", dict(id=self.pid, name="test", original="phim.mp4", subs=False, target=4)
        )
        srv.write_json(self.p / "scene_evidence.json", self.clips)
        self.script.notes["grounded"] = True
        srv.draft(self.p, self.script)
        (self.p / "input.srt").write_text("test")
        reply = dict(
            reviews=[dict(id=1, ok=True), dict(id=2, ok=False, replacement="An chạy ra khỏi nhà rồi lên xe.")]
        )
        with patch("script_generator._call_llm_json", return_value=reply):
            srv.single(
                self.p,
                dict(writer="gemini", writer_key="test", voice_provider="external"),
                "review_saved",
                lambda *_: None,
                None,
            )
        saved = srv.project(self.p)
        self.assertTrue((self.p / "kich_ban_chi_tiet.txt").exists())
        self.assertEqual(saved["lines"][1], "An chạy ra khỏi nhà rồi lên xe.")
        self.assertIn("input.srt", [x["name"] for x in saved["draft"]])
        self.assertTrue(list((self.p / "lich_su").glob("*.json")))

    def test_install_references_application_directory_and_vendored_core(self):
        import time, sys

        fake = Mock(stdout=[], wait=Mock(return_value=0))
        with (
            patch.object(srv, "_inspect_system_deps", return_value=dict(items=[])),
            patch.object(srv.subprocess, "Popen", return_value=fake) as call,
        ):
            response = self.c.post("/api/system/install", json={"target": "vieneu"})
            job = srv._install_jobs[response.json()["id"]]
            for i in range(80):
                if job["done"]:
                    break
                time.sleep(0.02)
            self.assertTrue(job["ok"], job)
            self.assertEqual(call.call_count, 2)
            self.assertEqual(call.call_args.args[0][0], sys.executable)
            self.assertEqual(call.call_args.kwargs["cwd"], srv.BASE)
            self.assertTrue(Path(call.call_args_list[0].args[0][-1]).is_file())
            self.assertEqual(Path(call.call_args.args[0][-1]), srv.BASE / "requirements.txt")

    def test_previews_packaged(self):
        data = self.c.get("/api/init").json()
        self.assertEqual(set(data["genre_voices"]), set(data["genre_samples"]))
        for genre in data["genre_voices"]:
            r = self.c.get("/web/mau_" + genre + ".mp3")
            self.assertEqual(r.status_code, 200)
            self.assertGreater(len(r.content), 8000)
