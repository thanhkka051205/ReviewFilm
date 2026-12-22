"""Local smoke check. It never downloads a model or calls a writing API."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="KIEM_TRA_739_MAY_CUA_BAN.json")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    from cpu738 import setup as setup_cpu
    setup_cpu()
    report = {"version": "7.39", "platform": platform.platform(),
              "python": platform.python_version(), "bits": struct.calcsize("P")*8,
              "core_checks": [], "model_status": {},
              "scope": "Synthetic PCM/SRT and FFmpeg checks; not Vietnamese recognition, translation or TTS accuracy."}

    def check(label, fn):
        try:
            detail = fn()
            row = {"name": label, "ok": True, "detail": detail}
            print("PASS:", label, detail, flush=True)
        except Exception as exc:
            row = {"name": label, "ok": False, "detail": str(exc)[:1000]}
            print("FAIL:", label, row["detail"], flush=True)
        report["core_checks"].append(row)

    def assets():
        import fastapi, soundfile
        import workflows739, subtitle_workbench739, narration739, workbench_jobs739
        for name in ("web/app739.html", "web/app739.css", "web/app739.js", "web/app739.svg"):
            if not (base/name).is_file() or (base/name).stat().st_size == 0:
                raise ValueError("Missing application file: "+name)
        if report["bits"] != 64:
            raise ValueError("Python x64 required.")
        return "Imports and local UI assets available"

    check("Application", assets)
    with tempfile.TemporaryDirectory(prefix="studio739_check_") as temp:
        p = Path(temp)
        def timing():
            import numpy as np
            import soundfile as sf
            from narration739 import measured_cues, artifact_fingerprints
            items = []
            for i, frames in enumerate((24001, 12003), 1):
                path = p/f"sentence{i}.wav"
                sf.write(path, np.zeros(frames, dtype="int16"), 24000, subtype="PCM_16")
                items.append(SimpleNamespace(segment_id=i, audio_path=path,
                                             narration_text=f"Câu kiểm tra thứ {i}."))
            wav, srt, cues, duration = measured_cues(items, p)
            if sf.info(wav).frames != 36004 or cues[1]["start"] != 24001/24000:
                raise ValueError("PCM sample boundaries mismatch.")
            if "Câu kiểm tra thứ 2." not in srt.read_text(encoding="utf-8"):
                raise ValueError("Unicode text mismatch.")
            artifact_fingerprints(p)
            return f"36004 samples, 2 cues, {duration:.6f}s; sentence timing only"
        check("Measured narration SRT", timing)

        def media():
            from media733 import diagnose
            for tool in ("ffmpeg", "ffprobe"):
                if not shutil.which(tool):
                    raise ValueError(tool+" not found in PATH.")
            video = p/"synthetic.mp4"
            cmd = ["ffmpeg", "-y", "-hide_banner", "-v", "error", "-nostdin",
                   "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=12",
                   "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=24000",
                   "-t", "1", "-c:v", "libx264", "-threads", "1", "-c:a", "aac", str(video)]
            done = subprocess.run(cmd, capture_output=True, timeout=45)
            if done.returncode:
                raise ValueError(done.stderr.decode("utf-8", "replace")[-1500:])
            result = diagnose(video, full=True)
            if result.get("probe_error") or not result.get("video") or not result.get("audio") or any(not c["ok"] for c in result.get("checks", [])):
                raise ValueError("Generated media did not pass full decode.")
            return "H264/AAC synthetic clip fully decoded on CPU"
        check("FFmpeg encode/decode", media)

    try:
        from workflows739 import capabilities
        report["model_status"] = capabilities(None)
    except Exception as exc:
        report["model_status"] = {"detail": str(exc), "ready": False}
    report["core_ok"] = all(row["ok"] for row in report["core_checks"])
    path = Path(args.report).resolve()
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("Report:", path)
    print("Core checks:", "PASS" if report["core_ok"] else "FAIL")
    print("Model availability is separate. This check does not certify real speech, Vietnamese translation or TTS.")
    return 0 if report["core_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
