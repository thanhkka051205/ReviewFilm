"""v7.45 Hard-coded subtitle detection & clean removal helper.

Uses free local FFmpeg filters (soft blurred band / crop-safe zoom) by default,
and optionally bridges to YaoFANGUK/video-subtitle-remover (STTN/LaMA) if present
on the user's PC. Never requires paid APIs.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any


def find_vsr_backend() -> str | None:
    """Locate a local installation of YaoFANGUK/video-subtitle-remover if available."""
    for candidate in ("vsr", "video-subtitle-remover"):
        found = shutil.which(candidate)
        if found:
            return found
    for local_path in (
        Path(__file__).resolve().parent / "vendor" / "video-subtitle-remover" / "backend" / "main.py",
        Path(__file__).resolve().parent / "tools" / "video-subtitle-remover" / "backend" / "main.py",
    ):
        if local_path.is_file():
            return str(local_path)
    return None


def status() -> dict[str, Any]:
    vsr = find_vsr_backend()
    return {
        "vsr_installed": bool(vsr),
        "vsr_path": vsr or "",
        "modes": {
            "auto": "Tự động che mờ gọn dải sub gốc (hoặc VSR nếu đã cài)",
            "blur": "Làm mờ mịn dải sub dưới đáy (không đen xấu)",
            "crop": "Cắt nhẹ 10–12% đáy khung để sạch hoàn toàn sub chữ",
            "mask": "Che nền tối 18–22% đáy khung (phù hợp khi chèn sub mới)",
            "off": "Giữ nguyên khung gốc",
        },
    }


def ffmpeg_clean_filter(mode: str, width: int = 1280, height: int = 720, band_ratio: float = 0.16) -> str:
    """Return an FFmpeg video filter string that cleanly hides burned-in subtitles."""
    mode = (mode or "off").strip().lower()
    if mode in ("off", "none", ""):
        return ""
    h = max(2, int(round(height * max(0.08, min(0.28, band_ratio)))))
    h -= h % 2
    y = max(0, height - h)
    y -= y % 2
    if mode == "crop":
        crop_h = max(2, height - h)
        crop_h -= crop_h % 2
        return f"crop={width}:{crop_h}:0:0,scale={width}:{height}:flags=lanczos"
    if mode == "mask":
        return f"drawbox=x=0:y={y}:w={width}:h={h}:color=black@0.82:t=fill"
    # 'blur' and 'auto' use a clean Gaussian-style boxblur overlay so no harsh black bar appears.
    return f"split[main][sub];[sub]crop={width}:{h}:0:{y},boxblur=18:3,eq=brightness=-0.06[b];[main][b]overlay=0:{y}"
