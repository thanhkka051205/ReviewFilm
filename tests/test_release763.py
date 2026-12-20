import ast
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import loudness763
import quality_gate_4layer as qc
from config import check_cancelled
from subtitle732 import atomic_json
from subtitle_wrap763 import caption_layout_fits, display_cues, wrap_caption
from subtitle_workbench739 import parse_subtitles, subtitle_text


class Release763(unittest.TestCase):
    def test_balanced_caption_roundtrip(self):
        text = "Khi tiếng gõ cửa vang lên, cậu mới hiểu ý nghĩa của lời hứa năm xưa."
        original = {"start": 0.6, "end": 1.4, "text": text}
        rows = display_cues([original])
        parsed = parse_subtitles(subtitle_text({"cues": rows}))
        self.assertEqual(parsed[0]["text"].split(), text.split())
        self.assertEqual(len(rows[0]["text"].splitlines()), 2)
        self.assertEqual((parsed[0]["start"], parsed[0]["end"]), (0.6, 1.4))
        self.assertEqual(original["text"], text)
        self.assertTrue(caption_layout_fits(text))
        self.assertFalse(caption_layout_fits(text * 4))

    def test_preserve_speaker_turns(self):
        text = "- Mẹ ơi!\n- Mẹ đây."
        self.assertEqual(wrap_caption(text), text)

    def test_ocr_temporal_and_negation_guards(self):
        from viet742 import auto_clean_ocr_cues

        rows = [
            {"start": 0, "end": 1, "source": "Đúng."},
            {"start": 100, "end": 101, "source": "Đúng."},
            {"start": 103, "end": 104, "source": "Tôi không muốn bất cứ ai mở cánh cửa đó."},
            {"start": 104, "end": 105, "source": "Tôi muốn bất cứ ai mở cánh cửa đó."},
        ]
        cues, removed = auto_clean_ocr_cues(rows)
        self.assertEqual(removed, 0)
        self.assertEqual([c["end"] for c in cues], [1, 101, 104, 105])

    def test_polish_preserves_unresolved_and_propagates_provider_failure(self):
        import viet742

        rows = [
            {"id": "r1", "start": 0, "end": 1, "source": "Câu thứ nhất."},
            {"id": "r2", "start": 2, "end": 3, "source": "Câu thứ hai."},
        ]
        opts = {"cloud_sub": True, "ocr_preclean": False}
        with patch.object(viet742, "gemini", return_value=(
                {"translations": [{"id": 1, "text": "Câu đầu tiên."}]}, {})):
            patches, fixed, total = viet742.polish_with_gemini(rows, opts, Path("."))
        self.assertEqual((len(patches), fixed, total), (1, 1, 2))
        self.assertNotIn(viet742.fingerprint(rows[1]), patches)
        with patch.object(viet742, "gemini", side_effect=ValueError("HTTP 429")):
            with self.assertRaisesRegex(ValueError, "429"):
                viet742.polish_with_gemini(rows, opts, Path("."))
        with patch.object(viet742, "gemini", side_effect=viet742.RenderCancelledError("Dừng")):
            with self.assertRaises(viet742.RenderCancelledError):
                viet742.polish_with_gemini(rows, opts, Path("."))

    def test_loudness_parse(self):
        template = dict(input_i=-20, input_tp=-19, input_lra=1, input_thresh=-30, target_offset=0)
        self.assertEqual(loudness763.parse("{bad}\n" + json.dumps(template))["input_i"], -20)
        self.assertIsNone(loudness763.parse(json.dumps(dict(template, input_i="-inf"))))
        with self.assertRaises(ValueError):
            loudness763.parse(json.dumps(dict(template, input_tp="nan")))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_two_pass_real_aac_and_silence(self):
        args = ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
        graph, track, report = loudness763.prepare(args, "[0:a]volume=0.6[a]", "[a]", 6, None)
        self.assertEqual(report["status"], "MEASURED")
        with tempfile.TemporaryDirectory() as d:
            movie = Path(d) / "synthetic.m4a"
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *args, "-filter_complex",
                            graph, "-map", track, "-t", "6", "-c:a", "aac", "-ar", "48000", str(movie)],
                           check=True)
            actual = loudness763.verify(movie, report, None)
            self.assertEqual(actual["status"], "PASS")
            self.assertLessEqual(abs(actual["lufs"] + 14), 1.5)
            self.assertLessEqual(actual["true_peak_dbtp"], -1)
            print("Decoded AAC:", actual)
        silent = loudness763.prepare(
            ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"], "[0:a]anull[a]", "[a]", 3, None,
        )
        self.assertEqual(silent[0:2], ("[0:a]anull[a]", "[a]"))
        self.assertEqual(silent[2]["status"], "NOT_CHECKED")

    def test_missing_qc_has_no_perfect_score(self):
        ok = {"status": "PASS", "issues": []}
        missing = {"status": "NOT_CHECKED", "issues": []}
        with (patch.object(qc.Layer1TechnicalCheck, "run", return_value=ok),
              patch.object(qc.Layer2CopyrightCheck, "run", return_value=ok),
              patch.object(qc.Layer3SafetyCheck, "run", return_value=missing),
              patch.object(qc.Layer4AnimeContentCheck, "run", return_value=missing)):
            result = qc.run_4layer_quality_gate("mock.mp4")
        self.assertEqual(result["status"], "NOT_CHECKED")
        self.assertIsNone(result["overall_score"])

    def test_strict_staging_keeps_report_and_uses_exact_srt(self):
        src = Path(__file__).resolve().parents[1] / "output741.py"
        tree = ast.parse(src.read_text(encoding="utf-8"))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                  and node.name == "staged_quality_gate")
        from integration764 import strict_run
        ns = dict(atomic_json=atomic_json, check_cancelled=check_cancelled, strict764=strict_run)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(src), "exec"), ns)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            stage = root / "staging"
            stage.mkdir()
            result = {"status": "FAIL", "issues": [{"layer": 1, "error_code": "DECODE_FAILED",
                                                   "description": "test only"}]}
            movie = stage / "Tap_01.mp4"
            srt = stage / "Tap_01_theo_ban_dung.srt"
            with patch.object(qc, "run_4layer_quality_gate", return_value=result) as gate:
                with self.assertRaisesRegex(ValueError, "DECODE_FAILED"):
                    ns["staged_quality_gate"](movie, srt, {"qc_strict_block": True}, root, "Tap_01", None)
            self.assertEqual(gate.call_args.kwargs["srt_path"], srt)
            self.assertTrue((root / "Tap_01_qc_failed.json").is_file())
            self.assertFalse((root / "Tap_01.zip").exists())
