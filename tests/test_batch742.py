"""Regression coverage for stage 1A/1B, evidence, offline OCR and source-preserving exports."""

import os, sys, unittest, threading, tempfile, json, subprocess, shutil, io
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import studio_server as host, batch741 as batch, editing742 as edit, screen742, movie742, viet742, providers742
from subtitle_workbench739 import Workbench, parse_subtitles
from PIL import Image
from vse_fast734 import SampleReader, sample_intervals


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        h = patch.object(host, "ROOT", self.root)
        h.start()
        self.addCleanup(h.stop)
        self.stop = threading.Event()
        self.c = TestClient(host.app, base_url="http://127.0.0.1", headers={"X-Studio": "4"})
        self.addCleanup(self.c.close)

    def project(self, idx, words):
        p = self.root / f"{idx:032x}"
        p.mkdir()
        f = p / "Film_Kyoufu Collector Tập 1 VietSub HD - Animet.mp4"
        f.write_bytes(b"stub")
        host.write_json(
            p / "state.json",
            dict(
                id=p.name,
                name=f.stem,
                original=f.name,
                seconds=50.0,
                settings={},
                subs="",
                target=10,
                workflow="vietsub",
            ),
        )
        Workbench(host).import_rows(
            p,
            [dict(start=i * 2, end=i * 2 + 1.2, text=s) for i, s in enumerate(words)],
            source_language="auto",
        )
        return p

    def make(self, paths, **kw):
        return batch.create(dict(ids=[p.name for p in paths], opts=dict(mode="vietsub", music=False, **kw)))

    def test_legacy_vse_timeout_falls_back_to_direct_raster(self):
        import subtitle732

        p = self.project(1, ["Mở cửa đi!"])
        src = p / host.state(p)["original"]
        target = [dict(start=1, end=2.0, text="Cậu ở đây à?")]
        with patch("cpu738.enabled", return_value=False), patch(
            "subtitle732.run_vse", side_effect=TimeoutError("VSE quá thời gian")
        ), patch("screen742.acquire", return_value=(target, "OCR trực tiếp")) as direct:
            res = subtitle732.extract(
                src,
                p,
                50,
                dict(subtitle_mode="screen", subtitle_ocr="vse", _prefer_screen742=True),
                speech_fn=None,
                embedded_fn=None,
            )
        self.assertTrue(res["complete"])
        self.assertEqual(res["primary_kind"], "screen")
        self.assertEqual(direct.call_count, 1)

    def test_vietsub_filename_prefers_vietnamese_screen_over_foreign_track(self):
        import subtitle732

        p = self.project(1, ["Mở cửa đi!"])
        src = p / host.state(p)["original"]
        target = [dict(start=1, end=2.0, text="Cậu ở đây à?")]
        embedded = lambda *args: [dict(start=1, end=2.0, text="何ですか", language="ja")]
        with patch("cpu738.enabled", return_value=False), patch(
            "screen742.acquire", return_value=(target, "OCR trực tiếp")
        ):
            res = subtitle732.extract(
                src,
                p,
                50,
                dict(
                    subtitle_mode="auto",
                    subtitle_ocr="smart",
                    subtitle_embedded_lang="auto",
                    _prefer_screen742=True,
                ),
                speech_fn=None,
                embedded_fn=embedded,
            )
        self.assertTrue(res["complete"])
        self.assertEqual(res["primary_kind"], "screen")
        self.assertIn("Cậu ở đây", res["primary"].read_text(encoding="utf-8"))

    def test_filename(self):
        self.assertEqual(
            movie742.title_from_filename("Film_Kyoufu Collector Tập 1 VietSub HD - Animet.mp4"),
            "Kyoufu Collector",
        )
        self.assertEqual(movie742.title_from_filename("Film_Người_Lạ.S02E11.1080p.mkv"), "Người Lạ")
        self.assertEqual(movie742.episode("X - Tập 09 Vietsub.mp4", 1), 9)

    def test_offline_information(self):
        r = self.c.post("/api/lookup742", json={"provider": "local", "title": "Kyoufu Collector"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Fushigi Senno", r.json()["fields"]["characters"])
        self.assertGreater(len(r.json()["refs"]), 1)

    def test_search_rejects_unverified_and_ambiguous(self):
        for obj, refs in [
            ({"title": "A", "ambiguous": False}, []),
            ({"title": "B", "ambiguous": False}, ["https://example.com"]),
            ({"title": "A", "ambiguous": True}, ["https://example.com"]),
        ]:
            with patch("movie742.gemini", return_value=(obj, refs)), self.assertRaises(ValueError):
                movie742.lookup("A", "gemini")

    def test_lookup_openai_citation_and_google(self):
        raw = json.dumps({"title": "Film A", "ambiguous": False, "country": "Nhật Bản"})
        with patch(
            "providers742.post",
            return_value={
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": raw,
                                "annotations": [{"type": "url_citation", "url": "https://example.org"}],
                            }
                        ],
                    }
                ]
            },
        ):
            self.assertEqual(movie742.lookup("Film A", "openai")["fields"]["country"], "Nhật Bản")
        with patch(
            "providers742.post",
            return_value={
                "candidates": [
                    {
                        "content": {"parts": [{"text": raw}]},
                        "groundingMetadata": {
                            "groundingChunks": [{"web": {"uri": "https://example.org/movie"}}]
                        },
                    }
                ]
            },
        ) as post:
            self.assertEqual(movie742.lookup("Film A", "gemini")["refs"], ["https://example.org/movie"])
            self.assertIn("tools", post.call_args.args[3])

    def test_no_cloud_permission_and_keep_original(self):
        p = self.project(1, ["日本語です。"])
        z = self.make([p])
        with patch("providers742.post", side_effect=AssertionError("must not call")):
            batch.run(z, 4, self.stop)
            self.assertEqual(z["status"], "error")
            self.assertEqual(z["stage"], 1)
            self.assertTrue(batch.data(z, p, "raw")["cues"])
            self.assertFalse(batch.data(z, p, 1))
            self.assertFalse(batch.work(z, p, 2).exists())
            resp = self.c.get("/api/batches741/" + z["id"] + "/detail/" + p.name).json()
            self.assertIn("日本語", self.c.get(resp["raw_url"]).content.decode("utf-8-sig"))

    def test_all_raw_before_full_translation_and_edit(self):
        paths = [self.project(n, ["急いで！", "わかった。"]) for n in (1, 2)]
        z = self.make(paths, cloud_sub=True)
        calls = []

        def fake(url, env, header, payload):
            self.assertTrue(all(batch.data(z, p, "raw")["cues"] for p in paths))
            raw = payload["contents"][0]["parts"][1]["text"]
            self.assertEqual([c["text"] for c in parse_subtitles(raw)], ["急いで！", "わかった。"])
            calls.append(raw)
            got = {"translations": [dict(id=1, text="Nhanh lên!"), dict(id=2, text="Hiểu rồi.")]}
            return {
                "candidates": [dict(finishReason="STOP", content=dict(parts=[dict(text=json.dumps(got))]))]
            }

        with patch("providers742.post", side_effect=fake):
            batch.run(z, 1, self.stop)
            self.assertEqual(z["status"], "paused", z["message"])
            p = paths[0]
            val = batch.data(z, p, 1)
            self.assertEqual(val["language"], "vi")
            self.assertEqual(val["cues"][1]["start"], 2.0)
            val["cues"][0]["source"] = "Mau lên!"
            batch.edit(z, p, dict(kind="source", value=val["cues"], revision=val["revision"], rev=z["rev"]))
            batch.run(z, 1, self.stop)
            self.assertEqual(batch.data(z, p, 1)["cues"][0]["source"], "Mau lên!")
            self.assertEqual(batch.data(z, p, "raw")["cues"][0]["source"], "急いで！")
            self.assertEqual(len(calls), 2)

    def test_wrong_id_or_language_not_accepted(self):
        for i, result in enumerate(
            ([{"id": 2, "text": "Đúng rồi."}], [{"id": 1, "text": "行きます！"}], []), 1
        ):
            p = self.project(i, ["待って！"])
            z = self.make([p], cloud_sub=True)
            with patch("viet742.gemini", return_value=({"translations": result}, [])):
                batch.run(z, 1, self.stop)
                self.assertEqual(z["status"], "error")
                self.assertFalse(batch.data(z, p, 1))

    def test_long_input_whole_document_in_every_call(self):
        src = [dict(id=str(i), start=i * 2, end=i * 2 + 1, source="日本語です。") for i in range(321)]
        docs = []

        def fake(prompt, document, stop):
            docs.append(document)
            idx = json.loads(prompt.split("Số câu cần trả: ")[1].split("\n")[0])
            return {"translations": [dict(id=i, text="Lời kể tiếng Việt.") for i in idx]}, []

        with patch("viet742.gemini", side_effect=fake):
            result = viet742.full_file(
                src, batch.settings(dict(cloud_sub=True)), self.root, self.stop, None, list(range(1, 322))
            )
        self.assertEqual(len(result), 321)
        self.assertEqual(len(docs), 2)
        self.assertEqual(docs[0], docs[1])
        self.assertEqual(len(parse_subtitles(docs[0])), 321)

    def test_failed_raw_prevents_translation(self):
        p1 = self.project(1, ["こんにちは"])
        p2 = self.project(2, ["こんにちは"])
        z = self.make([p1, p2], cloud_sub=True)
        old = batch.get_source

        def fail(b, p, *a):
            if p == p2:
                raise RuntimeError("simulate OCR failure")
            return old(b, p, *a)

        with patch("batch741.get_source", side_effect=fail), patch("viet742.gemini") as api:
            batch.run(z, 1, self.stop)
            self.assertEqual(z["status"], "error")
            self.assertFalse(api.called)
            self.assertFalse(batch.data(z, p1, 1))
            self.assertEqual(z["rows"][0]["done"], 0)

    def test_old_batch_migrates_without_accepting_foreign(self):
        p = self.project(1, ["確認します"])
        z = self.make([p])
        z.pop("schema")
        z["opts"]["translation"] = "original"
        z["ticket"] = "old"
        z["rows"][0]["done"] = 7
        batch.save(z)
        new = batch.load(z["id"])
        self.assertFalse(new["ticket"])
        self.assertEqual(new["opts"]["translation"], "gemini")
        self.assertEqual(new["rows"][0]["done"], 0)

    def test_vietnamese_label_and_short_word_not_sent(self):
        p = self.project(1, ["Tôi đang ở đây.", "Ừ", "次回予告", "[Music]"])
        z = self.make([p])
        with patch("providers742.post") as api:
            batch.run(z, 1, self.stop)
            self.assertFalse(api.called)
            self.assertEqual(
                [r["source"] for r in batch.data(z, p, 1)["cues"]],
                ["Tôi đang ở đây.", "Ừ", "Giới thiệu tập sau", "[Nhạc]"],
            )

    def test_rewrite_permission_timing_quote(self):
        lines = [dict(a=3, b=7, text="Cậu mở cửa.", evidence="Cậu mở cửa.")]
        opts = batch.settings({"rewrite": "ollama"})
        with self.assertRaises(ValueError):
            edit.rewrite(lines, opts, self.root, {}, self.stop, print)
        opts["permission"] = True
        with patch(
            "editing742.generate", return_value=dict(lines=["Cậu nói “Tôi đi đây”."])
        ), self.assertRaises(ValueError):
            edit.rewrite(lines, opts, self.root, {}, self.stop, print)
        with patch("editing742.generate", return_value=dict(lines=["Cậu đẩy cửa ra."])):
            result = edit.rewrite(lines, opts, self.root, {}, self.stop, lambda *a: None)
            self.assertEqual((result[0]["a"], result[0]["b"]), (3, 7))

    def test_plain_and_srt_script(self):
        cues = edit.draft("Tôi lên đường.\nCậu chờ ở đây nhé.", 10)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[-1]["end"], 10)
        self.assertEqual(edit.draft("1\n00:00:03,000 --> 00:00:04,000\nTôi đi nhé.", 10)[0]["start"], 3)

    def test_real_storyboard_and_copy(self):
        files = []
        for color in ["#234242", "#a53212"]:
            buf = io.BytesIO()
            Image.new("RGB", (320, 180), color).save(buf, format="PNG")
            files.append(("images", (color + ".png", buf.getvalue(), "image/png")))
        ans = self.c.post(
            "/api/storyboard742",
            files=files,
            data=dict(title="Hành trình", script="Lan mở cửa.\nBên ngoài trời đã tối."),
        )
        self.assertEqual(ans.status_code, 200, ans.text[:350])
        p = host.folder(ans.json()["id"])
        z = self.make([p], format="copy", permission=True)
        batch.run(z, 7, self.stop)
        self.assertEqual(z["status"], "ready", z["message"])
        batch.run(z, 8, self.stop)
        self.assertEqual(z["status"], "done", z["message"])
        film = host.ROOT / next(
            x["url"].removeprefix("/media/") for x in z["files"] if x["name"].endswith(".mkv")
        )

        def video_hash(path):
            return subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-map",
                    "0:v:0",
                    "-f",
                    "hash",
                    "-hash",
                    "sha256",
                    "-",
                ]
            )

        self.assertEqual(video_hash(film), video_hash(p / ans.json()["original"]))
        self.assertEqual(len(batch.data(z, p, 6)["cues"]), 2)

    def test_tail_frame_real(self):
        src = self.root / "tail.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=blue:s=96x64:d=3.03:r=24",
                "-threads",
                "2",
                "-c:v",
                "libx264",
                str(src),
            ],
            check=True,
        )
        timing = sample_intervals(3 + 1 / 24, "auto")
        self.assertEqual(len(timing), 7)
        reader = SampleReader(src, timing, 30, 96, 64)
        try:
            self.assertEqual(reader.get(3.001).shape, (34, 96, 3))
        finally:
            reader.close()
        reader = SampleReader(src, sample_intervals(5, "auto"), 30, 96, 64)
        try:
            with self.assertRaises(RuntimeError):
                reader.get(0.1)
        finally:
            reader.close()


if __name__ == "__main__":
    unittest.main()
