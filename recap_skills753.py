"""v7.53 Pure-Python Step 3-4 skill helpers inspired by:
- zenstory-ai/video-recap-skills (MIT): beat pacing budgets, shot-duration word targets,
  original-audio breathing room, and ending hook/cliffhanger roles.
- zcbacxc/movie-narrator: perspective-aware storytelling guides (omniscient/character/detective)
  and fast heuristic narration quality scoring to flag subtitle-like or repetitive lines.

Zero third-party dependencies. Safe to import on Windows Python 3.14.
"""

from __future__ import annotations

import math
import re
from typing import Any

# Average comfortable Vietnamese TTS narration pace (words per second)
VI_WPS = 3.1

PERSPECTIVE_HINTS = {
    "omniscient": "Góc nhìn toàn tri: dẫn mạch khách quan, nhấn nguyên nhân-kết quả và động cơ nhân vật.",
    "character": "Góc nhìn nhân vật chính: kể sát cảm xúc, suy tính và áp lực trước mỗi lựa chọn.",
    "detective": "Góc nhìn điều tra: nêu manh mối trước, giữ bí ẩn hợp lý rồi mới lật nút thắt.",
}


def compute_word_budget(duration_sec: float, role: str = "body") -> tuple[int, int]:
    """Return (target_words, max_words) adapted to shot duration (video-recap-skills pacing)."""
    dur = max(0.8, float(duration_sec or 4.0))
    # Leave ~12% breathing room so voiceover doesn't collide with next cut or require speedup
    usable = dur * (0.82 if role in ("hook", "cliffhanger") else 0.88)
    target = max(6, min(28, round(usable * VI_WPS)))
    max_w = max(target + 3, min(34, math.ceil(dur * VI_WPS * 1.05)))
    return target, max_w


def annotate_scenes_step3(scenes: list[dict[str, Any]], is_first_ep: bool = False, is_last_ep: bool = False) -> list[dict[str, Any]]:
    """Assign lightweight narrative beat roles & pacing budgets in Step 3 without extra LLM calls."""
    n = len(scenes)
    if not n:
        return scenes
    out = []
    for idx, sc in enumerate(scenes):
        c = dict(sc)
        pos = idx / max(1, n - 1) if n > 1 else 0.5
        if idx == 0 and is_first_ep:
            role = "hook"
        elif idx == n - 1:
            role = "cliffhanger" if not is_last_ep else "closing"
        elif pos < 0.22:
            role = "setup"
        elif pos < 0.72:
            role = "escalation"
        else:
            role = "turning_point"
        dur = float(c.get("duration_sec") or max(1.0, float(c.get("source_out", 0)) - float(c.get("source_in", 0))))
        target_w, max_w = compute_word_budget(dur, role)
        c["beat_role753"] = role
        c["aim_words"] = target_w
        c["max_words"] = max_w
        out.append(c)
    return out


def build_skill_prompt_block(selected: list[dict[str, Any]], perspective: str = "omniscient") -> str:
    """Compact prompt block injecting both repos' Step 4 rules without bloating token count."""
    p_hint = PERSPECTIVE_HINTS.get(str(perspective or "omniscient").lower(), PERSPECTIVE_HINTS["omniscient"])
    roles = []
    for c in selected:
        r = c.get("beat_role753")
        if r in ("hook", "turning_point", "cliffhanger", "closing"):
            roles.append(f"{c['clip_index']}:{r}")
    role_str = (", ".join(roles[:24]) if roles else "giữ nhịp tăng dần tự nhiên")
    return (
        f"[Quy tắc kể chuyện video-recap-skills + movie-narrator] {p_hint} "
        f"Nhịp vai trò cảnh: {role_str}. "
        "Mở ngắn gọn hút người xem, không lặp cụm từ mở đầu liên tiếp, "
        "giữ khoảng thở cho âm thanh gốc ở cảnh ngắn, và kết cảnh cuối bằng câu chốt/treo mạch sang tập sau."
    )


def score_narration_quality(text: str, duration_sec: float = 5.0, evidence_text: str = "") -> dict[str, Any]:
    """Fast heuristic QA score (0-100) modeled after movie-narrator content_quality checks."""
    t = " ".join(str(text or "").split())
    words = t.split()
    wc = len(words)
    target_w, max_w = compute_word_budget(duration_sec)
    score = 100
    issues = []

    if wc < 4:
        score -= 45
        issues.append("too_short")
    elif wc > max_w + 5:
        score -= 20
        issues.append("too_long")

    # Detect near-verbatim subtitle copying
    if evidence_text:
        ev_tokens = set(re.findall(r"\w+", evidence_text.lower()))
        tx_tokens = set(re.findall(r"\w+", t.lower()))
        if len(ev_tokens) >= 5 and tx_tokens:
            overlap = len(ev_tokens & tx_tokens) / max(1, len(ev_tokens))
            if overlap >= 0.88 and wc >= 6:
                score -= 22
                issues.append("subtitle_like")

    # Detect filler punctuation / awkward TTS endings
    if re.search(r"(\.\.\.|…|;;)", t):
        score -= 8
        issues.append("trailing_ellipsis")
    if re.search(r"\b(NHK|TV|BGM|OP|ED)\b", t):
        score -= 10
        issues.append("acronym_tts")

    return {
        "score": max(0, score),
        "words": wc,
        "target_words": target_w,
        "max_words": max_w,
        "issues": issues,
        "ok": score >= 65,
    }


def step_parallel_workers(stage: int, requested_workers: Any, episode_count: int, mode: str = "review", combined: bool = False) -> int:
    """Compute safe parallel episode worker count for Step 3 and Step 4."""
    ep_n = max(1, int(episode_count or 1))
    if ep_n <= 1:
        return 1
    try:
        req = int(requested_workers) if requested_workers not in (None, "", "auto") else 3
    except (ValueError, TypeError):
        req = 3
    req = max(1, min(6, req))
    if stage == 4:
        # Allow parallel multi-episode script generation for review batches!
        # Only serialize when narration rewrite explicitly chains combined episode tails.
        if mode == "narration" and combined:
            return 1
        return min(ep_n, max(2, req))
    return min(ep_n, req)
