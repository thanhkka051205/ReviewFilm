"""Optional two-pass R128 normalization of the final mix, never the source."""
import json
import math
import re
import subprocess

from config import run_cancellable_subprocess

# Leave 0.5 dB headroom for AAC and verify the decoded encoded audio.
TARGET = "loudnorm=I=-14:TP=-1.5:LRA=11"
FIELDS = {
    "input_i": "measured_I",
    "input_tp": "measured_TP",
    "input_lra": "measured_LRA",
    "input_thresh": "measured_thresh",
    "target_offset": "offset",
}


def parse(log):
    for block in reversed(re.findall(r"\{[^{}]*\}", log)):
        try:
            doc = json.loads(block)
        except json.JSONDecodeError:
            continue
        if not isinstance(doc, dict) or "input_i" not in doc:
            continue
        try:
            values = {key: float(doc[key]) for key in FIELDS}
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError("Thiếu số đo loudnorm hợp lệ.") from exc
        if values["input_i"] == -math.inf:
            return None
        if not all(map(math.isfinite, values.values())):
            raise ValueError("Số đo loudnorm không hữu hạn.")
        return values
    raise ValueError("Không tìm thấy kết quả đo loudnorm của FFmpeg.")


def _measure(args, stop):
    try:
        result = run_cancellable_subprocess(
            ["ffmpeg", "-hide_banner", "-loglevel", "info", "-nostats", "-nostdin",
             "-xerror", *map(str, args)], cancel_event=stop, text=True,
        )
    except subprocess.CalledProcessError as exc:
        from media733 import stderr_text
        raise ValueError("FFmpeg · Không đo được âm lượng. " + stderr_text(exc, 320)) from exc
    return parse(result.stderr)


def prepare(args, graph, track, duration, stop):
    measured = "[measured763]"
    seen = _measure(
        [*args, "-filter_complex", f"{graph};{track}{TARGET}:print_format=json{measured}",
         "-map", measured, "-t", f"{duration:.9f}", "-f", "null", "-"], stop,
    )
    if seen is None:
        return graph, track, {"status": "NOT_CHECKED", "reason": "Âm thanh dưới ngưỡng đo LUFS."}
    params = "".join(f":{opt}={seen[key]:.8g}" for key, opt in FIELDS.items())
    out = "[normalized763]"
    return (
        f"{graph};{track}{TARGET}{params}:linear=true{out}", out,
        {"status": "MEASURED", "before_lufs": seen["input_i"], "before_dbtp": seen["input_tp"]},
    )


def verify(movie, report, stop):
    if report["status"] == "NOT_CHECKED":
        return report
    seen = _measure(["-i", movie, "-map", "0:a:0", "-af", TARGET + ":print_format=json", "-f", "null", "-"], stop)
    if seen is None:
        raise ValueError("Không đo được âm lượng của bản đã mã hóa. Chưa công bố.")
    lufs, peak = seen["input_i"], seen["input_tp"]
    if abs(lufs + 14.0) > 1.5 or peak > -1.0:
        raise ValueError(f"Bản đã mã hóa chưa đạt âm lượng ({lufs:.2f} LUFS; {peak:.2f} dBTP). Chưa công bố.")
    return dict(report, status="PASS", lufs=lufs, true_peak_dbtp=peak)
