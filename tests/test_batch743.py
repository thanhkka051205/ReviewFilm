"""Self-contained regression cases. All external providers mocked; no live API key required."""

import os, json, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import providers742 as api, batch741 as batch, writers743 as writer, ocr743
import studio_server as host, studio_models, voicebox_local as vb
from subtitle_workbench739 import Workbench
from fastapi.testclient import TestClient


class Integration743(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.opts = batch.settings(dict(mode="review", title="Phim A", cloud_sub=True))
        self.enterContext(
            patch.dict(os.environ, GEMINI_API_KEY="mock", GEMINI_SUB_MODEL="gemini-3.5-flash-lite")
        )
        self.clips = [
            dict(
                clip_index=i,
                source_in=i * 6.0,
                source_out=i * 6 + 5.0,
                duration_sec=5,
                max_words=15,
                dialogue_context=s,
                visual_description="",
            )
            for i, s in [(1, "Lan phát hiện bí mật."), (2, "Lan quyết định mở cửa.")]
        ]
        self.a = dict(clip_index=1, text="Lan phát hiện bí mật.", evidence_id="D1")
        self.b = dict(clip_index=2, text="Lan quyết định mở cửa.", evidence_id="D1")
        self.stop = threading.Event()

    def write(self, **kw):
        return writer.run(
            dict(self.opts, **kw),
            self.root,
            self.clips,
            "Tập đầu",
            1,
            "",
            True,
            True,
            lambda *x: None,
            self.stop,
        )

    def test_acs_and_movie_narrator_execute(self):
        self.assertEqual(self.opts["engine743"], "acs")
        for engine in ("acs", "mn", "mix"):
            with patch("writers743.generate", return_value=dict(segments=[self.b, self.a])) as model:
                result = self.write(engine743=engine, perspective743="detective")
                self.assertEqual(result["drafts"], 0, result)
                self.assertEqual(
                    [r["narration_text"] for r in result["rows"]], [self.a["text"], self.b["text"]]
                )
                prompt = model.call_args.args[0]
                if engine != "mn":
                    self.assertIn("expert movie explainer", prompt)
                if engine != "acs":
                    self.assertIn("detective", prompt.lower())
                self.assertIn("00:00:06.000", prompt)
                self.assertEqual(self.write(engine743=engine, perspective743="detective")["reused"], 2)
                self.assertEqual(model.call_count, 1)

    def test_cached_row_retry_only_invalid(self):
        with patch(
            "writers743.generate",
            side_effect=[dict(data=dict(script=[self.a])), dict(segments=[dict(self.b, evidence_id="D77")])],
        ):
            result = self.write()
            self.assertEqual(result["drafts"], 1, result)
        with patch("writers743.generate", return_value=[self.b]) as ask:
            result = self.write()
            self.assertEqual(result["drafts"], 0)
            self.assertEqual(result["reused"], 1)
            self.assertNotIn("00:00:06.000", ask.call_args.args[0])

    def test_full_srt_repair_missing_ids(self):
        import viet742

        rows = [
            dict(id="a", start=1, end=2, source="急いで！"),
            dict(id="b", start=3, end=4, source="いいえ。"),
        ]
        with patch(
            "viet742.gemini",
            side_effect=[
                ({"translations": [{"id": 1, "text": "Nhanh lên!"}]}, []),
                ({"translations": [{"id": 2, "text": "Không."}]}, []),
            ],
        ) as send:
            words = viet742.full_file(rows, self.opts, self.root, None, None, [1, 2])
            self.assertEqual(words, {1: "Nhanh lên!", 2: "Không."})
            self.assertEqual(send.call_count, 2)
            self.assertEqual(
                send.call_args_list[0].kwargs["document"], send.call_args_list[1].kwargs["document"]
            )
            self.assertIn("Số câu cần trả: [2]", send.call_args.args[0])
            self.assertEqual(viet742.full_file(rows, self.opts, self.root, None, None, [1, 2]), words)
            self.assertEqual(send.call_count, 2)

    def test_429_fallback_to_local_model(self):
        with patch("offline736.installed", return_value="hash"), patch(
            "providers742.gemini", side_effect=api.Limit743("Gemini HTTP 429")
        ), patch("offline736.chat", return_value=json.dumps({"segments": [self.a, self.b]})) as local:
            result = self.write()
            self.assertEqual(result["drafts"], 0)
            self.assertIn("429", result["warning"])
            self.assertEqual(result["provider"], self.opts["model"])
            self.assertEqual(local.call_count, 1)

    def test_cache_malformed_asr_window(self):
        import subtitle732 as sub, numpy as np
        from types import SimpleNamespace as Obj

        e = Mock()
        e.transcribe.return_value = (
            [
                Obj(
                    start=0,
                    end=1,
                    text="Mẹ ơi",
                    words=[
                        Obj(word="Mẹ", start=0, end=0.5, probability=0.42),
                        Obj(word="ơi", start=0.5, end=1, probability=1),
                    ],
                )
            ],
            Obj(language="vi"),
        )

        def read():
            return sub.listen_cached(
                e, np.zeros(16000, dtype="float32"), {}, None, None, self.root, ["source"], "balanced"
            )

        read()
        read()
        self.assertEqual(e.transcribe.call_count, 1)
        checkpoint = next(self.root.glob("*00000.json"))
        checkpoint.write_text(json.dumps({"rows": [{"words": [{"start": 0}]}]}))
        self.assertEqual(read()[1], "vi")
        self.assertEqual(e.transcribe.call_count, 2)
        warnings = json.loads((self.root / "latest_report.json").read_text(encoding="utf-8"))["warnings"]
        self.assertEqual(warnings[0]["word"], "Mẹ")

    def test_malformed_or_mixed_schema(self):
        result = writer.normalize("~~~\n" + json.dumps([self.a, self.b]), self.clips)
        self.assertEqual(set(result), {1, 2})
        with self.assertRaises(ValueError):
            writer.normalize([self.a, self.a], self.clips)
        with self.assertRaises(ValueError):
            writer.normalize([dict(self.a, clip_index=88)], self.clips)
        with self.assertRaises(ValueError):
            writer.normalize([dict(self.a, start_timestamp="00:03:00")], self.clips)
        self.assertFalse(writer.normalize([dict(self.a, text="Lan kể “Chuyện bịa đặt”.")], self.clips))
        self.assertFalse(writer.normalize([dict(self.a, text="今行きます")], self.clips))

    def test_no_cloud_if_not_enabled(self):
        with patch("providers742.post", side_effect=AssertionError("cloud")), patch(
            "offline736.installed", return_value=None
        ):
            result = self.write(cloud_sub=False)
            self.assertEqual(result["drafts"], 2)
            with self.assertRaises(ValueError):
                self.write(cloud_sub=False, draft743=False)

    def test_retry_after_blocks_next_request(self):
        r = Mock(status_code=429, headers={"Retry-After": "27"})
        with patch.object(api, "_PAUSE743", 0), patch.object(api, "_NEXT743", 0), patch(
            "providers742.requests.post", return_value=r
        ) as p:
            for _ in range(2):
                with self.assertRaisesRegex(api.Limit743, "429"):
                    api.gemini("test")
            self.assertEqual(p.call_count, 1)

    def test_schema_and_vietnamese_content(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps([self.a, self.b])}]}}
            ]
        }
        with patch.object(api, "_PAUSE743", 0), patch.object(api, "_NEXT743", 0), patch(
            "providers742.requests.post", return_value=response
        ) as p:
            result = self.write()
            self.assertEqual(result["drafts"], 0, result)
            self.assertIn("responseJsonSchema", p.call_args.kwargs["json"]["generationConfig"])

    def test_progress_key_and_secret_redaction(self):
        self.assertIn("Đang nghe", studio_models.safe_error("Đang nghe 50%"))
        self.assertNotIn("testsecret", studio_models.safe_error("api_key=testsecret"))
        self.assertIn("source", studio_models.safe_error(KeyError("source")))
        self.assertNotIn("secret", studio_models.safe_error(KeyError("secretkey")))

    def test_profile_shape(self):
        payload = {
            "voices": [
                dict(id="v1", display_name="Thanh", languages=["en", "vi_VN"], engine={"name": "Local"})
            ]
        }
        with patch.object(vb, "ensure_started"), patch.object(vb, "request") as call:
            call.return_value.json.return_value = payload
            v = vb.voices()[0]
            self.assertEqual(
                (v["name"], v["language"], v["engine"], v["id"]), ("Thanh", "vi-VN", "Local", "v1")
            )

    def test_no_cut_for_noise_or_short_reply(self):
        rows = [
            dict(start=i * 0.5, end=(i + 1) * 0.5, text=x)
            for i, x in enumerate(
                [
                    "¬ = # . a H 1 x",
                    "Ừ.",
                    "Cậu nghe chưa‡",
                    "Cậu nghe chưa?",
                    "Lan!",
                    "Tôi không biết.",
                    "Tôi biết.",
                ]
            )
        ]
        keep, log = ocr743.recover(rows, True)
        self.assertEqual(
            [r["text"] for r in keep], ["Ừ.", "Cậu nghe chưa?", "Lan!", "Tôi không biết.", "Tôi biết."]
        )
        self.assertEqual((keep[1]["start"], keep[1]["end"]), (1.0, 2.0))
        self.assertEqual(log[0]["review"], 1)

    def test_recover_and_repeat_batch(self):
        self.enterContext(patch.object(host, "ROOT", self.root))
        p = self.root / ("d" * 32)
        p.mkdir()
        f = p / "Phim Vietsub.mp4"
        f.write_bytes(b"stub")
        host.write_json(
            p / "state.json",
            dict(
                id=p.name,
                name=f.stem,
                original=f.name,
                seconds=80,
                settings={},
                subs="",
                target=10,
                workflow="vietsub",
            ),
        )
        rows = [
            dict(start=i * 0.5, end=i * 0.5 + 0.5, text=x)
            for i, x in enumerate(
                ["Tôi muốn về nhà‡", "Tôi muốn về nhà?", "ƒ 4 ¬ # + M ñ T", "Tại sao vậy?"] * 12
            )
        ]
        Workbench(host).import_rows(p, rows, source_language="auto")
        b = batch.create(dict(ids=[p.name], opts=dict(mode="vietsub")))
        with patch.object(api, "post", side_effect=AssertionError("network")):
            for i in range(2):
                batch.run(b, 1, self.stop)
                self.assertEqual(b["status"], "paused", b["message"])
                self.assertEqual(len(batch.data(b, p, 1)["cues"]), 24)
        self.assertTrue(b["rows"][0]["steps"]["1"]["cache"])
        with TestClient(host.app, base_url="http://127.0.0.1", headers={"X-Studio": "4"}) as client:
            z = client.get(f"/api/batches741/{b['id']}/detail/{p.name}").json()
            self.assertEqual(len(z["backups743"]), 2)
            for f in z["backups743"]:
                self.assertEqual(client.get(f["url"]).status_code, 200)


if __name__ == "__main__":
    unittest.main()
