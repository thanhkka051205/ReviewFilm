"""Offline acceptance tests. Synthetic inputs only. No real model API access."""

import os, threading, tempfile, json, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
import numpy as np
from fastapi.testclient import TestClient
import batch741 as batch, review744, viet742 as vi, providers742, studio_server as host, shotcraft744 as qc
from subtitle_workbench739 import Workbench, parse_subtitles
from vendor.shotcraft744.audio import analyze


class Batch744(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(host, "ROOT", self.root))
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY="", GEMINI_SUB_MODEL="gemini-3.5-flash-lite"))
        self.enterContext(patch.object(providers742, "_SESSION_KEY", ""))
        self.stop = threading.Event()
        self.c = TestClient(
            host.app, base_url="http://127.0.0.1", headers={"X-Studio": "4"}, client=("127.0.0.1", 2119)
        )
        self.addCleanup(self.c.close)

    def make(self, items, **opts):
        self.paths = []
        for i, words in enumerate(items, 1):
            p = self.root / f"{i:032x}"
            p.mkdir()
            f = p / f"Phim Tập {i}.mp4"
            f.write_bytes(b"stub744")
            host.write_json(
                p / "state.json",
                dict(
                    id=p.name,
                    name=f.stem,
                    original=f.name,
                    seconds=1400.0,
                    settings={},
                    subs="",
                    target=10,
                    workflow="vietsub",
                ),
            )
            Workbench(host).import_rows(
                p,
                [dict(start=2 * j, end=2 * j + 1.4, text=s) for j, s in enumerate(words)],
                source_language="auto",
            )
            self.paths.append(p)
        d = dict(mode="vietsub", translation="auto", cloud_sub=True, music=False, shotcraft744="deep")
        self.b = batch.create(dict(ids=[p.name for p in self.paths], opts={**d, **opts}))
        self.url = "/api/batches741/" + self.b["id"]
        return self.b

    def detail(self, i=0):
        result = self.c.get(self.url + "/detail/" + self.paths[i].name)
        self.assertEqual(result.status_code, 200, result.text[:200])
        return result.json()

    def test_names_repeat_stop_and_confirmed(self):
        raw = dict(
            cues=[
                dict(id=str(i), source=t)
                for i, t in enumerate(
                    ["Natsuna! Natsuna!", "Ừ", "Natsuna!", "Stop! Stop!", "Lan ở đây.", "Minako!"]
                )
            ],
            language="auto",
        )
        names, lang, words, wanted = vi.classify(raw, dict(characters="Minako | bạn"))
        self.assertIn("Natsuna", names)
        self.assertNotIn("Stop", names)
        self.assertEqual(wanted, [4])
        self.assertEqual(words[0], "Natsuna! Natsuna!")

    def test_one_full_episode_and_model(self):
        b = self.make([["日本語です。"] * 389], gemini_model="gemini-3.1-flash-lite")

        def fake(url, env, header, payload):
            self.assertIn("gemini-3.1-flash-lite", url)
            self.assertEqual(len(parse_subtitles(payload["contents"][0]["parts"][1]["text"])), 389)
            text = json.dumps(
                {"translations": [dict(id=i, text=f"Có chuyện gì thế {i}?") for i in range(1, 390)]}
            )
            return {"candidates": [dict(finishReason="STOP", content=dict(parts=[dict(text=text)]))]}

        with patch("providers742.post", side_effect=fake) as model:
            for _ in range(2):
                batch.run(b, 1, self.stop)
            self.assertEqual(b["status"], "paused", b["message"])
            self.assertEqual(model.call_count, 1)
        self.assertEqual(len(self.detail()["source"]["cues"]), 389)
        self.assertEqual(providers742.model(), "gemini-3.5-flash-lite")

    def test_overflow_retains_whole_context(self):
        b = self.make([["急いで", "行こう"]])
        replies = [
            providers742.Overflow(),
            ({"translations": [dict(id=1, text="Đi nào!")]}, []),
            ({"translations": [dict(id=2, text="Nhanh lên!")]}, []),
        ]
        with patch("viet742.gemini", side_effect=replies) as model:
            batch.run(b, 1, self.stop)
            self.assertEqual(b["status"], "paused", b["message"])
            self.assertEqual(model.call_count, 3)
            self.assertEqual(len(set(x.kwargs["document"] for x in model.call_args_list)), 1)

    def test_429_ollama_only_missing(self):
        b = self.make([["こんにちは", "もう一度"]])
        with patch(
            "viet742.gemini",
            side_effect=[
                ({"translations": [dict(id=1, text="Xin chào.")]}, []),
                providers742.Limit743("429"),
            ],
        ), patch("offline736.installed", return_value="id"), patch(
            "batch741.translate_ollama", return_value=[dict(id="c000002", text="Một lần nữa.")]
        ) as oll:
            batch.run(b, 1, self.stop)
            self.assertEqual(b["status"], "paused", b["message"])
            self.assertEqual(len(oll.call_args.args[0]), 1)
            self.assertIn("Ollama", self.detail()["source"]["via"])

    def test_error_episode_editor_and_cache(self):
        b = self.make([["Natsuna! Natsuna!", "待って！"], ["Ừ"], ["Cậu đang đi đâu?"], ["急いで！"]])
        with patch("offline736.installed", return_value=None):
            batch.run(b, 7, self.stop)
            self.assertEqual([r["done"] for r in b["rows"]], [0, 1, 1, 0])
            self.assertFalse(any(batch.work(b, p, 2).exists() for p in self.paths))
            for i in [0, 3]:
                panel = self.detail(i)
                track = panel["track744"]
                self.assertEqual(track["pending"], 1)
                cue = track["cues"][-1]
                cue["checked"] = True
                params = dict(
                    rev=b["rev"],
                    pid=self.paths[i].name,
                    kind="source",
                    value=track["cues"],
                    revision=track["revision"],
                )
                self.assertGreaterEqual(self.c.post(self.url + "/edit", json=params).status_code, 400)
                cue["source"] = "Đợi đã!"
                self.assertEqual(self.c.post(self.url + "/edit", json=params).status_code, 200)
                b = batch.load(b["id"])
            with patch("batch741.get_source", side_effect=AssertionError("no new OCR")):
                batch.run(b, 1, self.stop)
            self.assertEqual(b["status"], "paused", b["message"])
            self.assertTrue(self.detail()["track744"]["cues"][1]["checked"])
            self.assertEqual(self.detail()["track744"]["cues"][1]["original"], "待って！")
            self.assertTrue(b["rows"][1]["steps"]["1"]["cache"])

    def test_detect_ocr_variants_and_restore(self):
        rows = [
            dict(id=str(i), source=s)
            for i, s in enumerate(
                [
                    "Nhìn này. Natsuna! Natsuna!",
                    "Natsuna, ăn đi nào.",
                    "Natsunal Natsuna!",
                    "Natsunah",
                    "Natsunat",
                ]
            )
        ]
        raw = dict(cues=rows, language="vi", origin="OCR trên hình")
        names, _, words, pending = vi.classify(raw, {})
        self.assertEqual(words[2:], ["Natsuna! Natsuna!", "Natsuna", "Natsuna"])
        self.assertEqual(pending, [])
        self.assertIn("Natsuna", names)
        self.assertEqual(rows[2]["source"], "Natsunal Natsuna!")
        self.assertEqual(vi.classify(raw, dict(characters="Natsunah"))[2][3], "Natsunah")
        self.assertEqual(vi.classify(dict(raw, origin="SRT"), {})[2][-1], "Natsunat")
        self.assertEqual(vi.classify(raw, {}, {vi.fingerprint(rows[4]): "Natsunat"})[2][-1], "Natsunat")

    def test_series_names_batch_review_gate(self):
        b = self.make([["Natsuna! Natsuna!"], ["Natsuna!"]])
        self.assertGreaterEqual(
            self.c.post(self.url + "/approve744", json={"rev": b["rev"]}).status_code, 400
        )
        with patch("viet742.gemini", side_effect=AssertionError("known name")):
            batch.run(b, 1, self.stop)
        self.assertEqual(b["status"], "paused", b["message"])
        rep = self.c.post(self.url + "/approve744", json={"rev": b["rev"]})
        self.assertEqual(rep.status_code, 200, rep.text[:200])
        self.assertTrue(self.detail(1)["track744"]["cues"][0]["name744"])
        self.assertTrue(self.detail(1)["track744"]["cues"][0]["checked"])
        self.assertFalse(rep.json()["ticket"])

    def test_743_auto_migration(self):
        b = self.make([["待って！"]], translation="gemini", cloud_sub=False)
        b.update(schema=743, status="error")
        b["opts"].pop("gemini_model")
        batch.save(b)
        z = batch.load(b["id"])
        self.assertTrue(z["opts"]["cloud_sub"])
        self.assertEqual(z["opts"]["translation"], "auto")
        self.assertEqual(z["schema"], 744)

    def test_one_reset_does_not_run_ocr_or_repeat_other_episodes(self):
        b = self.make([["待って"], ["行こう"]])
        with patch(
            "viet742.gemini", return_value=({"translations": [dict(id=1, text="Cậu đi đi!")]}, [])
        ) as model:
            batch.run(b, 1, self.stop)
            body = dict(rev=b["rev"], pid=self.paths[0].name, part="1")
            self.assertEqual(self.c.post(self.url + "/reset744", json=body).status_code, 200)
            self.assertEqual(self.c.post(self.url + "/reset744", json=body).status_code, 409)
            b = batch.load(b["id"])
            with patch("batch741.get_source", side_effect=AssertionError("no OCR")):
                batch.run(b, 1, self.stop)
            self.assertEqual(b["status"], "paused", b["message"])
            self.assertEqual(model.call_count, 3)
            self.assertTrue(b["rows"][1]["steps"]["1"]["cache"])
            for f in self.detail()["archives744"][0]["files"]:
                self.assertEqual(self.c.get(f["url"]).status_code, 200)

    def test_reset_all_preserves_imports(self):
        b = self.make([["Tôi đi đây!"], ["Tôi ở đây."]])
        batch.run(b, 1, self.stop)
        review744.reset(b, dict(rev=b["rev"], pid="all", part="all"))
        with patch("workflows739.extract", side_effect=AssertionError("manual SRT")):
            batch.run(b, 1, self.stop)
        self.assertEqual(b["status"], "paused", b["message"])
        self.assertFalse(any(r["steps"]["1"]["cache"] for r in b["rows"]))
        self.assertTrue(all(r["raw_count"] == 1 for r in b["rows"]))

    def test_key_not_echoed_or_saved(self):
        key = "TEST-KEY-ONLY-00000000000"
        z = self.c.post("/api/ai744/key", json=dict(key=key))
        self.assertEqual(z.status_code, 200, z.text)
        self.assertNotIn(key, z.text)
        b = self.make([["Cậu về nhà đi."]])
        self.assertTrue(self.c.get(self.url).json()["has_key744"])
        self.assertNotIn(key, self.c.get(self.url).text)
        self.assertNotIn(key, (batch.location(b["id"]) / "batch.json").read_text("utf8"))
        self.assertFalse(self.c.post("/api/ai744/key", json={"key": ""}).json()["configured"])

    def test_stale_cards_and_wrong_timeline(self):
        b = self.make([["Tôi ra ngoài."]])
        b["rows"][0].update(suspects=244, checks=9, done=0)
        self.assertNotIn("suspects", batch.view(b)["rows"][0])
        with self.assertRaisesRegex(ValueError, "B1"):
            qc.stage(b, self.paths[0], 6, dict(parts=[dict(frames=24, start=0.2, end=1.2)]), self.stop)

    def test_render_fast_srt_copy_and_refresh(self):
        import io
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (320, 180), "#335577").save(buf, format="PNG")
        ans = self.c.post(
            "/api/storyboard742",
            files=[("images", ("chart.png", buf.getvalue(), "image/png"))],
            data=dict(title="Thử", script="Lan mở cửa."),
        )
        self.assertEqual(ans.status_code, 200, ans.text[:160])
        p = host.folder(ans.json()["id"])
        b = batch.create(
            dict(
                ids=[p.name],
                opts=dict(
                    mode="vietsub",
                    music=False,
                    permission=True,
                    format="copy",
                    shotcraft744="deep",
                    resize=360,
                ),
            )
        )
        for fmt, level in (("copy", "deep"), ("srt", "fast"), ("both", "fast")):
            batch.update(b, dict(opts=dict(format=fmt, shotcraft744=level)))
            batch.run(b, 7, self.stop)
            self.assertEqual(b["status"], "ready", b["message"])
            batch.run(b, 8, self.stop)
            self.assertEqual(b["status"], "done", b["message"])
            names = [f["name"] for f in b["files"]]
            self.assertIn("Shotcraft_bao_cao.txt", names)
            self.assertEqual("Shotcraft_xem_nhanh.jpg" in names, fmt != "srt")
            self.assertEqual("Tap_01.mp4" in names, fmt == "both")
            self.assertEqual("Tap_01.mkv" in names, fmt == "copy")
            self.assertEqual(list(sorted(b["rows"][0]["qc744"])), list("12345678") + ["raw"])
        old = next(f for f in b["files"] if f["name"].endswith(".mp4"))
        review744.reset(b, dict(pid=p.name, rev=b["rev"], part=8))
        self.assertFalse(b["ticket"])
        self.assertEqual(self.c.get(old["url"]).status_code, 200)
        batch.run(b, 7, self.stop)
        batch.run(b, 8, self.stop)
        self.assertEqual(b["status"], "done", b["message"])
        self.assertFalse(b["rows"][0]["steps"]["8"]["cache"])
        self.assertTrue(b["rows"][0]["steps"]["6"]["cache"])
        self.assertNotEqual(old["url"], next(f["url"] for f in b["files"] if f["name"].endswith(".mp4")))

    def test_shotcraft_audio_and_silence(self):
        import soundfile as sf

        path = self.root / "voice.wav"
        t = np.arange(48000) / 48000
        a = np.sin(t * 2 * np.pi * 440) * 0.45
        a[:9600] = 0
        stereo = np.stack([a, -a], axis=1)
        sf.write(path, stereo, 48000)
        ref = analyze(path)
        short = qc.audio_values(stereo, 48000)
        streamed = qc.final_audio(path, 51, self.stop)
        for m in [short, streamed]:
            for k in ["sample_peak_dbfs", "rms_dbfs", "active_start_seconds"]:
                self.assertAlmostEqual(ref[k], m[k], places=2)
        with self.assertRaisesRegex(ValueError, "im lặng"):
            qc.audio_values(stereo * 0, 48000)

    def test_shotcraft_text_and_export_mismatch(self):
        with self.assertRaisesRegex(ValueError, "D2"):
            qc.validate_text(["api_key=" + "A" * 30])
        b = self.make([["Tôi ra ngoài."]], format="srt")
        (self.root / "test.srt").write_text(
            "1\n00:00:00,200 --> 00:00:01,000\nTôi ra ngoài.\n", encoding="utf8"
        )
        with self.assertRaisesRegex(ValueError, "Sai mốc"):
            qc.finish(
                b,
                self.paths,
                self.root,
                [dict(start=0, end=1, text="Tôi ra ngoài.")],
                [],
                [],
                2,
                lambda *a: None,
                self.stop,
            )

    def test_automatic_narration_rewrite_fallback(self):
        import editing742

        o = batch.settings(dict(mode="narration", permission=True, rewrite="auto", cloud_sub=True))
        with patch("providers742._SESSION_KEY", "mock"), patch(
            "editing742.generate", side_effect=[ValueError("429"), dict(lines=["Lan bước ra ngoài."])]
        ) as ai, patch("offline736.installed", return_value="x"):
            out = editing742.rewrite(
                [dict(a=1, b=4, text="Lan đi ra.", evidence="Lan đi ra.")],
                o,
                self.root,
                {},
                self.stop,
                lambda *a: None,
            )
            self.assertEqual(out[0]["a"], 1)
            self.assertEqual([x.args[2] for x in ai.call_args_list], ["gemini", "ollama"])


if __name__ == "__main__":
    unittest.main()
