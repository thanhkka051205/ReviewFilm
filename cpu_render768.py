"""Bounded local calibration of FFmpeg scheduling; never changes the encoder."""
import json
import os
import platform
import shutil
import subprocess
import threading
import time
from pathlib import Path

from config import check_cancelled
from subtitle732 import atomic_json, read_json

MIN_SECONDS = 60
MAX_SAMPLE_SECONDS = 4
TIMEOUT = 18
_LOCK = threading.Lock()
KNOWN_ERRORS = (ValueError, OSError, subprocess.SubprocessError, RuntimeError)


def candidates(default_filters, cores_per_job, ram_gib, max_pixels=0, *, h264=True):
    default = (default_filters, 1)
    # More decoder threads also use memory. Try additional threads only with headroom.
    alt = (max(2, default_filters), 2) if cores_per_job >= 6 and ram_gib >= 8 and h264 and max_pixels <= 1920*1080 else (1, 1)
    return default, alt if cores_per_job >= 3 else default


def executable_stamp():
    path = shutil.which("ffmpeg")
    if not path:
        return None
    try:
        p = Path(path).resolve()
        s = p.stat()
        return str(p), s.st_size, s.st_mtime_ns, platform.machine(), platform.processor()
    except OSError:
        return None


def input_args(original, policy, filter_index):
    """Adjust only input decoder and complex-filter threading, never output args."""
    if filter_index % 8 or original[filter_index] != "-filter_complex_threads":
        raise ValueError("Không nhận diện được tùy chọn luồng bộ lọc.")
    result = list(original)
    result[filter_index + 1] = str(policy[0])
    for i in range(4, filter_index, 8):
        # Each input from FastRender is "-ss a -t b -threads 1 -i path".
        if result[i] != "-threads" or result[i + 2] != "-i":
            raise ValueError("Không nhận diện được cấu hình giải mã của nhóm cảnh.")
        result[i + 1] = str(policy[1])
    return result


def _remaining(deadline):
    left = deadline - time.perf_counter()
    if left < .10:
        raise subprocess.TimeoutExpired("Hiệu chỉnh FFmpeg", TIMEOUT)
    return left


def proof(path, stop, deadline):
    """Compare all encoded streams and their duration/format for the sample."""
    from config import run_cancellable_subprocess
    result = run_cancellable_subprocess(
        ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path),
         "-map", "0", "-c", "copy", "-f", "streamhash", "-hash", "sha256", "-"],
        cancel_event=stop, timeout=_remaining(deadline), text=True)
    tracks = result.stdout.strip().splitlines()
    if not tracks or not tracks[0].startswith("0,v,SHA256="):
        raise ValueError("Mẫu đo không có luồng hình.")
    meta = run_cancellable_subprocess(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,duration,start_time,extradata_hash,sample_rate,channels",
         "-show_data_hash", "sha256", "-of", "json", str(path)],
        cancel_event=stop, timeout=_remaining(deadline), text=True)
    streams = json.loads(meta.stdout)["streams"]
    if len(tracks) != len(streams) or int(streams[0].get("nb_frames",0)) < 12:
        raise ValueError("Mẫu đo không đủ khung hình.")
    return tracks, streams


def _save(profile, payload):
    try:
        profile.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(profile, payload)
    except OSError:
        pass


def forget(profile, default):
    _save(profile, {"policy": list(default), "reason": "fallback"})


def choose(profile, args, arg_index, default, alt, command, stop, sample_seconds, notify):
    """One bounded trial per profile. Return a safe setup even on sample failure."""
    if default == alt:
        return default, "default"
    try:
        prior = read_json(profile, {})
    except (OSError, ValueError):
        prior = {}
    if isinstance(prior, dict) and prior.get("policy") in (list(default), list(alt)):
        return tuple(prior["policy"]), "saved"
    if not _LOCK.acquire(blocking=False):
        return default, "busy"
    root = Path(args[-1]).parent
    from tempfile import TemporaryDirectory
    try:
        check_cancelled(stop)
        # Check again after acquisition in case another worker just finished.
        prior = read_json(profile, {}) or {}
        if isinstance(prior, dict) and prior.get("policy") in (list(default), list(alt)):
            return tuple(prior["policy"]), "saved"
        notify()
        times = []
        deadline = time.perf_counter() + TIMEOUT
        with TemporaryDirectory(prefix="cal768_",dir=root) as scratch:
            paths = []
            for i, policy in enumerate((default, alt)):
                check_cancelled(stop)
                sample = Path(scratch) / (str(i) + ".mov")
                run = input_args(args, policy, arg_index)
                # Last two args are the output's duration and path. No sample is published.
                run[-2:] = [min(MAX_SAMPLE_SECONDS, sample_seconds), sample]
                before = time.monotonic()
                command(run, stop, timeout=_remaining(deadline))
                times.append(time.monotonic() - before)
                paths.append(sample)
            equivalent = proof(paths[0], stop, deadline) == proof(paths[1], stop, deadline)
        check_cancelled(stop)
        savings = times[0] - times[1]
        winning = alt if equivalent and savings >= max(.10, times[0] * .12) else default
        reason = "measured" if equivalent else "media_changed"
        _save(profile, {"policy": list(winning), "reason": reason,
                        "sample_seconds": [round(x, 3) for x in times]})
        return winning, reason
    except KNOWN_ERRORS:
        check_cancelled(stop)
        forget(profile, default)
        return default, "sample_failed"
    finally:
        _LOCK.release()


def automatic():
    return os.environ.get("REVIEW_CPU_AUTOTUNE","1").strip() != "0"
