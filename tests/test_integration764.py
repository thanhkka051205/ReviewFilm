import ast
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import deep_anime753 as da
import providers742
from config import check_cancelled
from integration764 import REVIEW_COUNTERS, reviewer_pass, signature, receipt, require_current
from subtitle732 import atomic_json
from subtitle_guard764 import guard_vi
from voice_sync764 import caption_speed, compare_voice, measured_display_cues, tokens


class Integration764(unittest.TestCase):
    def test_empty_required_reports_fail(self):
        for gate in ("VOICE_GATE", "TIMELINE_GATE", "FINAL_GATE", "SUBTITLE_GATE", "UNKNOWN"):
            self.assertFalse(da.evaluate_gate(gate, {})["passed"], gate)

    def test_not_checked_stops_clean_staging(self):
        import quality_gate_4layer
        from integration764 import strict_run

        src = Path(__file__).resolve().parents[1] / "output741.py"
        fn = next(n for n in ast.parse(src.read_text()).body if isinstance(n, ast.FunctionDef)
                  and n.name == "staged_quality_gate")
        ns = dict(atomic_json=atomic_json, check_cancelled=check_cancelled, strict764=strict_run)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(src), "exec"), ns)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(quality_gate_4layer, "run_4layer_quality_gate",
                              return_value={"status": "NOT_CHECKED", "issues": []}):
                with self.assertRaisesRegex(ValueError, "NOT_CHECKED"):
                    ns["staged_quality_gate"](root / "movie.mp4", None, {"qc_strict_block": True},
                                              root, "Tap_01", None)
            self.assertTrue((root / "Tap_01_qc_failed.json").is_file())
            self.assertFalse(list(root.glob("*.zip")))

    def test_subtitle_polarity_via_actual_polish(self):
        from viet742 import fingerprint, polish_with_gemini

        rows = [{"id": "one", "start": 0, "end": 2, "source": "Hắn không chết"},
                {"id": "two", "start": 2, "end": 4, "source": "Cậu nghe tiếng gõ cửa."}]
        opts = dict(cloud_sub=True, safe_polish764=True, ocr_preclean=False)
        answer = {"translations": [{"id": 1, "text": "Hắn đã chết"},
                                   {"id": 2, "text": "Cậu nghe tiếng gõ cửa!"}]}
        with patch("viet742.gemini", return_value=(answer, {})):
            patches, _, _ = polish_with_gemini(rows, opts, Path("."))
        self.assertNotIn(fingerprint(rows[0]), patches)
        self.assertIn(fingerprint(rows[1]), patches)
        self.assertEqual(guard_vi("Hắn không mở cửa, rồi chạy", "Hắn mở cửa rồi không chạy"),
                         "SUB_NEGATION_CHANGED")

    def test_subtitle_review_source_evidence_and_stale_transition(self):
        from subtitle_guard764 import review_subtitles
        from subtitle732 import fingerprint, digest

        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            movie = p / "raw.mp4"
            movie.write_bytes(b"test-source-fingerprint")
            mdir = p / "_subtitle732"
            mdir.mkdir()
            paths = {"screen": p / "source_screen.srt", "speech": p / "loi_thoai_goc.srt"}
            for f in paths.values():
                f.write_text("1\n00:00:00,000 --> 00:00:02,000\nHắn không chết.\n", encoding="utf-8")
            manifest = mdir / "manifest.json"
            atomic_json(manifest, {"source":fingerprint(movie),
                                  "tracks":{key:{"sha256":digest(f)} for key,f in paths.items()}})
            cue = {"id":"one","start":0,"end":2,"source":"Hắn không chết.","text":"Hắn không chết."}
            raw = {"identity":"synthetic", "cues":[cue]}
            ready = {"cues":[dict(cue, original=cue["source"])]}
            checkpoint = p / "check.json"
            opts = {"cloud_sub":False}
            got = review_subtitles(raw,ready,opts,movie,p,checkpoint,None,None)
            self.assertEqual(got["subtitle_gate764"]["status"], "PASS")
            # Change the evidence bytes without changing the saved evidence hash.
            paths["speech"].write_text("corrupted fixture", encoding="utf-8")
            got = review_subtitles(raw,ready,opts,movie,p,checkpoint,None,None)
            self.assertEqual(got["subtitle_gate764"]["status"], "NOT_CHECKED")
            self.assertEqual(raw["cues"][0], cue)

    def test_quota_single_call_even_large_chunk(self):
        from viet742 import polish_with_gemini

        rows = [dict(id=str(i), source=f"Câu thứ {i}", start=i,end=i+1) for i in range(32)]
        opts = dict(cloud_sub=True, safe_polish764=True, ocr_preclean=False)
        with patch("viet742.gemini", side_effect=providers742.Limit743("HTTP 429")) as provider:
            with self.assertRaises(providers742.Limit743):
                polish_with_gemini(rows, opts, Path("."))
        self.assertEqual(provider.call_count, 1)

    def test_reviewer_missing_counters_or_old_script_never_pass(self):
        segments = [{"text": "Cậu mở cửa."}]
        events = [{"id": j} for j in range(31)]
        valid = {"issues": [], **dict.fromkeys(REVIEW_COUNTERS, 0)}
        old = reviewer_pass(segments, events, lambda x: valid, lambda segs, group, a, n: "check")
        self.assertEqual(old["chunks_checked"], 2)
        good = da.evaluate_gate("SCRIPT_GATE", dict(story_map_ok=True, script_lines=["Cậu mở cửa."],
                                reviewer=old, sub_check={"ok": True}))
        self.assertTrue(good["passed"])
        changed = da.evaluate_gate("SCRIPT_GATE", dict(story_map_ok=True, script_lines=["Cậu đóng cửa."],
                                   reviewer=old, sub_check={"ok": True}))
        self.assertFalse(changed["passed"])
        self.assertEqual(reviewer_pass(segments, events, lambda x: {"issues": []},
                                       lambda *a: "check")["status"], "NOT_CHECKED")

    def test_cps_real_word_clock(self):
        text = "Khi cả nhóm vừa đến trước cửa, một người đã nghe tiếng gõ dồn dập."
        self.assertGreater(caption_speed(text, 0, .8), 18)
        ts = tokens(text)
        words = [(w, i * .8 / len(ts), (i+1)*.8/len(ts)) for i,w in enumerate(ts)]
        self.assertIsNone(measured_display_cues(text, words, origin=0, tempo=1, bound_end=.8))
        actual = compare_voice("Hắn không chết", [("Hắn", 0, .2), ("chết", .2, .7)], .8)
        self.assertEqual(actual["status"], "FAIL")

    def test_adaptive_plan_uses_events_not_fixed_450(self):
        sparse = {"events":[{"tier":"B"} for _ in range(4)]}
        dense = {"events":[{"tier":"A"} for _ in range(40)]}
        opts = {"review_profile":"anime_youtube_full", "duration_mode":"auto_content"}
        a, b = (da.episode_duration_plan(opts, 1380., 0., x) for x in (sparse,dense))
        self.assertNotEqual(a["target_seconds"], b["target_seconds"])
        self.assertNotIn(450., (a["target_seconds"], b["target_seconds"]))

    def test_listed_paid_only_when_authorized(self):
        paid = "gemini-3.1-pro-preview"
        allowed = {"gemini_billing_mode":"paid", "gemini_paid_confirmed764":True}
        spec = [{"id":paid, "price":"paid", "status":"listed"}]
        with patch("model_access.per_key", return_value=({"test":spec},0)) as discover:
            with self.assertRaisesRegex(ValueError, "chi phí"):
                providers742.listed_candidates764(paid, {"gemini_billing_mode":"paid"}, ["test"])
            self.assertFalse(discover.called)
            self.assertEqual(providers742.listed_candidates764(paid, allowed, ["test"]), [(paid, {"test"})])

    def test_changed_receipt_not_current(self):
        evidence = {"narration": "Cậu mở cửa", "wav_hash": "old"}
        r = receipt({"status":"PASS"}, evidence)
        self.assertTrue(require_current(r,evidence))
        self.assertFalse(require_current(r,dict(evidence,wav_hash="new")))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_real_stream_clocks_and_missing_audio(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.mp4"
            args = ["ffmpeg","-loglevel","error","-f","lavfi","-i","color=red:s=128x72:r=24:d=2"]
            subprocess.run([*args,"-f","lavfi","-i","sine=f=440:d=2","-c:v","libx264","-c:a","aac",str(path)],check=True)
            self.assertIs(da.inspect_rendered_mp4(path)["av_desync"], False)
            short = Path(temp) / "b.mp4"
            subprocess.run([*args,"-f","lavfi","-i","sine=f=440:d=0.8","-c:v","libx264","-c:a","aac",str(short)],check=True)
            self.assertIs(da.inspect_rendered_mp4(short)["av_desync"], True)
            mute = Path(temp) / "c.mp4"
            subprocess.run([*args,"-c:v","libx264",str(mute)],check=True)
            missing = da.inspect_rendered_mp4(mute)
            self.assertIs(missing["av_desync"], None)
            self.assertTrue(missing["video_corrupt"])
