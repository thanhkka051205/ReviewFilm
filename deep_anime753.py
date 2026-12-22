"""Deep Anime Review Engine for Auto Review Studio v7.55.

Provides deterministic, pipeline-integrated logic for:
- 'Anime Review YouTube – Full Story AI' mode profile (`anime_youtube_full`)
- Story Map built from ALL trimmed events BEFORE scene selection (preserves discarded pool)
- Canonical seconds-based duration & real-TTS-calibrated syllable budget
- Cue-level anti-sub-reading detector (counts SOURCE cues merged/repeated, catches short dialogue
  like 'Đứng lại', 'Mau lên', 'Đi thôi', 'Cứu tôi', exempts bare character names)
- Strict 14-field JSON & evidence validation for review segments (ID-linked, NaN/Inf safe,
  OP/ED/trailer trim exclusion)
- Honest 10-criterion Quality Score (PASS / FAIL / NOT_CHECKED / UNKNOWN) with strict non-negative
  int validation; NO auto-export unless ALL required criteria PASS
- Structured error codes & 4 dedicated pipeline gates:
  SCRIPT_GATE, VOICE_GATE, TIMELINE_GATE, FINAL_GATE
- Real FFprobe MP4 post-render validator
- Content-hash cache fingerprinting
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

ENGINE_VERSION = "7.64"
PROMPT_VERSION = "deep_yt_v762"
ANIME_YT_PROFILE = "anime_youtube_full"
ANIME_YT_PRESET_NAME = "Anime Review YouTube – Full Story AI"

# Structured error codes (replace fragile Vietnamese keyword filtering)
ERR_SCRIPT_EMPTY = "SCRIPT_EMPTY"
ERR_STORY_MAP_MISSING = "STORY_MAP_MISSING"
ERR_FACTUAL_ERROR = "FACTUAL_ERROR"
ERR_CHARACTER_ERROR = "CHARACTER_ERROR"
ERR_MISSING_CRITICAL_EVENT = "MISSING_CRITICAL_EVENT"
ERR_SUB_COPY_LIMIT = "SUB_COPY_LIMIT"
ERR_VISUAL_MISMATCH = "VISUAL_MISMATCH"
ERR_REVIEW_NOT_CHECKED = "REVIEW_NOT_CHECKED"
ERR_DURATION_OUT_OF_RANGE = "DURATION_OUT_OF_RANGE"
ERR_TTS_MISMATCH = "TTS_MISMATCH"
ERR_VIDEO_CORRUPT = "VIDEO_CORRUPT"
ERR_SCHEMA_INVALID = "SCHEMA_INVALID"
ERR_BYPASS_FORBIDDEN = "BYPASS_FORBIDDEN"
ERR_AV_DESYNC = "AV_DESYNC"
ERR_GARBAGE_CUE = "GARBAGE_CUE"
ERR_DUPLICATE_LINE = "DUPLICATE_LINE"

YOUTUBE_FULL_STORY_OPTS: dict[str, Any] = {
    "mode": "review",
    "review_profile": ANIME_YT_PROFILE,
    "ratio": "16:9",
    "framing": "fit",
    "look": "neutral",
    "resize": 1080,
    "duration": 0.0,          # 0.0 = auto by content density (v7.56)
    "target_seconds": 0.0,    # 0.0 = auto by content density (v7.56)
    "duration_mode": "auto_content",
    "detail_level": "balanced",
    "gemini_billing_mode": "free",
    "gemini_vision_mode": "smart",
    "format": "both",
    "burn_sub": True,
    "background": True,
    "mask": False,
    "writer": "auto",
    "translation": "auto",
    "gemini_model": "auto",
    "cloud_sub": True,
    "engine743": "mix",
    "perspective743": "omniscient",
    "pace743": "measured",
    "draft743": False,        # NEVER emit raw-sub/unreviewed drafts in anime_youtube_full
    "rewrite": "auto",
    "shotcraft744": "deep",
    "voice_provider": "vieneu_clone",
    "voice_model": "VieNeu-TTS v3 Turbo",
    "speed": 1.0,
    "pause": 180,
    "original": 0,
    "voice_gain": 100,
    "fontsize": 38,
    "outline": 2,
    "margin": 42,
    "subtitle_mode": "auto",
    "subtitle_ocr": "smart",
    "subtitle_region": "bottom",
    "whisper": "large-v3-turbo",
}

CLICHE_PATTERNS = (
    r"\bmở đầu câu chuyện\b",
    r"\bxung đột nhanh chóng leo thang\b",
    r"\bđối mặt với hiểm nguy\b",
    r"\bcục diện dần thay đổi\b",
    r"\bđúng lúc này\b",
    r"\bngay lúc ấy\b",
    r"\bkhông ngờ rằng\b",
    r"\bthời khắc định mệnh\b",
    r"\bkinh thiên động địa\b",
    r"\bhạ màn\b",
    r"\bkhép lại hành trình\b",
    r"\bchương mới mở ra\b",
    r"\bhãy cùng chờ đón\b",
)
_CLICHE_RE = re.compile("|".join(CLICHE_PATTERNS), re.IGNORECASE)

_DIALOGUE_HINT_RE = re.compile(
    r"[?!…]|\b(anh|em|tôi|tao|mày|cậu|tớ|ngươi|ta|hắn|nàng|ông|bà|chị|chú|cô|bác|"
    r"không|chẳng|đừng|hãy|đi|đến|đây|đó|này|kia|sao|gì|ai|đâu|nào|thế|vậy|nhé|nha|ạ|"
    r"rồi|được|phải|muốn|biết|thấy|nghe|nói|làm|cứu|chạy|dừng|đứng|lại|mau|lên|thôi|chết|yêu|ghét|sợ|có|là)\b",
    re.IGNORECASE,
)

SHORT_IMPERATIVE_SET = frozenset({
    "đứng lại", "mau lên", "đi thôi", "cứu tôi", "chạy mau", "dừng lại",
    "cẩn thận", "mau đi", "đừng chạy", "im đi", "cút đi", "giúp tôi",
    "không được", "không thể nào", "chuyện gì thế", "đừng làm vậy",
})


def _norm_text(s: str) -> str:
    s = unicodedata.normalize("NFC", str(s or "")).casefold()
    s = re.sub(r"<[^>]*>|\{[^}]*\}", " ", s)
    s = re.sub(r"[^\w\sÀ-ỹ]", " ", s, flags=re.UNICODE)
    return " ".join(s.split())


def _syllable_count(s: str) -> int:
    return len([w for w in str(s or "").split() if re.search(r"[\wÀ-ỹ]", w)])


def _is_finite_num(v: Any) -> bool:
    if isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _validate_nonneg_int(val: Any, name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        raise ValueError(f"Trường '{name}' phải là số nguyên không âm (nhận: {val!r}).")
    return val


def _in_zones(start: float, end: float, zones: list[dict[str, Any]] | None) -> bool:
    if not zones:
        return False
    for z in zones:
        if not isinstance(z, dict):
            continue
        za = z.get("start", z.get("a"))
        zb = z.get("end", z.get("b"))
        if _is_finite_num(za) and _is_finite_num(zb):
            za_f, zb_f = float(za), float(zb)
            if zb_f > za_f and min(end, zb_f) - max(start, za_f) > 0.25:
                return True
    return False


def file_content_hash(path: Path | str, sample_bytes: int = 1024 * 1024) -> str:
    """Fast deterministic content hash (file size + head/tail SHA-256) for video cache keys."""
    p = Path(path)
    if not p.is_file():
        return ""
    sz = p.stat().st_size
    h = hashlib.sha256()
    h.update(str(sz).encode("utf-8"))
    with p.open("rb") as f:
        h.update(f.read(sample_bytes))
        if sz > sample_bytes * 2:
            f.seek(-sample_bytes, 2)
            h.update(f.read(sample_bytes))
    return h.hexdigest()[:24]


def resolve_target_seconds(
    opts: dict[str, Any],
    *,
    source_seconds: float = 0.0,
    trim_seconds: float = 0.0,
    episode_durations: list[float] | None = None,
    combined: bool = False,
) -> float:
    """Resolve canonical target duration in SECONDS without 450s->450m confusion."""
    ep_list = list(episode_durations or ([source_seconds] if source_seconds > 0 else []))
    n_eps = max(1, len(ep_list))
    ts = float(opts.get("target_seconds") or 0.0)
    dur_min = float(opts.get("duration") or 0.0)
    profile = str(opts.get("review_profile") or "")

    if ts > 0:
        return round(ts * n_eps, 1)
    if dur_min > 0:
        return round(dur_min * 60.0 * n_eps, 1)

    if ep_list:
        return round(
            sum(
                compute_duration_budget(
                    source_seconds=s,
                    trim_seconds=trim_seconds,
                    review_profile=profile,
                )["target_seconds"]
                for s in ep_list
            ),
            1,
        )
    return 450.0 if profile == ANIME_YT_PROFILE else 0.0


def compute_duration_budget(
    source_seconds: float,
    trim_seconds: float = 0.0,
    user_target_seconds: float = 0.0,
    wpm: float = 190.0,
    pause_overhead: float = 0.08,
    review_profile: str = "",
) -> dict[str, Any]:
    """Calculate target video duration (seconds) and Vietnamese syllable budget."""
    src = max(0.0, float(source_seconds or 0.0))
    trim = max(0.0, min(src * 0.5, float(trim_seconds or 0.0)))
    usable_sec = max(0.0, src - trim)
    src_min = src / 60.0
    is_yt = review_profile == ANIME_YT_PROFILE

    if user_target_seconds and user_target_seconds > 0:
        target_sec = float(user_target_seconds)
        if is_yt and 19.5 <= src_min <= 25.5 and abs(target_sec - 450.0) < 0.5:
            min_sec, max_sec = 420.0, 480.0
            rule = "20-25m (7-8m target)"
        else:
            rule = "user_custom"
            min_sec, max_sec = target_sec * 0.92, target_sec * 1.08
    elif src_min <= 10.0:
        target_sec = usable_sec * 0.45
        min_sec, max_sec = usable_sec * 0.35, usable_sec * 0.55
        rule = "5-10m (35-55%)"
    elif src_min <= 15.0:
        target_sec = usable_sec * 0.40
        min_sec, max_sec = usable_sec * 0.35, usable_sec * 0.45
        rule = "10-15m (35-45%)"
    elif src_min <= 25.0:
        target_sec = 450.0
        min_sec, max_sec = 420.0, 480.0
        rule = "20-25m (7-8m target)"
    elif src_min <= 30.0:
        target_sec = 540.0
        min_sec, max_sec = 480.0, 600.0
        rule = "25-30m (8-10m target)"
    elif src_min <= 50.0:
        target_sec = 900.0
        min_sec, max_sec = 720.0, 1080.0
        rule = "40-50m (12-18m target)"
    else:
        target_sec = max(450.0, usable_sec * 0.33)
        min_sec, max_sec = target_sec * 0.90, target_sec * 1.10
        rule = "long_form (~33% usable)"

    eff_wpm = max(120.0, min(260.0, float(wpm or 190.0)))
    usable_speech_min = (target_sec / 60.0) * (1.0 - max(0.0, min(0.25, pause_overhead)))
    target_syllables = max(50, round(usable_speech_min * eff_wpm))

    outline = {
        "hook_sec": round(min(15.0, max(8.0, target_sec * 0.03)), 1),
        "setup_sec": round(min(45.0, max(15.0, target_sec * 0.085)), 1),
        "development_sec": round(target_sec * 0.615, 1),
        "climax_sec": round(target_sec * 0.22, 1),
        "ending_sec": round(min(30.0, max(10.0, target_sec * 0.05)), 1),
    }

    return {
        "source_seconds": round(src, 1),
        "trim_seconds": round(trim, 1),
        "usable_seconds": round(usable_sec, 1),
        "target_seconds": round(target_sec, 1),
        "min_seconds": round(min_sec, 1),
        "max_seconds": round(max_sec, 1),
        "wpm": eff_wpm,
        "pause_overhead": pause_overhead,
        "target_syllables": target_syllables,
        "min_syllables": round(target_syllables * 0.92),
        "max_syllables": round(target_syllables * 1.08),
        "rule": rule,
        "outline": outline,
    }


def measure_tts_wpm(sample_text: str, sample_duration_seconds: float, fallback_wpm: float = 190.0) -> float:
    """Measure real TTS reading speed (Vietnamese syllables/min) from an actual WAV duration."""
    syl = _syllable_count(sample_text)
    if syl < 5 or not _is_finite_num(sample_duration_seconds) or float(sample_duration_seconds) <= 0.3:
        return fallback_wpm
    measured = (syl / float(sample_duration_seconds)) * 60.0
    return round(max(120.0, min(260.0, measured)), 1)


def plan_duration_adjustment(
    actual_seconds: float,
    min_seconds: float,
    max_seconds: float,
    target_seconds: float,
    discarded_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Determine if TTS/timeline duration needs automatic expansion or trimming."""
    act = float(actual_seconds or 0.0)
    if act < min_seconds:
        gap = round(target_seconds - act, 1)
        candidates = sorted(
            [e for e in (discarded_events or []) if isinstance(e, dict)],
            key=lambda e: int(e.get("importance", 0) or 0),
            reverse=True,
        )
        return {
            "action": "expand",
            "actual_seconds": round(act, 1),
            "deficit_seconds": round(min_seconds - act, 1),
            "target_gap_seconds": gap,
            "restore_event_ids": [str(e.get("event_id")) for e in candidates[:6] if e.get("event_id")],
            "note": (
                "Còn sự kiện chưa dùng để bổ sung."
                if candidates
                else "Nguồn không đủ sự kiện chưa dùng; cần người dùng quyết định."
            ),
        }
    if act > max_seconds:
        return {
            "action": "trim",
            "actual_seconds": round(act, 1),
            "excess_seconds": round(act - max_seconds, 1),
            "target_gap_seconds": round(act - target_seconds, 1),
            "restore_event_ids": [],
            "note": "Rút gọn tình tiết phụ (tier C/D/B thấp) và câu thừa.",
        }
    return {
        "action": "ok",
        "actual_seconds": round(act, 1),
        "deficit_seconds": 0.0,
        "excess_seconds": 0.0,
        "restore_event_ids": [],
        "note": "Thời lượng nằm trong khoảng mục tiêu.",
    }


def score_event(event: dict[str, Any]) -> tuple[int, str]:
    """Score a Story Map event from 0-100 and return (score, tier S/A/B/C/D)."""
    weights = (
        ("plot_impact", 22),
        ("mc_relevance", 15),
        ("causality", 14),
        ("drama", 12),
        ("twist", 10),
        ("setup_value", 10),
        ("visual_quality", 9),
        ("retention", 8),
    )
    total = 0.0
    for key, w in weights:
        val = event.get(key, 0.5)
        try:
            v = max(0.0, min(1.0, float(val)))
        except (TypeError, ValueError):
            v = 0.5
        total += v * w
    dup_penalty = max(0.0, min(1.0, float(event.get("redundancy", 0.0) or 0.0))) * 25.0
    final = max(0, min(100, round(total - dup_penalty)))
    if final >= 85:
        tier = "S"
    elif final >= 70:
        tier = "A"
    elif final >= 50:
        tier = "B"
    elif final >= 30:
        tier = "C"
    else:
        tier = "D"
    return final, tier


def build_story_map(
    scenes: list[dict[str, Any]],
    source_seconds: float = 0.0,
    trim_zones: list[dict[str, Any]] | None = None,
    episode_id: str = "ep01",
    ai_analyzed_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a scored Story Map from ALL trimmed scenes BEFORE selection.

    Unanalyzed fields are explicitly marked 'UNKNOWN' instead of fabricated defaults.
    Preserves full event metadata including shot_ids, evidence_ids, prev/next links.
    """
    events: list[dict[str, Any]] = []
    tiers = {"S": 0, "A": 0, "B": 0, "C": 0, "D": 0}
    ai_by_clip: dict[int, dict[str, Any]] = {}
    for ae in (ai_analyzed_events or []):
        if isinstance(ae, dict) and ae.get("clip_index") is not None:
            ai_by_clip[int(ae["clip_index"])] = ae

    for idx, sc in enumerate(scenes, 1):
        start = float(sc.get("source_in", sc.get("start", 0.0)) or 0.0)
        end = float(sc.get("source_out", sc.get("end", start + 1.0)) or (start + 1.0))
        if source_seconds > 0:
            end = min(end, source_seconds)
        if end <= start or _in_zones(start, end, trim_zones):
            continue

        clip_idx = int(sc.get("clip_index", idx))
        ai = ai_by_clip.get(clip_idx, {})
        has_ai = bool(ai)
        vis_desc = str(ai.get("visual_evidence") or sc.get("visual_description") or "")
        sub_desc = str(ai.get("subtitle_evidence") or sc.get("subtitle_evidence") or sc.get("dialogue") or "")
        action_desc = str(ai.get("action") or sc.get("action") or sc.get("text") or vis_desc or "UNKNOWN")

        if has_ai or any(k in sc for k in ("plot_impact", "mc_relevance", "causality")):
            src_f = {**sc, **ai}
            score, tier = score_event(src_f)
            confidence = float(src_f.get("confidence", 0.85 if has_ai else 0.7))
            status = "ANALYZED"
        else:
            # Do NOT fabricate high confidence from exclamation marks or position alone!
            score = 50
            tier = "B" if (vis_desc or sub_desc) else "C"
            confidence = 0.0
            status = "UNKNOWN"

        tiers[tier] += 1
        eid = str(ai.get("event_id") or sc.get("event_id") or f"{episode_id}_E{idx:03d}")
        shot_ids = list(ai.get("shot_ids") or sc.get("shot_ids") or [f"SH{clip_idx:03d}"])
        ev_ids = list(ai.get("evidence_ids") or sc.get("evidence_ids") or ([f"V{clip_idx:03d}"] if vis_desc else []) + ([f"D{clip_idx:03d}"] if sub_desc else []))
        if not ev_ids:
            ev_ids = [f"EV{clip_idx:03d}"]

        events.append(
            {
                "event_id": eid,
                "episode_id": episode_id,
                "clip_index": clip_idx,
                "start": round(start, 2),
                "end": round(end, 2),
                "characters": list(ai.get("characters") or sc.get("characters") or []),
                "action": action_desc[:260],
                "setting": str(ai.get("setting") or sc.get("setting") or "UNKNOWN"),
                "cause": str(ai.get("cause") or sc.get("cause") or "UNKNOWN"),
                "result": str(ai.get("result") or sc.get("result") or "UNKNOWN"),
                "visual_evidence": vis_desc,
                "subtitle_evidence": sub_desc,
                "evidence_ids": ev_ids,
                "shot_ids": shot_ids,
                "importance": score,
                "confidence": round(confidence, 3),
                "analysis_status": status,
                "tier": tier,
                "prev_event_id": events[-1]["event_id"] if events else "",
                "next_event_id": "",
            }
        )
    for i in range(len(events) - 1):
        events[i]["next_event_id"] = events[i + 1]["event_id"]
    return {
        "episode_id": episode_id,
        "events": events,
        "tiers": tiers,
        "count": len(events),
        "unknown_count": sum(1 for e in events if e["analysis_status"] == "UNKNOWN"),
    }


def _ngrams(tokens: list[str], n: int = 5) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _is_bare_name_or_term(raw: str, toks: list[str], exempt_terms: set[str]) -> bool:
    joined = " ".join(toks)
    if joined in exempt_terms:
        return True
    if joined in SHORT_IMPERATIVE_SET:
        return False
    if len(toks) <= 2 and not _DIALOGUE_HINT_RE.search(raw):
        return True
    return False


def detect_sub_reading(
    script_lines: list[str],
    source_cues: list[str],
    *,
    max_direct_quotes: int = 5,
    max_quote_ratio: float = 0.05,
    fuzzy_threshold: float = 0.78,
    character_names: list[str] | None = None,
) -> dict[str, Any]:
    """Cue-level anti-sub-reading detector.

    Counts SOURCE CUES copied (not just flagged review lines!):
    - If 6 source cues are merged into 2 narration lines -> copied_cue_count == 6 (FAIL!).
    - Tracks repeated copies of the same cue via `cue_repeat_counts`.
    - Catches short dialogue lines ('Đứng lại', 'Mau lên', 'Đi thôi', 'Cứu tôi').
    - Exempts bare character names / short non-dialogue terms.
    """
    norm_sources: list[tuple[str, str]] = []
    for idx, c in enumerate(source_cues, 1):
        nc = _norm_text(c)
        if nc:
            norm_sources.append((f"CUE{idx:03d}", nc))
    exempt_terms = {_norm_text(n) for n in (character_names or []) if _norm_text(n)}

    flagged: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    cliches: list[dict[str, Any]] = []
    seen_lines: dict[str, int] = {}
    cue_repeat_counts: dict[str, int] = {}
    copied_cue_instances = 0
    total_syllables = 0
    quoted_syllables = 0

    for idx, line in enumerate(script_lines, 1):
        raw = str(line or "").strip()
        nline = _norm_text(raw)
        if not nline:
            continue
        syl = _syllable_count(raw)
        total_syllables += syl

        if nline in seen_lines and syl >= 3:
            duplicates.append({"segment": idx, "duplicate_of": seen_lines[nline], "text": raw[:120]})
        else:
            seen_lines[nline] = idx

        cm = _CLICHE_RE.findall(raw)
        if cm:
            cliches.append({"segment": idx, "matches": list(dict.fromkeys(cm))})

        toks = nline.split()
        if _is_bare_name_or_term(raw, toks, exempt_terms):
            continue

        matched_cues: list[str] = []
        reason = ""
        score = 0.0

        # 1. Exact check for ALL source cues contained inside this line (counts 3 merged cues as 3!)
        for cid, sc in norm_sources:
            sc_toks = sc.split()
            if sc == nline:
                if len(sc_toks) >= 2 and (len(sc_toks) >= 3 or sc in SHORT_IMPERATIVE_SET or _DIALOGUE_HINT_RE.search(raw)):
                    matched_cues.append(cid)
                    reason = "exact_short_sub_match" if len(sc_toks) < 6 else "exact_sub_match"
                    score = 1.0
            elif len(sc_toks) >= 2 and (len(sc_toks) >= 3 or sc in SHORT_IMPERATIVE_SET):
                # Whole-phrase containment inside a merged review sentence
                if f" {sc} " in f" {nline} ":
                    matched_cues.append(cid)
                    reason = "merged_cue_copy"
                    score = 1.0

        # 2. Split-cue check (line is a verbatim >=4 token slice of a longer cue)
        if not matched_cues and len(toks) >= 4:
            for cid, sc in norm_sources:
                if f" {nline} " in f" {sc} " and len(sc) > len(nline) + 2:
                    matched_cues.append(cid)
                    reason = "split_cue_copy"
                    score = round(len(nline) / max(1, len(sc)), 3)
                    break

        # 3. N-gram contiguous overlap check
        if not matched_cues and len(toks) >= 4:
            n_sz = 5 if len(toks) >= 6 else 4
            lg = _ngrams(toks, n_sz)
            thresh = 0.45 if n_sz == 5 else 0.60
            for cid, sc in norm_sources:
                sg = _ngrams(sc.split(), n_sz)
                if lg and sg:
                    ov = len(lg & sg) / max(1, len(lg))
                    if ov >= thresh:
                        matched_cues.append(cid)
                        reason = "ngram_sub_copy" if n_sz == 5 else "short_ngram_sub_copy"
                        score = round(ov, 3)

        # 4. Fuzzy match against single cues
        if not matched_cues and len(toks) >= 3:
            eff_thresh = max(fuzzy_threshold, 0.86) if len(toks) < 6 else fuzzy_threshold
            for cid, sc in norm_sources:
                if abs(len(sc) - len(nline)) > max(10, len(nline) * 0.45):
                    continue
                r = SequenceMatcher(None, nline, sc).ratio()
                if r >= eff_thresh:
                    matched_cues.append(cid)
                    reason = "fuzzy_short_sub_copy" if len(toks) < 6 else "fuzzy_sub_copy"
                    score = round(r, 3)
                    break

        if matched_cues:
            unique_mc = list(dict.fromkeys(matched_cues))
            for cid in unique_mc:
                cue_repeat_counts[cid] = cue_repeat_counts.get(cid, 0) + 1
            copied_cue_instances += len(unique_mc)
            quoted_syllables += syl
            flagged.append(
                {
                    "segment": idx,
                    "reason": reason,
                    "similarity": score,
                    "cue_ids": unique_mc,
                    "cue_count": len(unique_mc),
                    "text": raw[:160],
                }
            )

    quote_ratio = (quoted_syllables / total_syllables) if total_syllables else 0.0
    sub_reading_count = copied_cue_instances  # counts SOURCE cues, NOT just len(flagged)!
    ok = sub_reading_count <= max_direct_quotes and quote_ratio <= max_quote_ratio
    return {
        "ok": ok,
        "sub_reading_count": sub_reading_count,
        "unique_copied_cues": len(cue_repeat_counts),
        "cue_repeat_counts": cue_repeat_counts,
        "flagged_segment_count": len(flagged),
        "max_direct_quotes": max_direct_quotes,
        "quote_ratio": round(quote_ratio, 4),
        "max_quote_ratio": max_quote_ratio,
        "total_syllables": total_syllables,
        "quoted_syllables": quoted_syllables,
        "flagged": flagged,
        "duplicates": duplicates,
        "cliches": cliches,
    }


def validate_story_map(story_map: dict[str, Any], source_seconds: float) -> list[str]:
    """Validate Story Map schema & timestamps; return list of human-readable errors."""
    errors: list[str] = []
    if not isinstance(story_map, dict):
        return ["Story Map không phải JSON object."]
    events = story_map.get("events")
    if not isinstance(events, list) or not events:
        errors.append("Story Map thiếu danh sách sự kiện (events).")
        return errors
    seen_ids: set[str] = set()
    for i, ev in enumerate(events, 1):
        if not isinstance(ev, dict):
            errors.append(f"Sự kiện #{i} sai định dạng.")
            continue
        eid = str(ev.get("event_id") or "").strip()
        if not eid:
            errors.append(f"Sự kiện #{i} thiếu event_id.")
        elif eid in seen_ids:
            errors.append(f"Trùng event_id: {eid}.")
        seen_ids.add(eid)
        a_raw, b_raw = ev.get("start"), ev.get("end")
        if not (_is_finite_num(a_raw) and _is_finite_num(b_raw)):
            errors.append(f"Sự kiện {eid or i} có timestamp không hợp lệ.")
            continue
        a, b = float(a_raw), float(b_raw)
        if a < 0 or b <= a or (source_seconds > 0 and b > source_seconds + 1.0):
            errors.append(f"Sự kiện {eid or i} có mốc thời gian ngoài phạm vi nguồn ({a:.1f}–{b:.1f}s).")
    return errors


def validate_review_segments(
    segments: list[dict[str, Any]],
    valid_event_ids: set[str],
    source_seconds: float,
    *,
    strict: bool = False,
    trimmed_zones: list[dict[str, Any]] | None = None,
    valid_evidence_ids: set[str] | None = None,
    valid_character_ids: set[str] | None = None,
) -> list[str]:
    """Validate structured review JSON segments (14-field strict mode for anime_youtube_full)."""
    errors: list[str] = []
    if not isinstance(segments, list) or not segments:
        return ["Kịch bản review trống."]
    required = ["segment_id", "narration", "source_start", "source_end", "event_ids"]
    if strict:
        required.extend(
            [
                "episode_id",
                "evidence_ids",
                "character_ids",
                "visual_clips",
                "estimated_voice_seconds",
                "factual_confidence",
                "direct_quote",
                "quote_reason",
                "needs_review",
            ]
        )
    seen_sids: set[str] = set()
    for i, seg in enumerate(segments, 1):
        if not isinstance(seg, dict):
            errors.append(f"Đoạn #{i} không phải object.")
            continue
        for key in required:
            if key not in seg:
                errors.append(f"Đoạn #{i} thiếu trường bắt buộc: {key}.")
        sid = str(seg.get("segment_id") or "").strip()
        if sid:
            if sid in seen_sids:
                errors.append(f"Trùng segment_id: {sid}.")
            seen_sids.add(sid)
        elif "segment_id" in seg:
            errors.append(f"Đoạn #{i} có segment_id trống.")
        if not str(seg.get("narration") or "").strip():
            errors.append(f"Đoạn #{i} có narration trống.")
        eids = seg.get("event_ids")
        if not isinstance(eids, list) or not eids:
            errors.append(f"Đoạn #{i} có event_ids trống hoặc sai định dạng.")
        elif valid_event_ids:
            missing = [e for e in eids if e not in valid_event_ids]
            if missing:
                errors.append(f"Đoạn #{i} tham chiếu event_id không tồn tại: {missing}.")
        if strict:
            ev_ids = seg.get("evidence_ids")
            if not isinstance(ev_ids, list) or not ev_ids:
                errors.append(f"Đoạn #{i} thiếu evidence_ids.")
            elif valid_evidence_ids:
                bad_ev = [e for e in ev_ids if e not in valid_evidence_ids]
                if bad_ev:
                    errors.append(f"Đoạn #{i} tham chiếu evidence_id không tồn tại: {bad_ev}.")
            cids = seg.get("character_ids")
            if valid_character_ids and isinstance(cids, list):
                bad_c = [c for c in cids if c not in valid_character_ids]
                if bad_c:
                    errors.append(f"Đoạn #{i} tham chiếu character_id không tồn tại: {bad_c}.")
            if not _is_finite_num(seg.get("estimated_voice_seconds")) or float(seg.get("estimated_voice_seconds", -1)) <= 0:
                errors.append(f"Đoạn #{i} có estimated_voice_seconds không hợp lệ.")
            if not _is_finite_num(seg.get("factual_confidence")):
                errors.append(f"Đoạn #{i} có factual_confidence không hợp lệ.")
            if seg.get("direct_quote") and not str(seg.get("quote_reason") or "").strip():
                errors.append(f"Đoạn #{i} có direct_quote=true nhưng thiếu quote_reason.")
        a_raw, b_raw = seg.get("source_start"), seg.get("source_end")
        if not (_is_finite_num(a_raw) and _is_finite_num(b_raw)):
            errors.append(f"Đoạn #{i} có timestamp lỗi (NaN/Inf/sai kiểu).")
            continue
        a, b = float(a_raw), float(b_raw)
        if a < 0 or b <= a or (source_seconds > 0 and b > source_seconds + 1.0):
            errors.append(f"Đoạn #{i} vượt thời lượng nguồn ({a:.1f}–{b:.1f}s).")
        if trimmed_zones and _in_zones(a, b, trimmed_zones):
            errors.append(f"Đoạn #{i} nằm trong vùng OP/ED/trailer đã cắt ({a:.1f}–{b:.1f}s).")
        vclips = seg.get("visual_clips")
        if isinstance(vclips, list) and trimmed_zones:
            for vc in vclips:
                if isinstance(vc, dict) and _is_finite_num(vc.get("start")) and _is_finite_num(vc.get("end")):
                    if _in_zones(float(vc["start"]), float(vc["end"]), trimmed_zones):
                        errors.append(f"Đoạn #{i} dùng visual_clip nằm trong vùng OP/ED/trailer.")
                        break
    return errors


def _mk_blocker(code: str, message: str, severity: str = "critical", segment_id: Any = None) -> dict[str, Any]:
    d: dict[str, Any] = {"code": code, "message": message, "severity": severity}
    if segment_id is not None:
        d["segment_id"] = segment_id
    return d


def compute_quality_score(report: dict[str, Any]) -> dict[str, Any]:
    """Honest 10-criterion Quality Score (0-100) + structured blockers.

    Rules:
    - Empty {} report -> total=0, all NOT_CHECKED, auto_export_allowed=False.
    - Every error count must be a non-negative integer.
    - NEVER defaults character_error_count=0, missing_a_events=0, or video_corrupt=False.
    - auto_export_allowed=True ONLY when ALL required criteria are PASS (not merely score >= 90!).
    """
    criteria_keys = (
        "accuracy",
        "character_accuracy",
        "completeness_s",
        "completeness_a",
        "visual_match",
        "storytelling_style",
        "anti_sub_reading",
        "duration_pacing",
        "av_sync",
        "video_integrity",
    )
    if not isinstance(report, dict) or not report:
        statuses = {k: "NOT_CHECKED" for k in criteria_keys}
        return {
            "total": 0,
            "auto_export_allowed": False,
            "statuses": statuses,
            "blockers": [_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa có dữ liệu kiểm duyệt (báo cáo trống).")],
            "breakdown": {k: 0 for k in criteria_keys},
        }

    blockers: list[dict[str, Any]] = []
    statuses: dict[str, str] = {}
    bd: dict[str, int] = {}

    def check_int(key: str, max_pts: int, penalty: int, err_code: str, label: str) -> None:
        if key not in report or report[key] is None:
            bd[key] = 0
            statuses[key] = "NOT_CHECKED"
            blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, f"Chưa kiểm tra {label}."))
            return
        try:
            n = _validate_nonneg_int(report[key], key)
        except ValueError as e:
            bd[key] = 0
            statuses[key] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
            return
        bd[key] = max(0, max_pts - n * penalty)
        statuses[key] = "PASS" if n == 0 else "FAIL"
        if n > 0:
            blockers.append(_mk_blocker(err_code, f"Có {n} lỗi {label}."))

    # 1. Content accuracy (15 pts)
    if "hallucination_count" in report and report["hallucination_count"] is not None:
        try:
            h = _validate_nonneg_int(report["hallucination_count"], "hallucination_count")
            bd["accuracy"] = max(0, 15 - h * 10)
            statuses["accuracy"] = "PASS" if h == 0 else "FAIL"
            if h > 0:
                blockers.append(_mk_blocker(ERR_FACTUAL_ERROR, f"Có {h} tình tiết bịa đặt / thiếu bằng chứng."))
        except ValueError as e:
            bd["accuracy"] = 0
            statuses["accuracy"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["accuracy"] = 0
        statuses["accuracy"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra độ chính xác nội dung."))

    # 2. Character accuracy (10 pts)
    if "character_error_count" in report and report["character_error_count"] is not None:
        try:
            ce = _validate_nonneg_int(report["character_error_count"], "character_error_count")
            bd["character_accuracy"] = max(0, 10 - ce * 5)
            statuses["character_accuracy"] = "PASS" if ce == 0 else "FAIL"
            if ce > 0:
                blockers.append(_mk_blocker(ERR_CHARACTER_ERROR, f"Có {ce} lỗi sai nhân vật."))
        except ValueError as e:
            bd["character_accuracy"] = 0
            statuses["character_accuracy"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["character_accuracy"] = 0
        statuses["character_accuracy"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra độ chính xác nhân vật."))

    # 3. Completeness S (12 pts)
    if "missing_s_events" in report and report["missing_s_events"] is not None:
        try:
            ms = _validate_nonneg_int(report["missing_s_events"], "missing_s_events")
            bd["completeness_s"] = max(0, 12 - ms * 6)
            statuses["completeness_s"] = "PASS" if ms == 0 else "FAIL"
            if ms > 0:
                blockers.append(_mk_blocker(ERR_MISSING_CRITICAL_EVENT, f"Thiếu {ms} sự kiện quyết định (tier S)."))
        except ValueError as e:
            bd["completeness_s"] = 0
            statuses["completeness_s"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["completeness_s"] = 0
        statuses["completeness_s"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra sự kiện tier S."))

    # 4. Completeness A (8 pts)
    if "missing_a_events" in report and report["missing_a_events"] is not None:
        try:
            ma = _validate_nonneg_int(report["missing_a_events"], "missing_a_events")
            bd["completeness_a"] = max(0, 8 - ma * 4)
            statuses["completeness_a"] = "PASS" if ma == 0 else "FAIL"
            if ma > 0:
                blockers.append(_mk_blocker(ERR_MISSING_CRITICAL_EVENT, f"Thiếu {ma} sự kiện quan trọng (tier A)."))
        except ValueError as e:
            bd["completeness_a"] = 0
            statuses["completeness_a"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["completeness_a"] = 0
        statuses["completeness_a"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra sự kiện tier A."))

    # 5. Visual match (20 pts)
    if "visual_mismatch_count" in report and report["visual_mismatch_count"] is not None:
        try:
            vm = _validate_nonneg_int(report["visual_mismatch_count"], "visual_mismatch_count")
            bd["visual_match"] = max(0, 20 - vm * 5)
            statuses["visual_match"] = "PASS" if vm == 0 else "FAIL"
            if vm > 0:
                blockers.append(_mk_blocker(ERR_VISUAL_MISMATCH, f"Có {vm} đoạn hình ảnh lệch lời kể."))
        except ValueError as e:
            bd["visual_match"] = 0
            statuses["visual_match"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["visual_match"] = 0
        statuses["visual_match"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra khớp hình ảnh - lời kể."))

    # 6. Storytelling style (15 pts)
    has_style = any(k in report and report[k] is not None for k in ("duplicate_count", "cliche_count", "garbage_count"))
    if has_style:
        try:
            dups = _validate_nonneg_int(report.get("duplicate_count", 0) or 0, "duplicate_count")
            cliches = _validate_nonneg_int(report.get("cliche_count", 0) or 0, "cliche_count")
            garbage = _validate_nonneg_int(report.get("garbage_count", 0) or 0, "garbage_count")
            bd["storytelling_style"] = max(0, 15 - dups * 3 - cliches * 1 - garbage * 3)
            statuses["storytelling_style"] = "PASS" if (dups == 0 and garbage == 0 and cliches <= 2) else "FAIL"
            if garbage > 0:
                blockers.append(_mk_blocker(ERR_GARBAGE_CUE, f"Có {garbage} câu rác OCR/watermark/tiêu đề."))
            if dups > 0:
                blockers.append(_mk_blocker(ERR_DUPLICATE_LINE, f"Có {dups} câu trùng lặp trong kịch bản."))
        except ValueError as e:
            bd["storytelling_style"] = 0
            statuses["storytelling_style"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["storytelling_style"] = 0
        statuses["storytelling_style"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra văn phong / trùng lặp."))

    # 7. Anti-sub-reading (10 pts)
    if "sub_reading_count" in report and report["sub_reading_count"] is not None:
        try:
            sc = _validate_nonneg_int(report["sub_reading_count"], "sub_reading_count")
            qr = float(report.get("quote_ratio", 0.0) or 0.0)
            bd["anti_sub_reading"] = max(0, 10 - sc * 2 - (3 if qr > 0.05 else 0))
            sub_fail = sc > 5 or qr > 0.05
            statuses["anti_sub_reading"] = "FAIL" if sub_fail else "PASS"
            if sub_fail:
                blockers.append(_mk_blocker(ERR_SUB_COPY_LIMIT, f"Sao chép phụ đề vượt ngưỡng ({sc} cue, {qr:.1%})."))
        except (ValueError, TypeError) as e:
            bd["anti_sub_reading"] = 0
            statuses["anti_sub_reading"] = "FAIL"
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, str(e)))
    else:
        bd["anti_sub_reading"] = 0
        statuses["anti_sub_reading"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra chống đọc phụ đề."))

    # 8. Duration & pacing (5 pts)
    if "duration_ok" in report and report["duration_ok"] is not None:
        dur_ok = bool(report["duration_ok"])
        bd["duration_pacing"] = 5 if dur_ok else 0
        statuses["duration_pacing"] = "PASS" if dur_ok else "FAIL"
        if not dur_ok:
            blockers.append(_mk_blocker(ERR_DURATION_OUT_OF_RANGE, "Thời lượng thành phẩm nằm ngoài khoảng mục tiêu."))
    else:
        bd["duration_pacing"] = 0
        statuses["duration_pacing"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra thời lượng thành phẩm."))

    # 9. AV sync (3 pts)
    if "av_desync" in report and report["av_desync"] is not None:
        desync = bool(report["av_desync"])
        bd["av_sync"] = 0 if desync else 3
        statuses["av_sync"] = "FAIL" if desync else "PASS"
        if desync:
            blockers.append(_mk_blocker(ERR_AV_DESYNC, "Lệch hình và tiếng nghiêm trọng."))
    else:
        bd["av_sync"] = 0
        statuses["av_sync"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra đồng bộ hình - tiếng."))

    # 10. Video integrity (2 pts)
    if "video_corrupt" in report and report["video_corrupt"] is not None:
        corrupt = bool(report["video_corrupt"])
        bd["video_integrity"] = 0 if corrupt else 2
        statuses["video_integrity"] = "FAIL" if corrupt else "PASS"
        if corrupt:
            blockers.append(_mk_blocker(ERR_VIDEO_CORRUPT, "File video đầu ra bị lỗi hoặc không mở được."))
    else:
        bd["video_integrity"] = 0
        statuses["video_integrity"] = "NOT_CHECKED"
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "Chưa kiểm tra tính toàn vẹn file video."))

    total = sum(bd.values())
    all_pass = all(v == "PASS" for v in statuses.values())
    return {
        "total": total,
        "auto_export_allowed": all_pass and total >= 90 and not blockers,
        "statuses": statuses,
        "blockers": blockers,
        "breakdown": bd,
    }


def evaluate_gate(gate_name: str, ctx: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one of 4 structured pipeline gates without fragile keyword filtering.

    Gates: SCRIPT_GATE | VOICE_GATE | TIMELINE_GATE | FINAL_GATE
    """
    blockers: list[dict[str, Any]] = []
    from integration764 import REVIEW_COUNTERS, VERSION, text_signature
    known = {"SUBTITLE_GATE", "SCRIPT_GATE", "VOICE_GATE", "TIMELINE_GATE", "FINAL_GATE"}

    def missing(message):
        blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, message))

    if gate_name not in known or not isinstance(ctx, dict):
        missing("Cổng hoặc báo cáo không hợp lệ.")
        return {"gate": gate_name, "passed": False, "status": "NOT_CHECKED", "blockers": blockers}

    require_durations = {"VOICE_GATE", "TIMELINE_GATE", "FINAL_GATE"}
    if gate_name in require_durations:
        dimensions = ("actual_seconds", "min_seconds", "max_seconds")
        values = [ctx.get(k) for k in dimensions]
        if not all(_is_finite_num(v) and type(v) is not bool and float(v) > 0 for v in values):
            missing("Thiếu thời lượng thực tế hoặc ngưỡng hợp lệ.")
            ctx = {**ctx, **dict.fromkeys(dimensions)}
        else:
            ctx = {**ctx, **dict(zip(dimensions, map(float, values)))}
            if ctx["min_seconds"] > ctx["max_seconds"]:
                missing("Giới hạn thời lượng bị đảo.")
    if gate_name == "SUBTITLE_GATE":
        if ctx.get("verified") is not True:
            missing("Chưa xác minh đủ phụ đề tiếng Việt từ dữ liệu hiện tại.")
    elif gate_name == "VOICE_GATE" and type(ctx.get("tts_mismatch")) is not bool:
        missing("Thiếu đối chiếu ASR với WAV.")
    elif gate_name == "TIMELINE_GATE":
        if type(ctx.get("av_desync")) is not bool:
            missing("Chưa đo đồng bộ hình–tiếng.")
        count = ctx.get("visual_mismatch_count")
        if type(count) is not int or count < 0:
            missing("Chưa kiểm tra đủ cảnh theo bản dựng hiện tại.")
            ctx = {**ctx, "visual_mismatch_count": 0}
    elif gate_name == "FINAL_GATE":
        if any(type(ctx.get(key)) is not bool for key in ("video_corrupt", "av_desync")):
            missing("Thiếu kết quả giải mã và đồng bộ trên thành phẩm.")
        if ctx.get("qc_status") != "PASS":
            missing("Kiểm duyệt thành phẩm chưa PASS.")
        if ctx.get("SUBTITLE_GATE_passed") is not True:
            missing("Cổng phụ đề chưa đạt.")

    if gate_name == "SCRIPT_GATE":
        if ctx.get("bypass_forbidden"):
            blockers.append(_mk_blocker(ERR_BYPASS_FORBIDDEN, "Không được dùng writer='extract' hoặc engine='classic' với anime_youtube_full."))
        if not ctx.get("story_map_ok"):
            blockers.append(_mk_blocker(ERR_STORY_MAP_MISSING, "Thiếu Story Map trước khi viết kịch bản."))
        if not ctx.get("script_lines"):
            blockers.append(_mk_blocker(ERR_SCRIPT_EMPTY, "Kịch bản trống."))
        if ctx.get("schema_errors"):
            blockers.append(_mk_blocker(ERR_SCHEMA_INVALID, "; ".join(ctx["schema_errors"][:3])))
        sub_check = ctx.get("sub_check") or {}
        if sub_check and not sub_check.get("ok", False):
            blockers.append(_mk_blocker(ERR_SUB_COPY_LIMIT, f"Sao chép phụ đề vượt ngưỡng ({sub_check.get('sub_reading_count', 0)} cue)."))
        if ctx.get("garbage_count", 0) > 0:
            blockers.append(_mk_blocker(ERR_GARBAGE_CUE, f"Có {ctx['garbage_count']} câu rác OCR/watermark."))
        rev = ctx.get("reviewer")
        if (
            not isinstance(rev, dict)
            or rev.get("status") != "CHECKED"
            or rev.get("version") != VERSION
            or rev.get("script_hash") != text_signature(ctx.get("script_lines") or [])
            or type(rev.get("chunks_checked")) is not int
            or rev["chunks_checked"] < 1
            or type(rev.get("event_count")) is not int
            or rev["event_count"] < 1
            or rev.get("events_covered") != rev["event_count"]
            or any(type(rev.get(key)) is not int or rev[key] < 0 for key in REVIEW_COUNTERS)
        ):
            blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, "AI Reviewer chưa hoàn tất kiểm duyệt độc lập."))
        else:
            if int(rev.get("hallucination_count", 0) or 0) > 0:
                blockers.append(_mk_blocker(ERR_FACTUAL_ERROR, f"Có {rev['hallucination_count']} tình tiết bịa đặt."))
            if int(rev.get("character_error_count", 0) or 0) > 0:
                blockers.append(_mk_blocker(ERR_CHARACTER_ERROR, f"Có {rev['character_error_count']} lỗi sai nhân vật."))
            if int(rev.get("missing_s_events", 0) or 0) > 0:
                blockers.append(_mk_blocker(ERR_MISSING_CRITICAL_EVENT, f"Thiếu {rev['missing_s_events']} sự kiện tier S."))
            if int(rev.get("missing_a_events", 0) or 0) > 0:
                blockers.append(_mk_blocker(ERR_MISSING_CRITICAL_EVENT, f"Thiếu {rev['missing_a_events']} sự kiện tier A."))
            if int(rev.get("visual_mismatch_count", 0) or 0) > 0:
                blockers.append(_mk_blocker(ERR_VISUAL_MISMATCH, f"Có {rev['visual_mismatch_count']} đoạn lệch hình ảnh."))

    elif gate_name == "VOICE_GATE":
        if ctx.get("tts_mismatch"):
            blockers.append(_mk_blocker(ERR_TTS_MISMATCH, "Giọng đọc TTS không khớp kịch bản (thiếu/lặp câu)."))
        act = ctx.get("actual_seconds")
        lo, hi = float(ctx.get("min_seconds", 0) or 0), float(ctx.get("max_seconds", 0) or 0)
        if act is not None and lo > 0 and hi > 0 and not (lo <= float(act) <= hi):
            blockers.append(_mk_blocker(ERR_DURATION_OUT_OF_RANGE, f"Thời lượng TTS {float(act):.1f}s ngoài khoảng {lo:.0f}–{hi:.0f}s."))

    elif gate_name == "TIMELINE_GATE":
        if ctx.get("visual_mismatch_count", 0) > 0:
            blockers.append(_mk_blocker(ERR_VISUAL_MISMATCH, f"Có {ctx['visual_mismatch_count']} đoạn hình ảnh lệch lời kể."))
        if ctx.get("av_desync"):
            blockers.append(_mk_blocker(ERR_AV_DESYNC, "Timeline bị lệch hình và tiếng."))
        act = ctx.get("actual_seconds")
        lo, hi = float(ctx.get("min_seconds", 0) or 0), float(ctx.get("max_seconds", 0) or 0)
        if act is not None and lo > 0 and hi > 0 and not (lo <= float(act) <= hi):
            blockers.append(_mk_blocker(ERR_DURATION_OUT_OF_RANGE, f"Thời lượng timeline {float(act):.1f}s ngoài khoảng {lo:.0f}–{hi:.0f}s."))

    elif gate_name == "FINAL_GATE":
        if ctx.get("video_corrupt"):
            blockers.append(_mk_blocker(ERR_VIDEO_CORRUPT, "File MP4 thành phẩm bị lỗi hoặc thiếu luồng hình/tiếng."))
        if ctx.get("av_desync"):
            blockers.append(_mk_blocker(ERR_AV_DESYNC, "File MP4 thành phẩm bị lệch hình - tiếng."))
        act = ctx.get("actual_seconds")
        lo, hi = float(ctx.get("min_seconds", 0) or 0), float(ctx.get("max_seconds", 0) or 0)
        if act is not None and lo > 0 and hi > 0 and not (lo <= float(act) <= hi):
            blockers.append(_mk_blocker(ERR_DURATION_OUT_OF_RANGE, f"Thời lượng MP4 thật {float(act):.1f}s ngoài khoảng {lo:.0f}–{hi:.0f}s."))
        for prior in ("SCRIPT_GATE", "VOICE_GATE", "TIMELINE_GATE"):
            if ctx.get(f"{prior}_passed") is not True:
                blockers.append(_mk_blocker(ERR_REVIEW_NOT_CHECKED, f"Cổng trước đó {prior} chưa đạt."))

    return {
        "gate": gate_name,
        "passed": len(blockers) == 0,
        "status": "PASS" if not blockers else "NOT_CHECKED" if all(x["code"] == ERR_REVIEW_NOT_CHECKED for x in blockers) else "FAIL",
        "blockers": blockers,
    }


def inspect_rendered_mp4(mp4_path: Path | str, min_seconds: float = 0.0, max_seconds: float = 0.0) -> dict[str, Any]:
    """Run real FFprobe validation on the rendered MP4 file."""
    p = Path(mp4_path)
    if not p.is_file() or p.stat().st_size == 0:
        return {"ok": False, "video_corrupt": True, "av_desync": None, "duration": 0.0, "error": "File MP4 không tồn tại hoặc rỗng."}
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(p)],
            timeout=20,
            text=True,
            encoding="utf-8",
        )
        info = json.loads(out)
    except Exception as exc:
        return {"ok": False, "video_corrupt": True, "av_desync": None, "duration": 0.0, "error": str(exc)[:180]}

    streams = info.get("streams") or []
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    dur = float((info.get("format") or {}).get("duration") or 0.0)
    def clock(rows):
        if not rows:
            return None, None
        entry = rows[0]
        try:
            start, length = float(entry["start_time"]), float(entry["duration"])
        except (ValueError, KeyError, TypeError):
            return None, None
        return (start, length) if math.isfinite(start) and math.isfinite(length) and length > 0 else (None, None)

    v_start, v_dur = clock(v_streams)
    a_start, a_dur = clock(a_streams)
    av_desync = None if None in (v_start, v_dur, a_start, a_dur) else (
        max(abs(v_start - a_start), abs(v_start + v_dur - a_start - a_dur)) > .125
    )
    corrupt = not (v_streams and a_streams and dur > 0.5)
    dur_ok = True if (min_seconds <= 0 or max_seconds <= 0) else (min_seconds <= dur <= max_seconds)
    return {
        "ok": (not corrupt) and (av_desync is False) and dur_ok,
        "video_corrupt": corrupt,
        "av_desync": av_desync,
        "duration": round(dur, 3),
        "video_duration": round(v_dur, 3) if v_dur is not None else None,
        "audio_duration": round(a_dur, 3) if a_dur is not None else None,
        "duration_ok": dur_ok,
        "has_video": bool(v_streams),
        "has_audio": bool(a_streams),
    }


def cache_fingerprint(payload: dict[str, Any]) -> str:
    """Build deterministic cache key tying results to content hashes, prompt, profile, model, TTS & timeline."""
    canonical = json.dumps(
        {
            "engine_version": ENGINE_VERSION,
            "prompt_version": PROMPT_VERSION,
            **{
                k: payload.get(k)
                for k in (
                    "review_profile",
                    "video_content_hash",
                    "source_hash",
                    "subtitle_hash",
                    "story_map_hash",
                    "character_memory_hash",
                    "scenes_hash",
                    "mode",
                    "target_seconds",
                    "model",
                    "script_hash",
                    "voice_provider",
                    "voice_model",
                    "ref_hash",
                    "speed",
                    "tts_hash",
                    "timeline_hash",
                )
            },
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def audit_pipeline_gate(
    script_lines: list[str],
    source_cues: list[str],
    *,
    review_profile: str = "",
    duration_seconds: float | None = None,
    min_seconds: float = 0.0,
    max_seconds: float = 0.0,
    story_map: dict[str, Any] | None = None,
    review_segments: list[dict[str, Any]] | None = None,
    source_seconds: float = 0.0,
    strict_segments: bool = False,
    trimmed_zones: list[dict[str, Any]] | None = None,
    reviewer_result: dict[str, Any] | None = None,
    visual_mismatch_count: int | None = None,
    av_desync: bool | None = None,
    video_corrupt: bool | None = None,
    character_names: list[str] | None = None,
) -> dict[str, Any]:
    """Run real automated audit returning structured blockers, sub_check, and honest Quality Score."""
    import viet742

    if not script_lines or not any(str(x or "").strip() for x in script_lines):
        qs = compute_quality_score({})
        qs["blockers"].insert(0, _mk_blocker(ERR_SCRIPT_EMPTY, "Kịch bản trống."))
        return {
            "engine_version": ENGINE_VERSION,
            "review_profile": review_profile,
            "auto_export_allowed": False,
            "blockers": qs["blockers"],
            "sub_check": {"ok": False, "sub_reading_count": 0, "unique_copied_cues": 0, "quote_ratio": 0.0, "flagged": [], "duplicates": [], "cliches": []},
            "garbage_cues": [],
            "segment_errors": ["Kịch bản trống."],
            "quality_score": qs,
        }

    sub_check = detect_sub_reading(script_lines, source_cues, character_names=character_names)
    garbage = [
        {"segment": i + 1, "text": str(x)[:80]}
        for i, x in enumerate(script_lines)
        if viet742.is_garbage_cue(str(x))
    ]
    seg_errors: list[str] = []
    valid_eids: set[str] = set()
    valid_ev_ids: set[str] = set()
    if isinstance(story_map, dict):
        for e in story_map.get("events", []):
            if isinstance(e, dict):
                if e.get("event_id"):
                    valid_eids.add(str(e["event_id"]))
                for ev_i in (e.get("evidence_ids") or []):
                    valid_ev_ids.add(str(ev_i))
    if review_segments is not None:
        seg_errors = validate_review_segments(
            review_segments,
            valid_eids,
            source_seconds=source_seconds,
            strict=strict_segments,
            trimmed_zones=trimmed_zones,
            valid_evidence_ids=valid_ev_ids or None,
        )

    dur_ok: bool | None = None
    if duration_seconds is not None and min_seconds > 0 and max_seconds > 0:
        dur_ok = min_seconds <= float(duration_seconds) <= max_seconds

    q_input: dict[str, Any] = {
        "sub_reading_count": sub_check["sub_reading_count"],
        "quote_ratio": sub_check["quote_ratio"],
        "duplicate_count": len(sub_check["duplicates"]),
        "cliche_count": len(sub_check["cliches"]),
        "garbage_count": len(garbage),
    }
    if dur_ok is not None:
        q_input["duration_ok"] = dur_ok
    if isinstance(reviewer_result, dict) and reviewer_result.get("status") != "NOT_CHECKED":
        for rk in ("hallucination_count", "character_error_count", "missing_s_events", "missing_a_events", "visual_mismatch_count"):
            if rk in reviewer_result and reviewer_result[rk] is not None:
                q_input[rk] = reviewer_result[rk]
    if visual_mismatch_count is not None:
        q_input["visual_mismatch_count"] = visual_mismatch_count
    if av_desync is not None:
        q_input["av_desync"] = av_desync
    if video_corrupt is not None:
        q_input["video_corrupt"] = video_corrupt

    qs = compute_quality_score(q_input)
    if seg_errors:
        qs["blockers"].extend([_mk_blocker(ERR_SCHEMA_INVALID, e) for e in seg_errors[:5]])
        qs["auto_export_allowed"] = False

    return {
        "engine_version": ENGINE_VERSION,
        "review_profile": review_profile,
        "auto_export_allowed": qs["auto_export_allowed"],
        "blockers": qs["blockers"],
        "sub_check": sub_check,
        "garbage_cues": garbage,
        "segment_errors": seg_errors,
        "duration_check": {
            "actual_seconds": duration_seconds,
            "min_seconds": min_seconds,
            "max_seconds": max_seconds,
            "ok": dur_ok,
        },
        "quality_score": qs,
    }


def build_youtube_writer_prompt(budget: dict[str, Any], story_map: dict[str, Any] | None = None) -> str:
    extra = ""
    if isinstance(story_map, dict) and story_map.get("events"):
        tiers = story_map.get("tiers") or {}
        extra = (
            f" Story Map toàn tập có {len(story_map['events'])} sự kiện "
            f"(S={tiers.get('S', 0)}, A={tiers.get('A', 0)}, B={tiers.get('B', 0)})."
            " Bắt buộc phủ hết các sự kiện tier S và A."
        )
    return (
        "Bạn là người dẫn chuyện review anime chuyên nghiệp trên YouTube (ngôi thứ ba). "
        "KHÔNG phải người dịch hay người đọc phụ đề. "
        "Viết theo nhóm sự kiện ngữ nghĩa trong Story Map đã xác minh, KHÔNG ép 1 câu = 1 dòng SRT hay 1 cảnh quay. "
        f"Mục tiêu thời lượng: {budget.get('target_seconds', 450):.0f} giây "
        f"(khoảng {budget.get('min_seconds', 420):.0f}–{budget.get('max_seconds', 480):.0f} giây, "
        f"~{budget.get('target_syllables', 1311)} tiếng tiếng Việt)."
        f"{extra} "
        "Ưu tiên 0 cue nguyên văn (tối đa 5 cue bất đắc dĩ, tổng <5% thời lượng). "
        "Chuyển toàn bộ hội thoại sang lời kể gián tiếp tự nhiên, mạch lạc, đúng nguyên nhân - kết quả. "
        "Cho phép một đoạn dùng nhiều góc hình và gộp nhiều sự kiện liên quan. "
        "BẮT BUỘC đi thẳng vào tình tiết thật ngay từ câu đầu. "
        "TUYỆT ĐỐI CẤM bịa tình tiết, bịa cảm xúc, thêm thông tin ngoài phim, "
        "hoặc dùng cụm sáo rỗng."
    )


def build_independent_reviewer_prompt() -> str:
    return (
        "Bạn là biên tập viên kiểm duyệt độc lập. Đối chiếu 100% đoạn kịch bản với Story Map, "
        "Character Memory, timestamp, hình ảnh và phụ đề nguồn. Kiểm tra: sai tên nhân vật, "
        "sai hành động/đối tượng, sai nguyên nhân-kết quả, tình tiết bịa đặt, thiếu sự kiện S/A, "
        "đọc nguyên sub, câu trùng lặp, câu vô nghĩa và lệch hình ảnh. Trả JSON có trường: "
        "hallucination_count, character_error_count, missing_s_events, missing_a_events, "
        "visual_mismatch_count, issues (danh sách theo segment_id kèm evidence_id, severity critical/major/minor, suggested_fix)."
    )


def recommend_adaptive_duration(
    source_seconds: float,
    trim_seconds: float = 0.0,
    story_map: dict[str, Any] | None = None,
    *,
    detail_level: str = "balanced",
    wpm: float = 190.0,
    pause_overhead: float = 0.08,
) -> dict[str, Any]:
    """Recommend flexible duration based on ACTUAL content density (v7.56).

    Does NOT force every 23-minute episode into 7-8 minutes!
    Two 23-minute episodes with different S/A/B event counts receive different targets.
    """
    src = max(0.0, float(source_seconds or 0.0))
    trim = max(0.0, min(src * 0.5, float(trim_seconds or 0.0)))
    usable = src - trim if src > 0 else 1200.0
    events = (story_map or {}).get("events") if isinstance(story_map, dict) else []
    tiers = ((story_map or {}).get("tiers") or {}) if isinstance(story_map, dict) else {}

    if events:
        s_cnt = int(tiers.get("S", 0) or sum(1 for e in events if e.get("tier") == "S"))
        a_cnt = int(tiers.get("A", 0) or sum(1 for e in events if e.get("tier") == "A"))
        b_cnt = int(tiers.get("B", 0) or sum(1 for e in events if e.get("tier") == "B"))
        # Weighted content density score (0.20 .. 0.62 of usable runtime)
        weighted = s_cnt * 1.6 + a_cnt * 1.15 + b_cnt * 0.55
        per_min = weighted / max(1.0, usable / 60.0)
        ratio = max(0.22, min(0.60, 0.20 + per_min * 0.14))
        reason = f"Phân tích {len(events)} sự kiện (S={s_cnt}, A={a_cnt}, B={b_cnt}) · mật độ {per_min:.2f} điểm/phút"
    else:
        ratio = 0.36
        reason = "Chưa có Story Map; dùng ước lượng cơ sở trung bình theo thời lượng khả dụng."

    detail_mult = {"concise": 0.78, "balanced": 1.0, "detailed": 1.28}.get(detail_level, 1.0)
    target_sec = min(usable * .85, max(min(120.0, usable * .22), usable * ratio * detail_mult))
    min_sec = target_sec * 0.85
    max_sec = max(target_sec, min(usable * 0.92, target_sec * 1.15))
    eff_wpm = max(120.0, min(260.0, float(wpm or 190.0)))
    target_syl = max(60, round((target_sec / 60.0) * (1.0 - max(0.0, min(0.25, pause_overhead))) * eff_wpm))
    return {
        "duration_mode": "auto_content",
        "detail_level": detail_level,
        "source_seconds": round(src, 1),
        "trim_seconds": round(trim, 1),
        "usable_seconds": round(usable, 1),
        "target_seconds": round(target_sec, 1),
        "min_seconds": round(min_sec, 1),
        "max_seconds": round(max_sec, 1),
        "density_ratio": round(ratio, 3),
        "target_syllables": target_syl,
        "reason": reason,
    }


def episode_duration_plan(opts, source_seconds, trim_seconds, story_map):
    """One plan for selector, writer and publish. Never read a magic target in Auto."""
    if not _is_finite_num(source_seconds) or source_seconds <= 0:
        raise ValueError("Thiếu thời lượng phim nguồn để lập kế hoạch.")
    manual = float(opts.get("target_seconds") or (float(opts.get("duration") or 0) * 60))
    if manual > 0:
        return compute_duration_budget(source_seconds, trim_seconds, manual,
                                       review_profile=str(opts.get("review_profile", "")))
    if not story_map or not story_map.get("events"):
        raise ValueError("Thiếu sự kiện Story Map để ước tính thời lượng tự động.")
    adaptive = recommend_adaptive_duration(
        source_seconds, trim_seconds, story_map,
        detail_level=opts.get("detail_level", "balanced"),
    )
    usable = max(0.001, source_seconds - trim_seconds)
    target = min(max(0.001, adaptive["target_seconds"]), usable * 0.85)
    anchor = compute_duration_budget(source_seconds, trim_seconds, target)
    return dict(anchor, **{k: adaptive[k] for k in ("duration_mode", "detail_level", "density_ratio", "reason")},
                min_seconds=round(target * .85, 3),
                max_seconds=round(min(usable, target * 1.15), 3), target_seconds=round(target, 3))


def pick_gemini_model(
    task: str = "writer",
    billing_mode: str = "free",
    available_models: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Select best Gemini model per task without defaulting Auto to Flash-Lite (v7.56).

    Never selects paid-only models when billing_mode == 'free'.
    """
    from model_access import GEMINI_DUAL, GEMINI_PAID, allowed

    # Preference order prioritizes reasoning/quality for writer & reviewer (NEVER flash-lite first!)
    if task in ("writer", "reviewer", "repair", "story_map"):
        free_pref = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
        paid_pref = ["gemini-3.1-pro-preview", "gemini-3.6-flash", "gemini-3.5-flash"]
    elif task in ("vision", "video"):
        free_pref = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]
        paid_pref = ["gemini-3.1-pro-preview", "gemini-3.6-flash", "gemini-3.5-flash"]
    else:
        free_pref = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
        paid_pref = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.1-pro-preview"]

    pref = paid_pref if billing_mode == "paid" else free_pref
    pool = available_models if available_models is not None else [
        {"id": m, "price": "dual" if m in GEMINI_DUAL else ("paid" if m in GEMINI_PAID else "unknown")}
        for m in (list(GEMINI_DUAL) + list(GEMINI_PAID))
    ]
    eligible = {
        str(m.get("id")): m
        for m in pool
        if isinstance(m, dict) and allowed(billing_mode, str(m.get("price", "unknown")))
    }
    for cand in pref:
        if cand in eligible:
            return {
                "model": cand,
                "task": task,
                "billing_mode": billing_mode,
                "price": eligible[cand].get("price", "unknown"),
                "verified": available_models is not None,
            }
    if eligible:
        first_id = sorted(eligible.keys())[0]
        return {
            "model": first_id,
            "task": task,
            "billing_mode": billing_mode,
            "price": eligible[first_id].get("price", "unknown"),
            "verified": available_models is not None,
        }
    return {"model": "", "task": task, "billing_mode": billing_mode, "price": "unknown", "verified": False}
