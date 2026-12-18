import json, tempfile, unittest, threading, shutil, time, subprocess, zipfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import studio_server as host
import audit741 as a
import batch741 as b
import output741 as out
from subtitle_workbench739 import Workbench, parse_subtitles


def cue(x, y, t):
    return dict(start=x, end=y, text=t)


class Edges(unittest.TestCase):
    def test_end_not_eof(self):
        rows = [
            cue(0, 1, "Ừ"),
            cue(5, 8, "Bí mật nằm ở đâu?"),
            cue(74, 76, "Credits"),
            cue(81, 82, "次回予告"),
            cue(83, 84, "Harry"),
            cue(85, 86, "再见"),
            cue(91, 95, "Tôi vẫn còn sống."),
        ]
        report = a.audit(rows, 100, "vi", neighbors=([], rows[-1:]))
        self.assertTrue(any(x["index"] == 6 and "ngoại ngữ" in x["reason"] for x in report["issues"]))
        cuts = [(x["start"], x["end"]) for x in report["candidates"] if x["cut"]]
        kept = a.filtered(rows, 100, cuts)
        self.assertIn(rows[0], kept)
        self.assertIn(rows[-1], kept)
        self.assertIn(rows[4], kept)
        self.assertIn(rows[5], kept)
        self.assertFalse(
            any(c["cut"] for c in a.audit([cue(3, 4, "Nhạc"), cue(10, 11, "Ừ")], 15, "vi")["candidates"])
        )
        self.assertNotIn(rows[3], kept)
        self.assertFalse(any(y >= 90 for _, y in cuts))
        self.assertTrue(any("kết mở" in x["reason"] for x in report["candidates"]))

    def test_music_chapter_protects_dialogue(self):
        song = [(80, 100, "Nhạc")]
        chs = [(79, 100, "Chương ending")]
        rows = [cue(1, 4, "Mở đầu."), cue(90, 93, "Đợi đã!")]
        for mode in (True, False):
            rep = a.audit(rows, 100, "vi", chapters=chs, music=song, review=mode)
            self.assertFalse(any(x["cut"] for x in rep["candidates"]))
        self.assertTrue(
            any(x["cut"] for x in a.audit(rows[:1], 100, "vi", chapters=chs, music=song)["candidates"])
        )

    def test_restore_and_validate(self):
        self.assertEqual(a.validate_zones([[5, 8], [6, 11]], 20), [[5, 11]])
        for x in [[[-1, 2]], [[0, 20]], [[10, 9]], [[1, float("nan")]]]:
            with self.assertRaises(ValueError):
                a.validate_zones(x, 20)

    def test_ass_text(self):
        text = out.ass(
            [cue(1, 3, "Dũng chạy đến rồi!")], b.settings({"color": "#ffaa22", "background": True}), 1280, 720
        )
        self.assertIn("&H0022aaff", text)
        self.assertIn("Dũng chạy đến rồi!", text)

    def test_dialogue_priority(self):
        from route740 import features

        f = lambda t: features({"dialogue_context": t, "duration_sec": 10}, [])[0]
        self.assertGreater(f("Lan phát hiện bí mật nên quyết định cứu bạn."), f("Vâng"))

    def test_foreign_and_timing(self):
        r = a.audit([cue(1, 2, "Tôi trở về."), cue(1.9, 2.1, "hello"), cue(2.3, 2.7, "Ừ")], 30, "vi")
        self.assertIn("Chồng mốc", r["issues"][0]["reason"])
        self.assertFalse(any(x["cut"] for x in r["candidates"]))


class Batch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        mock = patch.object(host, "ROOT", self.root)
        mock.start()
        self.addCleanup(mock.stop)
        self.c = TestClient(host.app, base_url="http://127.0.0.1", headers={"X-Studio": "4"})
        self.addCleanup(self.c.close)
        self.paths = []
        for i in range(3):
            p = self.root / f"{i+1:032x}"
            p.mkdir()
            (p / "source.mp4").write_bytes(b"video")
            host.write_json(
                p / "state.json",
                dict(
                    id=p.name,
                    original="source.mp4",
                    seconds=12.0,
                    size="320 × 180",
                    name=f"Tập {i+1}",
                    target=6.0,
                    settings={},
                    subs="",
                    workflow="vietsub",
                ),
            )
            self.paths.append(p)
            Workbench(host).import_rows(
                p,
                [cue(1, 3, f"Tôi tìm thấy thứ {i+1}."), cue(7, 10, "Chúng ta về thôi.")],
                source_language="vi",
            )
        self.b = b.create(
            dict(
                ids=[p.name for p in self.paths],
                opts={"mode": "vietsub", "format": "srt", "music": False, "source_language": "vi"},
            )
        )
        self.url = f"/api/batches741/{self.b['id']}"

    def test_barrier_retry_and_cache(self):
        events = []
        failed = self.paths[1]

        def inspect(video, rows, duration, opt, neighbors, stop, p):
            self.assertTrue(all(b.work(self.b, q, 1).is_file() for q in self.paths))
            events.append(p.name)
            if p == failed:
                raise ValueError("Lỗi giả lập tập 2")
            return dict(candidates=[], issues=[], note="")

        stop = threading.Event()
        with patch("audit741.perform", side_effect=inspect), patch(
            "workflows739.extract", side_effect=AssertionError("Không nhận dạng lại")
        ):
            b.run(self.b, 4, stop)
            self.assertEqual(self.b["status"], "error")
            self.assertEqual(self.b["stage"], 2)
            self.assertEqual(self.b["rows"][1]["status"], "error")
            self.assertEqual(len(events), 3)
            self.assertFalse(any(b.work(self.b, q, 3).exists() for q in self.paths))
            self.assertTrue(b.work(self.b, self.paths[2], 2).exists())
            failed = None
            b.run(self.b, 4, stop)
            self.assertEqual(self.b["status"], "paused", self.b["message"])
            self.assertEqual(len(events), 4)
            self.assertEqual(events[-1], self.paths[1].name)
            self.assertTrue(all(r["steps"]["1"]["cache"] for r in self.b["rows"]))
            self.assertTrue(all(b.work(self.b, q, 4).exists() for q in self.paths))

    def test_approval_required_and_revision(self):
        v = self.c.post(self.url + "/run", json={"end": 8, "rev": self.b["rev"]})
        self.assertGreaterEqual(v.status_code, 400)
        self.assertEqual(self.c.post(self.url + "/save", json={"rev": 0}).status_code, 409)
        self.assertGreaterEqual(
            self.c.post(self.url + "/save", json={"rev": 1, "ids": [self.paths[1].name] * 2}).status_code, 400
        )

    def test_untouched_translation_cache(self):
        p = self.paths[0]
        o = b.settings({})
        raw = Workbench(host).load(p)["cues"]
        seen = []

        def translate(items, *args):
            seen.extend(x["source"] for x in items)
            return [{"id": c["id"], "text": "Dịch " + c["source"]} for c in items]

        with patch("batch741.translate_ollama", side_effect=translate):
            b.translate(raw, "ja", o, p, lambda *x: None, threading.Event())
            raw[1]["source"] = "khác"
            b.translate(raw, "ja", o, p, lambda *x: None, threading.Event())
        self.assertEqual(len(seen), 3)
        self.assertEqual(seen[-1], "khác")

    def test_refresh_one_and_voice_change(self):
        import workflows739

        with patch("workflows739.extract", return_value={"partial": False}) as engine:
            b.run(self.b, 1, threading.Event())
            self.assertEqual(engine.call_count, 0)
            b.run(self.b, 1, threading.Event(), self.paths[1].name)
            self.assertEqual(engine.call_count, 1)
            b.update(self.b, {"opts": {"speed": 1.2}})
            b.run(self.b, 1, threading.Event())
            self.assertEqual(engine.call_count, 1)

    def test_separate_hashtag_and_tags(self):
        b.edit(
            self.b,
            self.paths[0],
            dict(
                rev=self.b["rev"],
                kind="meta",
                value=dict(
                    title="Một", hook="Lan", description="Dẫn truyện", tags="Lan, phim", hashtags="#Lan"
                ),
            ),
        )
        meta = self.b["edits"][self.paths[0].name]["meta"]
        self.assertNotEqual(meta["tags"], meta["hashtags"])
        self.assertNotIn(self.paths[1].name, self.b["edits"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
    def test_real_embedded_all_then_reuse_and_sync(self):
        # No external model or network required.
        ids = []
        for i in range(2):
            f = self.root / f"film{i}.mkv"
            s = self.root / f"film{i}.srt"
            s.write_text(
                f"1\n00:00:00,100 --> 00:00:01,300\nLan đã đến tập {i+1}.\n\n2\n00:00:02,500 --> 00:00:03,500\nChờ em với!\n",
                encoding="utf8",
            )
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=320x180:d=4:r=24",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=350:d=4",
                    "-i",
                    str(s),
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-map",
                    "2:s",
                    "-metadata:s:s:0",
                    "language=vie",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-c:a",
                    "aac",
                    "-c:s",
                    "srt",
                    str(f),
                ],
                check=True,
            )
            r = self.c.post(
                "/api/workbench/media?workflow=vietsub",
                files={"file": (f.name, f.read_bytes(), "video/x-matroska")},
            )
            self.assertEqual(r.status_code, 200, r.text)
            ids.append(r.json()["id"])
        z = b.create(
            dict(
                ids=ids,
                opts={
                    "mode": "vietsub",
                    "source_language": "vi",
                    "translation": "original",
                    "resize": 360,
                    "combined": True,
                    "original": 100,
                },
            )
        )
        import workflows739

        stop = threading.Event()
        with patch("workflows739.extract", wraps=workflows739.extract) as ex:
            b.run(z, 1, stop)
            self.assertEqual(z["status"], "paused", z["message"])
            self.assertEqual(ex.call_count, 2)
            b.run(z, 2, stop)
            b.edit(z, host.folder(ids[0]), dict(rev=z["rev"], kind="zones", value=[[0, 0.08], [1.5, 2.25]]))
            b.run(z, 7, stop)
            self.assertEqual(z["status"], "ready", z["message"])
            sample = self.c.get(f"/api/batches741/{z['id']}/proof/{ids[0]}/0?rev={z['rev']}")
            self.assertEqual(sample.status_code, 200, sample.content[:200])
            self.assertIn(b"ftyp", sample.content[:24])
            proxy = self.c.get(f"/api/batches741/{z['id']}/proxy/{ids[0]}?start=0&end=2")
            self.assertEqual(proxy.status_code, 200, proxy.content[:200])
            b.run(z, 8, stop)
            self.assertEqual(z["status"], "done", z["message"])
            self.assertEqual(ex.call_count, 2)
            for f in z["files"]:
                self.assertEqual(self.c.get(f["url"]).status_code, 200)
            f = next(f for f in z["files"] if f["name"].endswith(".srt"))
            text = self.c.get(f["url"]).content.decode("utf-8-sig")
            cues = parse_subtitles(text)
            self.assertEqual(len(cues), 4)
            one = b.data(z, host.folder(ids[0]), 6)
            self.assertAlmostEqual(
                cues[2]["start"],
                one["duration"] + b.data(z, host.folder(ids[1]), 6)["cues"][0]["start"],
                places=3,
            )
            qa = b.data(z, host.folder(ids[0]), 8)["stats"]
            self.assertLessEqual(abs(qa["tracks"]["video"] - qa["tracks"]["audio"]), 0.085)
            file = next(f for f in z["files"] if f["name"].endswith(".mp4"))
            film = self.root / file["url"].removeprefix("/media/")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-xerror", "-i", str(film), "-f", "null", "-"], check=True
            )
            before = film.read_bytes()
            b.edit(
                z,
                host.folder(ids[0]),
                dict(
                    rev=z["rev"],
                    kind="meta",
                    value=dict(
                        title="Tên mới",
                        hook="Đổi ảnh",
                        description="Văn bản mới",
                        tags="Lan, phim",
                        hashtags="#Lan",
                    ),
                ),
            )
            self.assertFalse(z["ticket"])
            self.assertFalse(z["files"])
            b.run(z, 7, stop)
            b.run(z, 8, stop)
            self.assertEqual(z["status"], "done", z["message"])
            self.assertTrue(b.data(z, host.folder(ids[0]), 8)["stats"]["reused_movie"])
            self.assertEqual(
                next(self.c.get(f["url"]).content for f in z["files"] if f["name"].endswith(".mp4")), before
            )
            self.assertIn(
                "Tên mới",
                next(
                    self.c.get(f["url"]).content.decode("utf8")
                    for f in z["files"]
                    if f["name"] == "Tieu_de.txt"
                ),
            )
            self.assertEqual(ex.call_count, 2)

    @unittest.skipUnless(shutil.which("tesseract") and shutil.which("ffmpeg"), "Tesseract required")
    def test_ocr_splice_real(self):
        import repair741

        if (
            "vie"
            not in subprocess.run(
                ["tesseract", "--list-langs"], capture_output=True, text=True
            ).stdout.splitlines()
        ):
            self.skipTest("Vietnamese OCR unavailable")
        p = self.paths[0]
        font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if not font.is_file():
            self.skipTest("Test font not installed")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=960x540:d=12:r=12",
                "-vf",
                f"drawtext=fontfile={font}:text='Cậu nhìn thấy gì?':x=(w-tw)/2:y=453:fontsize=34:fontcolor=white",
                "-threads",
                "1",
                str(p / "source.mp4"),
            ],
            check=True,
        )
        wb = Workbench(host)
        wb.import_rows(
            p, [cue(1, 3, "Dòng trước"), cue(4, 7, "Dòng lỗi"), cue(8, 10, "Dòng sau")], source_language="vi"
        )
        original = wb.load(p)
        n = repair741.splice(
            host,
            p,
            self.b["opts"],
            [2, 2],
            "screen",
            original["revision"],
            threading.Event(),
            lambda *x: None,
        )
        now = wb.load(p)
        self.assertEqual(n, 1)
        self.assertEqual(now["cues"][0], original["cues"][0])
        self.assertEqual(now["cues"][-1], original["cues"][-1])
        self.assertNotEqual(now["cues"][1]["source"], "Dòng lỗi")
        self.assertEqual([now["cues"][1][k] for k in ["start", "end"]], [4, 7])
        print("OCR 741", now["cues"][1]["source"])

    def test_sync_after_script_voice_cut(self):
        p = self.paths[0]
        z = self.b
        z["opts"]["mode"] = "review"

        def put(n, v):
            b.atomic_json(b.work(z, p, n), {"value": v})

        put(2, dict(zones=[[0, 1]], cues=[]))
        lines = [
            dict(id="c1", a=1.0, b=5.0, text="Một câu", evidence="Một câu"),
            dict(id="c2", a=6.0, b=10.0, text="Câu nữa", evidence="Câu nữa"),
        ]
        put(4, dict(lines=lines))
        put(5, dict(rows=[dict(time=1.3), dict(time=1.9)]))
        before = out.timeline(z, p)
        changed = [dict(lines[0], text="Nội dung mới", a=1.5, offset=0.1), lines[1]]
        b.edit(z, p, dict(kind="lines", rev=z["rev"], value=changed))
        put(5, dict(rows=[dict(time=2.7), dict(time=1.9)]))
        after = out.timeline(z, p)
        self.assertEqual(after["cues"][0]["text"], "Nội dung mới")
        self.assertEqual(after["cues"][0]["start"], 0.1)
        self.assertGreater(after["cues"][1]["start"], before["cues"][1]["start"])
        self.assertGreaterEqual(after["parts"][0]["a"], 1.5)

    def test_approval_cannot_use_changed_source(self):
        p = self.paths[0]
        z = self.b
        z["status"] = "ready"
        z["ticket"] = "obsolete"
        b.run(z, 1, threading.Event())
        z["ticket"] = "obsolete"
        z["status"] = "ready"
        b.save(z)
        Workbench(host).import_rows(p, [cue(1, 5, "Nguồn khác")], source_language="vi")
        answer = self.c.get(self.url).json()
        self.assertEqual(answer["status"], "dirty")
        self.assertFalse(answer["ticket"])


if __name__ == "__main__":
    unittest.main()
