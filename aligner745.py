"""v7.45 Forced alignment & smart auto-setup helpers.

Preferred aligner: MahmoudAshraf97/ctc-forced-aligner (BSD-2-Clause, PyTorch/MMS-300M,
supports Vietnamese 'vie'). Note: readbeyond/aeneas is intentionally NOT used as primary
because it targets Python 2.7/3.5, requires eSpeak C bindings, and uses AGPL-3.0.

Gracefully degrades to measured WAV duration + energy-based speech trimming when
ctc-forced-aligner is not installed locally (e.g., Windows Python 3.14 without CUDA).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np


def ctc_aligner_available() -> bool:
    """Check whether ctc-forced-aligner is installed in the current environment."""
    if shutil.which("ctc-forced-aligner"):
        return True
    try:
        import importlib.util

        return importlib.util.find_spec("ctc_forced_aligner") is not None
    except Exception:
        return False


def aligner_status() -> dict[str, Any]:
    available = ctc_aligner_available()
    return {
        "engine": "ctc-forced-aligner" if available else "energy-vad-fallback",
        "ctc_available": available,
        "aeneas_recommended": False,
        "reason": (
            "Sẵn sàng đồng bộ bằng CTC Forced Aligner (MMS-300M, hỗ trợ tiếng Việt)."
            if available
            else "Đang dùng đồng bộ độ dài WAV thực tế + cắt khoảng lặng (không cần cài PyTorch). Cài `pip install git+https://github.com/MahmoudAshraf97/ctc-forced-aligner.git` để bật ép đồng bộ cấp độ từ."
        ),
    }


def trim_silence_bounds(samples: np.ndarray, sr: int = 24000, thresh_ratio: float = 0.01) -> tuple[float, float]:
    """Return active speech (start_sec, end_sec) using lightweight RMS energy framing."""
    data = np.asarray(samples, dtype=np.float32).reshape(-1)
    if data.size == 0:
        return 0.0, 0.0
    frame = max(120, sr // 100)  # 10ms window
    pad = (-data.size) % frame
    framed = np.pad(data, (0, pad)).reshape(-1, frame)
    rms = np.sqrt(np.mean(framed * framed, axis=1) + 1e-12)
    peak = float(np.max(rms))
    if peak <= 1e-5:
        return 0.0, data.size / float(sr)
    thresh = max(1e-4, peak * thresh_ratio)
    active = np.flatnonzero(rms >= thresh)
    if active.size == 0:
        return 0.0, data.size / float(sr)
    start_s = max(0.0, (int(active[0]) - 2) * frame / float(sr))
    end_s = min(data.size / float(sr), (int(active[-1]) + 3) * frame / float(sr))
    return round(start_s, 3), round(max(start_s + 0.05, end_s), 3)


def align_sentence_audio(audio_path: Path, text: str, language: str = "vie") -> dict[str, Any]:
    """Align a single narration WAV to its text. Falls back smoothly if CTC is absent."""
    audio_path = Path(audio_path)
    if not audio_path.is_file():
        return {"ok": False, "engine": "missing", "segments": []}

    if ctc_aligner_available() and shutil.which("ctc-forced-aligner"):
        try:
            txt_file = audio_path.with_suffix(".align.txt")
            txt_file.write_text(text.strip(), encoding="utf-8")
            out_json = audio_path.with_suffix(".align.json")
            cmd = [
                "ctc-forced-aligner",
                "--audio_path",
                str(audio_path),
                "--text_path",
                str(txt_file),
                "--language",
                language,
                "--romanize",
                "--split_size",
                "sentence",
                "--out_path",
                str(out_json),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if res.returncode == 0 and out_json.is_file():
                import json

                data = json.loads(out_json.read_text(encoding="utf-8"))
                return {"ok": True, "engine": "ctc-forced-aligner", "segments": data.get("segments", [])}
        except Exception:
            pass

    try:
        import soundfile as sf

        data, sr = sf.read(str(audio_path), dtype="float32", always_2d=False)
        if data.ndim > 1:
            data = data.mean(axis=1)
        start_s, end_s = trim_silence_bounds(data, sr)
        return {
            "ok": True,
            "engine": "energy-vad-fallback",
            "segments": [{"start": start_s, "end": end_s, "text": text.strip()}],
        }
    except Exception:
        return {"ok": False, "engine": "error", "segments": []}


_DUB_HINT_RE = re.compile(r"(thuyết\s*minh|thuyet\s*minh|lồng\s*tiếng|long\s*tieng|vietsub\s*tm|dub)", re.I)
_VIETSUB_HINT_RE = re.compile(r"(viet[\s_-]*sub|vsub|phụ\s*đề\s*việt|phu\s*de\s*viet|sub\s*vi)", re.I)
_ANIME_HINT_RE = re.compile(r"(anime|animet|tập\s*\d+|tap\s*\d+|ep\s*\d+|ova|collector|senpai|kun|chan)", re.I)


def auto_detect_config(names: list[str], existing_opts: dict[str, Any] | None = None) -> dict[str, Any]:
    """Infer smart, zero-tweaking defaults from imported filenames.

    Never overwrites explicit user secrets or permission flags.
    """
    opts = dict(existing_opts or {})
    joined = " ".join(names or [])
    is_dub = bool(_DUB_HINT_RE.search(joined))
    is_vietsub = bool(_VIETSUB_HINT_RE.search(joined))
    is_anime = bool(_ANIME_HINT_RE.search(joined))
    ep_count = max(1, len(names or []))

    detected: dict[str, Any] = {
        "gemini_model": "auto",
        "script_mode745": "auto_full",
        "writer": "auto",
        "translation": "auto",
        "cloud_sub": True,
        "local743": True,
        "draft743": False,
        "shotcraft744": "fast" if ep_count >= 5 else "deep",
        "voice_provider": opts.get("voice_provider") if opts.get("voice_provider") in ("vieneu_tts", "vieneu_clone") else "vieneu_tts",
        "subtitle_clean_mode": "auto" if is_vietsub else "off",
        "mask": False,
        "music": True,
        "fast740": True,
        "genre": "anime_recap" if is_anime else opts.get("genre", "movie_recap"),
        "pause": 160,
        "speed": 1.02,
    }

    if is_dub:
        detected.update(
            source_language="vi",
            subtitle_mode="speech",
            subtitle_screen_lang="vi",
        )
    elif is_vietsub:
        detected.update(
            source_language="vi",
            subtitle_mode="screen",
            subtitle_screen_lang="vi",
            subtitle_ocr="smart",
            subtitle_region="bottom",
            rescue743=True,
        )
    else:
        detected.update(
            source_language="auto",
            subtitle_mode="auto",
            subtitle_screen_lang="auto",
            subtitle_ocr="smart",
            subtitle_region="bottom",
        )

    summary_parts = [
        f"Phát hiện {ep_count} video",
        "Anime" if is_anime else "Phim/Video",
        "Thuyết minh/Lồng tiếng" if is_dub else ("VietSub cứng" if is_vietsub else "Ngôn ngữ tự động"),
        "Mặc định Auto toàn tập + VieNeu + chặn lấy sub làm lời kể",
    ]
    return {
        "opts": detected,
        "summary": " · ".join(summary_parts),
        "is_dub": is_dub,
        "is_vietsub": is_vietsub,
        "is_anime": is_anime,
    }
