"""Default review style policy for Auto Review Studio 7.74 FINAL R3.

Enforces Direct Chronological Story mode across prompts, timeline, TTS, QC, and render:
- Start immediately with the movie plot at 00:00 (no greeting, no channel/video intro).
- No separate hook and no pulling ending scenes to the beginning.
- No introduction section, no conclusion/summary section, no recap of already-told events.
- No like/share/subscribe/comment CTA.
- Strictly chronological order following film events.
- End at the last story event (keeping post-ending scenes if they belong to the main story).
- Natural, flowing Vietnamese narration; never read subtitles verbatim.
"""
from __future__ import annotations

import re
from typing import Any

STYLE_VERSION = "774.3-direct-chrono"
DEFAULT_STYLE = "direct_chronological"

DIRECT_CHRONO_RULES_VI = (
    "PHONG CÁCH MẶC ĐỊNH (7.74 FINAL R3 — KỂ TRỰC TIẾP THEO TRÌNH TỰ PHIM):\n"
    "- Vào thẳng nội dung phim ngay từ câu đầu tiên (00:00). KHÔNG chào hỏi, KHÔNG giới thiệu kênh hoặc giới thiệu video.\n"
    "- KHÔNG tạo hook riêng. KHÔNG lấy cảnh ở cuối phim đưa lên đầu để câu view.\n"
    "- KHÔNG tạo đoạn mở bài, KHÔNG tạo đoạn kết luận, KHÔNG tổng kết lại nội dung đã kể.\n"
    "- KHÔNG chèn lời kêu gọi like, share, subscribe, đăng ký kênh, theo dõi kênh hoặc bình luận.\n"
    "- Kể đúng trình tự thời gian diễn biến của phim từ đầu đến tình tiết cuối cùng.\n"
    "- Giữ nguyên tình tiết sau ending nếu đó là nội dung chính.\n"
    "- Văn phong tự nhiên, liền mạch, có nguyên nhân - hành động - kết quả; KHÔNG đọc lại phụ đề.\n"
)

_GREETING_RE = re.compile(
    r"(?i)^\s*(?:xin\s+chào|chào\s+mừng|chào\s+các\s+bạn|chào\s+mọi\s+người|hello|hi\s+mọi\s+người|"
    r"hôm\s+nay\s+(?:mình|chúng\s+ta|kênh|ad)\s+sẽ\s+(?:review|tóm\s+tắt|kể)|"
    r"trong\s+video\s+(?:này|hôm\s+nay)|chào\s+mừng\s+(?:các\s+bạn\s+)?đến\s+với\s+kênh)"
)
_CTA_RE = re.compile(
    r"(?i)(?:đừng\s+quên\s+(?:like|share|sub|đăng\s+ký|theo\s+dõi|bấm\s+chuông)|"
    r"hãy\s+(?:like|share|subscribe|đăng\s+ký\s+kênh|bấm\s+đăng\s+ký|theo\s+dõi\s+kênh)|"
    r"nhấn\s+(?:like|đăng\s+ký|theo\s+dõi|chuông)|"
    r"like\s*(?:,|và)?\s*share\s*(?:,|và)?\s*(?:sub|subscribe|đăng\s+ký)|"
    r"cho\s+(?:mình|kênh)\s+(?:một\s+)?(?:like|sub|đăng\s+ký)|"
    r"hẹn\s+gặp\s+lại\s+(?:các\s+bạn|mọi\s+người)\s+(?:ở|trong)\s+video)"
)
_CONCLUSION_RE = re.compile(
    r"(?i)^\s*(?:tóm\s+lại|tổng\s+kết|nhìn\s+chung|kết\s+luận|nói\s+chung\s+lại|"
    r"qua\s+(?:tập\s+phim|bộ\s+phim|câu\s+chuyện)\s+(?:này|trên)\s+chúng\s+ta\s+thấy|"
    r"trên\s+đây\s+là\s+(?:toàn\s+bộ|những|phần\s+review))"
)
_HOOK_LABEL_RE = re.compile(r"(?i)^(?:hook|intro|outro|cta|opening_hook|teaser_hook|mở\s*bài|kết\s*luận|kết\s*bài)$")


def _seg_text(seg: dict[str, Any]) -> str:
    return str(seg.get("narration") or seg.get("text") or seg.get("line") or "").strip()


def _seg_source_in(seg: dict[str, Any]) -> float | None:
    for k in ("source_in", "src_in", "start", "in"):
        if k in seg and seg[k] is not None:
            try:
                return float(seg[k])
            except (ValueError, TypeError):
                return None
    return None


def _seg_role(seg: dict[str, Any]) -> str:
    return str(seg.get("role") or seg.get("kind") or seg.get("section") or seg.get("type") or "").strip()


def audit_style(segments: list[dict[str, Any]], total_duration: float = 0.0) -> dict[str, Any]:
    """Audit narration segments against the Direct Chronological Story policy."""
    issues: list[dict[str, Any]] = []
    if not segments:
        return {"ok": True, "style_version": STYLE_VERSION, "issues": [], "counts": {}}

    n = len(segments)
    counts = {"intro_greeting": 0, "hook_role": 0, "ending_hook_pull": 0, "conclusion": 0, "cta": 0, "out_of_order": 0}
    prev_src_in: float | None = None

    for idx, seg in enumerate(segments):
        text = _seg_text(seg)
        role = _seg_role(seg)
        src_in = _seg_source_in(seg)

        if role and _HOOK_LABEL_RE.match(role):
            counts["hook_role"] += 1
            issues.append({
                "index": idx,
                "code": "BANNED_SECTION_ROLE",
                "role": role,
                "text": text[:120],
                "message": f"Loại bỏ đoạn '{role}' theo phong cách kể trực tiếp R3.",
            })

        if idx == 0 and text and _GREETING_RE.search(text):
            counts["intro_greeting"] += 1
            issues.append({
                "index": idx,
                "code": "INTRO_GREETING_FOUND",
                "text": text[:120],
                "message": "Phát hiện lời chào / giới thiệu kênh hoặc video ở đầu kịch bản.",
            })

        if text and _CTA_RE.search(text):
            counts["cta"] += 1
            issues.append({
                "index": idx,
                "code": "CTA_FOUND",
                "text": text[:120],
                "message": "Phát hiện lời kêu gọi like/share/subscribe/đăng ký kênh.",
            })

        if idx >= max(1, n - 2) and text and _CONCLUSION_RE.search(text):
            counts["conclusion"] += 1
            issues.append({
                "index": idx,
                "code": "CONCLUSION_SUMMARY_FOUND",
                "text": text[:120],
                "message": "Phát hiện đoạn kết luận / tổng kết nội dung ở cuối kịch bản.",
            })

        # Detect pulling an ending scene to the beginning as a hook.
        if idx == 0 and total_duration > 60.0 and src_in is not None and src_in > total_duration * 0.65:
            counts["ending_hook_pull"] += 1
            issues.append({
                "index": idx,
                "code": "ENDING_SCENE_PULLED_TO_FRONT",
                "source_in": round(src_in, 2),
                "total_duration": round(total_duration, 2),
                "message": f"Cảnh đầu tiên lấy từ {src_in:.1f}s/{total_duration:.1f}s (nghi lấy cảnh cuối phim làm hook).",
            })
        elif src_in is not None:
            if prev_src_in is not None and src_in + 15.0 < prev_src_in:
                counts["out_of_order"] += 1
                issues.append({
                    "index": idx,
                    "code": "OUT_OF_CHRONOLOGICAL_ORDER",
                    "source_in": round(src_in, 2),
                    "prev_source_in": round(prev_src_in, 2),
                    "message": f"Thứ tự thời gian bị đảo: cảnh {idx} bắt đầu ở {src_in:.1f}s sau cảnh {prev_src_in:.1f}s.",
                })
            prev_src_in = src_in if prev_src_in is None else max(prev_src_in, src_in)

    return {
        "ok": not issues,
        "style_version": STYLE_VERSION,
        "issues": issues,
        "counts": counts,
    }


def strip_banned_segments(segments: list[dict[str, Any]], total_duration: float = 0.0) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Remove greeting/hook/conclusion/CTA segments and return (cleaned, removed)."""
    if not segments:
        return [], []
    audit = audit_style(segments, total_duration=total_duration)
    drop_indices = {
        int(i["index"])
        for i in audit["issues"]
        if i["code"] in ("BANNED_SECTION_ROLE", "INTRO_GREETING_FOUND", "CTA_FOUND", "CONCLUSION_SUMMARY_FOUND", "ENDING_SCENE_PULLED_TO_FRONT")
    }
    cleaned = [s for idx, s in enumerate(segments) if idx not in drop_indices]
    removed = [s for idx, s in enumerate(segments) if idx in drop_indices]
    # Keep at least original if everything was flagged (let AI repair handle it)
    if not cleaned:
        return list(segments), []
    return cleaned, removed


def inject_style_prompt(prompt: str) -> str:
    """Ensure every AI script prompt includes the R3 Direct Chronological Story rules."""
    p = str(prompt or "")
    if STYLE_VERSION in p or "KHÔNG tạo hook riêng" in p:
        return p
    return f"{DIRECT_CHRONO_RULES_VI}\n{p}"
