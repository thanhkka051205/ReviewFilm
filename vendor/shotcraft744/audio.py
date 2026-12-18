"""Apache-2.0 · Vincentwei1021/video-shotcraft, assets/scripts/sfx-source.py.
Modified for Review Studio 7.44: only the offline audio analysis and hash
functions are retained. CLI, HTTP, manifest updates and downloads removed.
Source commit 94b137823f3ecc727b72b15bab47877f99f4d2b2.
"""
import array, hashlib, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path

def require_audio_tools():
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        raise ValueError("get/analyze require ffmpeg and ffprobe on PATH")


def analyze(path):
    require_audio_tools()
    path = Path(path).resolve()
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                            "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(path)],
                           capture_output=True, text=True, check=True)
    info = json.loads(probe.stdout)
    stream = info["streams"][0]
    channels = int(stream["channels"])
    if not 1 <= channels <= 8:
        raise ValueError("Expected an audio file with 1–8 channels")
    rate, window = 48000, 0.01
    block_size = int(rate * window) * channels * 4
    energies, peak, squares, samples = [], 0.0, 0.0, 0
    # Preserve channels: downmixing first can hide opposite-polarity peaks.
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ar", str(rate),
                               "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1"],
                              stdout=subprocess.PIPE, stderr=errors) as process:
            while True:
                raw = process.stdout.read(block_size)
                if not raw:
                    break
                values = array.array("f")
                values.frombytes(raw)
                if sys.byteorder != "little":
                    values.byteswap()
                energy = sum(v * v for v in values)
                energies.append(math.sqrt(energy / len(values)))
                peak = max(peak, max(abs(v) for v in values))
                squares += energy
                samples += len(values)
            if process.wait() != 0:
                errors.seek(0)
                raise ValueError(errors.read().decode("utf-8", errors="replace"))
    if not samples or not peak:
        raise ValueError("Audio is empty or silent")
    loudest = max(energies)
    active = [i for i, e in enumerate(energies) if e >= loudest * 0.01]
    duration = samples / (rate * channels)
    return {"codec": stream["codec_name"], "sample_rate": int(stream["sample_rate"]), "channels": channels,
            "duration_seconds": round(duration, 6), "sample_peak_dbfs": round(20 * math.log10(peak), 3),
            "rms_dbfs": round(20 * math.log10(math.sqrt(squares / samples)), 3),
            "energy_window_seconds": window,
            "energy_peak_seconds": round(min(duration, (energies.index(loudest) + 0.5) * window), 6),
            "active_start_seconds": round(active[0] * window, 6),
            "active_end_seconds": round(min(duration, (active[-1] + 1) * window), 6),
            "activity_threshold_db_below_peak_rms": -40}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()



