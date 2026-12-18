import unittest, os, json, io, base64, zipfile, time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
import numpy as np
import soundfile as sf
import studio_server as server
import studio_models as models
from tts_omnivoice import OmniVoiceSynthesizer
from test_auto_studio import fixture, FF, tone
from script_generator import parse_srt_file
from video_assembler import _probe_streams


class Studio4(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for ctx in (patch.object(server, "ROOT", self.root), patch.dict(os.environ, {}, clear=False)):
            ctx.start()
            self.addCleanup(ctx.stop)
        for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "AZURE_SPEECH_KEY"):
            os.environ.pop(k, None)
        self.client = TestClient(server.app, base_url="http://127.0.0.1", headers={"x-studio": "4"})
        self.addCleanup(self.client.close)

    def job(self, action, opts):
        res = self.client.post("/api/run/" + action, json=opts)
        self.assertEqual(res.status_code, 200, res.text)
        start = time.monotonic()
        while time.monotonic() - start < 140:
            status = self.client.get("/api/job/" + res.json()["id"]).json()
            if status["done"]:
                return status
            time.sleep(0.12)
        self.fail("Hết thời gian chờ tác vụ thử.")

    def test_ui_and_catalog(self):
        self.assertIn("/web/app741.js", self.client.get("/").text)
        self.assertIn("/web/app739.js", self.client.get("/tools739").text)
        self.assertIn("Dựng phim", self.client.get("/classic").text)
        c = self.client.get("/api/init").json()
        from offline736 import LOCAL_VOICES
        self.assertEqual(set(c["voices"]), set(models.VOICES) & LOCAL_VOICES)
        self.assertNotIn("edge_tts", c["voices"])
        self.assertNotIn("cit_tts", c["voices"])
        self.assertIn("voicebox_tts", c["voices"])
        self.assertIn("vieneu_tts", c["voices"])
        for name, provider in c["voices"].items():
            for mod, voices in provider["models"].items():
                if name not in ("local", "vieneu_clone", "external"):
                    cfg = models.voice({"voice_provider": name, "voice_model": mod})
                    self.assertEqual(cfg.mode, name)
        self.assertEqual(len(set(models.GENVOICES)), 30)
        for page in [
            "studio.js",
            "studio.css",
            "dusk.svg",
            "mark.svg",
            "edge_vn.mp3",
            "vi_VN-vais1000-medium.mp3",
        ]:
            self.assertEqual(self.client.get("/web/" + page).status_code, 200)

    def test_lan_auth_and_body_protection(self):
        with patch.object(server, "AUTH", b"Basic " + base64.b64encode(b"user:pwd")):
            self.assertEqual(self.client.get("/api/init").status_code, 401)
            self.assertEqual(self.client.get("/api/init", auth=("user", "pwd")).status_code, 200)
        self.assertEqual(
            self.client.post("/api/run/script", headers={"Origin": "http://other.host"}, json={}).status_code, 403
        )
        self.assertEqual(self.client.get("/media/abc/state.json").status_code, 400)
        self.assertEqual(
            self.client.post("/api/run/auto", json={"ids": [str(i) for i in range(21)]}).status_code, 400
        )

    def test_key_isolation(self):
        opts = {"writer": "gemini", "writer_key": "never-log-me", "voice_provider": "openai_tts"}
        self.assertIsNone(models.voice(opts).openai_tts_key)
        self.assertEqual(models.voice(dict(opts, voice_provider="gemini_tts")).gemini_api_key, opts["writer_key"])
        self.assertIsNone(models.writer(dict(opts, writer="manual")).api_key)
        self.assertNotIn("never-log-me", json.dumps(models.catalog()))
        self.assertNotIn("never-log-me", models.safe_error(RuntimeError("key=never-log-me")))
        with patch("studio_models._call_llm_json") as call:
            for name in ["openai", "gemini"]:
                self.assertEqual(self.client.post("/api/check/writer", json={"writer": name}).status_code, 400)
            call.assert_not_called()

    def test_writer_must_reply_correctly(self):
        s = {"writer": "openai", "writer_key": "test"}
        with patch("studio_models._call_llm_json", return_value={"studio": "wrong"}):
            self.assertEqual(self.client.post("/api/check/writer", json=s).status_code, 400)
        with (
            patch("studio_models._call_llm_json", return_value={"studio": 482}),
            patch("studio_models._describe_batch_openai", return_value={1: "red rectangle"}) as vis,
        ):
            self.assertIn("đúng ảnh", models.check_writer(s)["message"])
            vis.return_value = {1: "blue"}
            self.assertTrue(models.check_writer(s)["partial"])

    def test_discovery_and_voice_guards(self):
        reply = Mock()
        reply.json.return_value = {"voices": [{"voice_id": "x0123", "name": "Giọng A"}]}
        with patch("studio_models.requests.get", return_value=reply):
            result = models.discover({"voice_provider": "elevenlabs_tts", "voice_key": "test"}, "voice")
            self.assertEqual(result["items"], [["x0123", "Giọng A"]])
            reply.json.return_value = {"data": [{"id": "whisper-1"}, {"id": "model-a"}]}
            self.assertEqual(models.discover({"writer": "openrouter"}, "model")["items"], [["model-a", "model-a"]])
        with self.assertRaises(ValueError):
            models.voice({"voice_provider": "local"})
        for name in ["azure_tts", "gemini_tts", "openai_tts", "elevenlabs_tts"]:
            with self.assertRaises(ValueError):
                models.require_voice(models.voice({"voice_provider": name}))
        with self.assertRaises(ValueError):
            models.voice({"voice_provider": "openai_tts", "voice": "Charon"})

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_speech_contracts_no_empty_audio(self):
        buf = io.BytesIO()
        sf.write(buf, tone(0.89), 24000, format="WAV")
        r = Mock(ok=True, content=buf.getvalue())
        r.json.return_value = {
            "steps": [
                {
                    "type": "model_output",
                    "content": [{"type": "audio", "data": base64.b64encode(r.content).decode()}],
                }
            ]
        }
        with patch("tts_omnivoice._post_audio", return_value=r) as send:
            for service, mod in [
                ("azure_tts", "Azure Neural"),
                ("elevenlabs_tts", "eleven_v4"),
                ("openai_tts", "gpt-4o-mini-tts"),
                ("gemini_tts", "gemini-3.8-flash-lite-tts"),
            ]:
                opts = {
                    "voice_provider": service,
                    "voice_model": mod,
                    "voice_key": "test",
                    "sample": "Một lời kể.",
                }
                if service == "elevenlabs_tts":
                    opts["voice"] = "test"
                info = models.sample(opts, self.root)
                self.assertEqual(sf.info(str(self.root / info["file"])).samplerate, 24000)
                if service == "azure_tts":
                    self.assertIn(b"<speak", send.call_args.kwargs["data"])
        with patch.object(OmniVoiceSynthesizer, "_synth_single_utterance", return_value=(np.zeros(24000), 1.0)):
            with self.assertRaises(RuntimeError):
                models.sample({"sample": "Thử âm."}, self.root)

    @unittest.skipUnless(FF, "requires FFmpeg")
    def test_save_reload_srt_bundle_and_reject_broken_upload(self):
        src = self.root / "source.mp4"
        fixture(src)
        res = self.client.post("/api/video", files={"file": ("Lần đầu.mp4", src.read_bytes())})
        self.assertEqual(res.status_code, 200, res.text)
        pid = res.json()["id"]
        image = self.client.get(f"/api/still/{pid}?ms=100")
        self.assertTrue(image.content.startswith(b"\xff\xd8"))
        self.assertEqual(image.headers["content-type"], "image/jpeg")
        self.assertEqual(self.client.post("/api/srt/" + pid, files={"file": ("bad.srt", b"bad")}).status_code, 400)
        srt = "1\n00:00:00,000 --> 00:00:02,500\nAn đi tìm mẹ.\n"
        self.assertEqual(
            self.client.post("/api/srt/" + pid, files={"file": ("abc.srt", srt.encode())}).status_code, 200
        )
        opts = dict(
            ids=[pid],
            writer="manual",
            manual="An mở cửa. Mẹ đã về.",
            voice_provider="vieneu_tts",
            resize=360,
            ratio="1:1",
            crop="off",
            writer_key="private-key",
            voice_key="private-key",
        )
        with patch("studio_server.require_voice"), patch.object(OmniVoiceSynthesizer, "_synth_single_utterance", return_value=(tone(1.37), 1.37)):
            status = self.job("auto", opts)
        self.assertTrue(status["rows"][0]["ok"], status)
        d = self.client.get("/api/project/" + pid).json()
        self.assertEqual(len(d["cuts"]), 2)
        self.assertNotIn("private-key", json.dumps(d))
        for f in (self.root / pid).rglob("*.json"):
            self.assertNotIn("private-key", f.read_text(encoding="utf-8"))
        self.assertEqual(self.client.get("/media/" + pid + "/script.json").status_code, 404)
        archive = next(x for x in d["files"] if x["name"].endswith(".zip"))
        buf = self.client.get(archive["url"] + "?download=1")
        self.assertEqual(buf.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(buf.content)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()), 6)
            self.assertIn("kich_ban_chi_tiet.txt", z.namelist())
        film = next((self.root / pid).glob("*_nhap.mp4"))
        subs = parse_srt_file(film.with_suffix(".srt"))
        self.assertEqual(" ".join(x["text"] for x in subs), opts["manual"])
        timings = {x["codec_type"]: float(x["duration"]) for x in _probe_streams(film, None)}
        self.assertLessEqual(subs[-1]["end"], min(timings.values()))
        self.assertFalse(self.job("export", dict(opts, strict=True))["rows"][0]["ok"])
