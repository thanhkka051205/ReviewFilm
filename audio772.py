"""Batch independent WAV conversions while keeping per-clip time boundaries."""
import hashlib
import os
import subprocess
from uuid import uuid4
from pathlib import Path

import soundfile as sf
from config import check_cancelled, RenderCancelledError
from subtitle732 import atomic_json, read_json


def checksum(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _run(group, rate, stop, command):
    from tts_omnivoice import _ffmpeg_atempo_chain
    temps = [src.with_name(uuid4().hex + ".tmp.wav") for src, _, _ in group]
    args = []
    for src, _, _ in group:
        args.extend(["-threads", "1", "-i", src])
    for i, (_, speed, _) in enumerate(group):
        args.extend(["-map", f"{i}:a:0", "-af", _ffmpeg_atempo_chain(speed),
                     "-ac", "1", "-ar", str(rate), "-threads", "1", temps[i]])
    try:
        check_cancelled(stop)
        if os.name == "nt" and len(subprocess.list2cmdline(list(map(str, args)))) > 28000:
            raise ValueError("Đường dẫn nhóm giọng quá dài.")
        command(args, stop, timeout=max(75, 15*len(group)))
        for temp in temps:
            info = sf.info(temp)
            if info.channels != 1 or info.samplerate != rate or info.frames < 1:
                raise ValueError("Sai thông số WAV sau đổi tốc độ.")
        for (_, _, dest), temp in zip(group, temps, strict=True):
            check_cancelled(stop)
            proof = dict(key=dest.stem, sha256=checksum(temp))
            temp.replace(dest)
            atomic_json(dest.with_suffix(".json"), proof)
    except RenderCancelledError:
        raise
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        check_cancelled(stop)
        if len(group) == 1:
            raise
        # An older FFmpeg build or a Windows path limit must not break the batch.
        for job in group:
            _run([job], rate, stop, command)
    finally:
        for temp in temps:
            temp.unlink(missing_ok=True)


def fitted(project, cues, voice, rate, stop, command):
    """Work in small windows. Do not load an entire episode's PCM into RAM."""
    from integration764 import signature
    if len(cues) != len(voice):
        raise ValueError("Số câu và đoạn giọng không khớp.")
    for offset in range(0, len(cues), 12):
        pending = {}
        rows = []
        for cue, item in zip(cues[offset:offset+12], voice[offset:offset+12], strict=True):
            check_cancelled(stop)
            src = project / item["wav"]
            info = sf.info(src)
            speed = cue["tempo"]
            dest = src
            if speed > 1.00001 or info.samplerate != rate or info.channels > 1:
                key = signature(["fit772", checksum(src), rate, speed])
                dest = src.with_name("fit_" + key[:32] + ".wav")
                if dest not in pending:
                    proof = read_json(dest.with_suffix(".json"), {}) if dest.is_file() else {}
                    if not (isinstance(proof, dict) and proof.get("key") == dest.stem
                            and proof.get("sha256") == checksum(dest)):
                        pending[dest] = (src, speed, dest)
            rows.append((cue, item, dest))
        if pending:
            _run(list(pending.values()), rate, stop, command)
        yield from rows
