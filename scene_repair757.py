"""v7.57 Targeted Gemini Vision repair for empty/silent narration lines caught by Shotcraft A6.

Given a video path + timestamp window [start_s, end_s] + subtitle evidence + current line:
1. Extracts 1 midpoint JPEG frame via FFmpeg.
2. Sends the frame + subtitle + broken line to Gemini Vision (rotating keys & models via providers742).
3. Returns:
   - is_truly_silent: True if scene is just OP/ED/transition/music/black frame
   - repaired_text: clean Vietnamese narration line if real scene/action/dialogue was missed
   - reason: short Vietnamese explanation for the Shotcraft QA warning
"""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import providers742 as provider


def _extract_frame_b64(video_path: Path, timestamp_s: float) -> str:
    video_path = Path(video_path)
    if not video_path.is_file():
        return ""
    ts = max(0.0, float(timestamp_s or 0.0))
    with tempfile.TemporaryDirectory(prefix="sr757-") as td:
        out_jpg = Path(td) / "frame.jpg"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            "scale='min(640,iw)':-2",
            "-q:v",
            "5",
            str(out_jpg),
        ]
        try:
            subprocess.run(cmd, timeout=20, check=False, capture_output=True)
            if out_jpg.is_file() and out_jpg.stat().st_size > 200:
                return base64.b64encode(out_jpg.read_bytes()).decode("ascii")
        except Exception:
            return ""
    return ""


def inspect_and_repair_segment(
    video_path: Path | None,
    start_s: float,
    end_s: float,
    evidence_text: str = "",
    current_text: str = "",
) -> dict[str, Any]:
    """Ask Gemini Vision to check frame + subtitle + script line and decide silent vs repaired narration."""
    if not provider.configured():
        return {
            "checked": False,
            "is_truly_silent": True,
            "repaired_text": "",
            "reason": "Chưa có GEMINI_API_KEY để soi lại cảnh",
        }

    mid = (float(start_s or 0.0) + float(end_s or start_s or 0.0)) / 2.0
    img_b64 = _extract_frame_b64(video_path, mid) if video_path else ""

    prompt = (
        "Bạn là biên tập viên QA review phim tiếng Việt. "
        "Kiểm tra đoạn cảnh bị rỗng/im lặng sau:\n"
        f"- Thời gian: {float(start_s or 0):.2f}s → {float(end_s or 0):.2f}s\n"
        f"- Phụ đề/bằng chứng nguồn: {str(evidence_text or '(trống)')[:500]}\n"
        f"- Lời kịch bản hiện tại: {str(current_text or '(trống)')[:300]}\n"
        "Hãy xem khung hình đính kèm (nếu có) và trả JSON đúng mẫu:\n"
        '{"is_truly_silent": true/false, "repaired_text": "1 câu lời kể review tiếng Việt tự nhiên nếu cảnh có diễn biến thật, để trống nếu chỉ là chuyển cảnh/nhạc/OP/ED/màn đen", "reason": "giải thích ngắn gọn dưới 25 từ"}\n'
        "KHÔNG chép nguyên văn phụ đề lỗi, KHÔNG dùng từ viết tắt như NHK."
    )

    parts: list[dict[str, Any]] = [{"text": prompt}]
    if img_b64:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": img_b64}})

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 512,
            "responseMimeType": "application/json",
        },
    }

    last_err = ""
    for mname in provider.model_candidates():
        try:
            ans = provider.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{mname}:generateContent",
                "GEMINI_API_KEY",
                "x-goog-api-key",
                payload,
                model_name=mname,
            )
            cand = (ans.get("candidates") or [{}])[0]
            txt = "".join(
                p.get("text", "") for p in (cand.get("content", {}).get("parts") or []) if not p.get("thought")
            )
            obj = provider.parse_object(txt)
            repaired = " ".join(str(obj.get("repaired_text") or "").split())
            is_silent = bool(obj.get("is_truly_silent", not bool(repaired)))
            reason = str(obj.get("reason") or "").strip()[:160]
            return {
                "checked": True,
                "model": mname,
                "used_frame": bool(img_b64),
                "is_truly_silent": is_silent,
                "repaired_text": "" if is_silent else repaired,
                "reason": reason,
            }
        except Exception as exc:
            last_err = str(exc)
            provider.record_error("scene_repair757", last_err, model_name=mname)
            continue

    return {
        "checked": False,
        "is_truly_silent": True,
        "repaired_text": "",
        "reason": f"Không soi được bằng Gemini: {last_err[:120]}",
    }
