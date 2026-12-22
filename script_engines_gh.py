"""Unified free GitHub script-writing engine integration for Auto Review Studio v7.42.

Integrates the core script-writing, QA, retention, perspective, and multi-candidate
drafting workflows from two open-source repositories with zero heavy dependencies
and full Python 3.11–3.14 Windows compatibility:

1. AI-Content-Studio (DEFAULT / ``auto``):
   https://github.com/naqashafzal/AI-Content-Studio
   - Multi-agent prompt pipeline (Strategy/Hook -> CreativeDirector -> QA rubric)
   - Pre-render 5-Persona Audience Retention heuristic simulator
   - Self-healing QA gate (flags / triggers rewrite when score < 80)
   - Packaging/SEO helpers (A/B titles, 2-3 word thumbnail overlay, pinned comment)

2. movie-narrator (``movie_narrator``):
   https://github.com/zcbacxc/movie-narrator
   - Narrator perspective selector (omniscient / character / detective)
   - Multi-candidate horse race (generate N draft variants, auto-pick highest score)
   - 16-step soft-degrading stage metadata & human-readable ``script.md`` export

3. ``hybrid`` combines movie-narrator perspective + multi-candidate selection with
   AI-Content-Studio QA self-healing & 5-persona retention checks.

4. ``classic`` keeps the original v7.42 prompt pipeline untouched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SCRIPT_ENGINES: Dict[str, Dict[str, str]] = {
    "auto": {
        "label": "Auto · AI-Content-Studio (Mặc định)",
        "source": "https://github.com/naqashafzal/AI-Content-Studio",
        "description": "Đa agent (Hook -> Kể chuyện -> QA tự sửa <80 điểm) + mô phỏng giữ chân 5 nhóm khán giả + cache cục bộ.",
    },
    "movie_narrator": {
        "label": "Movie Narrator (Đa góc nhìn · Đua bản nháp)",
        "source": "https://github.com/zcbacxc/movie-narrator",
        "description": "Chọn góc nhìn người kể (Toàn tri / Nhân vật / Trinh thám), chạy đua 1–3 bản nháp chọn bản tốt nhất, xuất script.md.",
    },
    "hybrid": {
        "label": "Kết hợp cả 2 (AI-Content-Studio + Movie Narrator)",
        "source": "https://github.com/naqashafzal/AI-Content-Studio + https://github.com/zcbacxc/movie-narrator",
        "description": "Lấy góc nhìn & đua bản nháp của Movie Narrator rồi qua vòng QA tự sửa & giữ chân khán giả của AI-Content-Studio.",
    },
    "classic": {
        "label": "Bản gốc v7.42 (Giữ nguyên)",
        "source": "builtin",
        "description": "Giữ nguyên luồng prompt gốc của Auto Review Studio v7.42.",
    },
}

PERSPECTIVES: Dict[str, str] = {
    "omniscient": "Toàn tri (Người kể đứng ngoài, bao quát mạch phim)",
    "character": "Góc nhìn nhân vật (Bám sát động cơ & cảm xúc nhân vật chính có căn cứ)",
    "detective": "Trinh thám (Lần theo manh mối, đặt câu hỏi bí ẩn & lật mở)",
}

# Known wrapper keys that LLMs sometimes emit instead of "segments".
_SEGMENT_LIST_KEYS = (
    "segments",
    "scenes",
    "items",
    "narration_segments",
    "results",
    "clips",
    "lines",
    "story",
    "script",
    "output",
)

# Known keys that LLMs sometimes emit instead of "narration_text".
_TEXT_KEYS = (
    "narration_text",
    "narration",
    "voiceover",
    "text",
    "content",
    "line",
    "script",
    "summary",
)

# Common Vietnamese abbreviation/acronym pitfalls the user prefers written naturally.
_ABBREV_PATTERNS = (
    (re.compile(r"\bNHK\b"), "đài truyền hình Nhật Bản"),
)


def normalize_engine(value: Any) -> str:
    raw = str(value or "auto").strip().lower()
    if raw in ("ai_content_studio", "ai-content-studio", "default", ""):
        return "auto"
    if raw in ("movie-narrator", "narrator", "mn"):
        return "movie_narrator"
    if raw in ("both", "combo"):
        return "hybrid"
    if raw in SCRIPT_ENGINES:
        return raw
    return "auto"


def normalize_perspective(value: Any) -> str:
    raw = str(value or "omniscient").strip().lower()
    if raw in PERSPECTIVES:
        return raw
    return "omniscient"


def normalize_race_candidates(value: Any) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 1
    return max(1, min(3, n))


def strip_and_repair_json_text(raw_text: str) -> str:
    """Strip markdown fences, extract balanced JSON, and remove trailing commas."""
    txt = (raw_text or "").strip()
    if not txt:
        return ""
    if "```" in txt:
        m_fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", txt, flags=re.I)
        if m_fence:
            txt = m_fence.group(1).strip()
        else:
            txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.I)
            txt = re.sub(r"\s*```$", "", txt).strip()
    # Remove trailing commas before } or ] (common local-LLM syntax hiccup).
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    return txt


def _coerce_segment_dict(item: Any, fallback_clip_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Coerce a loosely shaped segment dict into the canonical v7.42 contract."""
    if isinstance(item, str):
        text = item.strip()
        if not text:
            return None
        row: Dict[str, Any] = {"narration_text": text}
        if fallback_clip_id is not None:
            row["clip_indices"] = [fallback_clip_id]
        return row
    if not isinstance(item, dict):
        return None
    row = dict(item)
    if not isinstance(row.get("narration_text"), str) or not row.get("narration_text", "").strip():
        for k in _TEXT_KEYS:
            val = row.get(k)
            if isinstance(val, str) and val.strip():
                row["narration_text"] = val.strip()
                break
    if not any(row.get(k) for k in ("clip_indices", "clip_index", "clip_id", "scene_id", "scene_index", "clip_ids")):
        if fallback_clip_id is not None:
            row["clip_indices"] = [fallback_clip_id]
    return row


def normalize_segments_payload(
    raw: Any,
    group_clip_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Normalize LLM responses into ``{"segments": [...], "cast": [...]}``.

    Prevents spurious ``Cần mảng segments`` failures caused by valid outputs wrapped
    in alias keys (``scenes``, ``items``, ``data.segments``), bare JSON arrays, or
    single-object responses from local/free models.
    """
    cast: List[Any] = []
    segs: Optional[List[Any]] = None

    if isinstance(raw, list):
        segs = raw
    elif isinstance(raw, dict):
        if isinstance(raw.get("cast"), list):
            cast = raw["cast"]
        for key in _SEGMENT_LIST_KEYS:
            val = raw.get(key)
            if isinstance(val, list):
                segs = val
                break
        # Check one level of nesting (e.g. {"data": {"segments": [...]}}).
        if segs is None:
            for wrap_key in ("data", "result", "response", "payload"):
                nested = raw.get(wrap_key)
                if isinstance(nested, dict):
                    if not cast and isinstance(nested.get("cast"), list):
                        cast = nested["cast"]
                    for key in _SEGMENT_LIST_KEYS:
                        val = nested.get(key)
                        if isinstance(val, list):
                            segs = val
                            break
                    if segs is not None:
                        break
                elif isinstance(nested, list):
                    segs = nested
                    break
        # Single segment dict fallback when LLM omitted the outer array.
        if segs is None and any(isinstance(raw.get(k), str) and raw.get(k).strip() for k in _TEXT_KEYS):
            segs = [raw]

    if not isinstance(segs, list):
        raise ValueError("Cần mảng segments.")

    allowed = list(group_clip_ids or [])
    normalized_segs: List[Dict[str, Any]] = []
    for idx, item in enumerate(segs):
        fallback_cid = None
        if len(allowed) == 1:
            fallback_cid = allowed[0]
        elif idx < len(allowed):
            fallback_cid = allowed[idx]
        coerced = _coerce_segment_dict(item, fallback_clip_id=fallback_cid if (len(segs) == len(allowed) or len(allowed) == 1) else None)
        if coerced is not None:
            normalized_segs.append(coerced)

    out: Dict[str, Any] = {"segments": normalized_segs, "cast": cast}
    if isinstance(raw, dict):
        for extra in ("checks", "question", "open_threads", "qa_note"):
            if extra in raw:
                out[extra] = raw[extra]
    return out


def augment_instruction(
    base_instruction: str,
    *,
    engine: str = "auto",
    perspective: str = "omniscient",
    candidate_index: int = 0,
    first_block: bool = False,
) -> str:
    """Append concise role/style instructions inspired by the chosen GitHub repo."""
    eng = normalize_engine(engine)
    persp = normalize_perspective(perspective)

    schema_guard = (
        "\n\n[ĐỊNH DẠNG BẮT BUỘC]: Chỉ trả về MỘT đối tượng JSON hợp lệ dạng "
        '{"segments":[{"clip_indices":[<mã_số_nguyên>],"narration_text":"...","evidence_id":"<mã D/V>","support_ids":[],"angle_ids":[]}],"cast":[]}. '
        "Không kèm giải thích ngoài JSON, không bỏ sót bất kỳ mã vùng nào trong available_clips. "
        "Viết đầy đủ tên riêng/cơ quan bằng tiếng Việt tự nhiên, tránh từ viết tắt khó nghe khi đọc TTS."
    )

    if eng == "classic":
        return base_instruction + schema_guard

    blocks: List[str] = [base_instruction]

    if eng in ("auto", "hybrid"):
        hook_note = (
            " Đây là đoạn mở đầu: tạo câu mở màn (3 giây đầu) súc tích, nêu tình thế gây tò mò có thật trong dữ kiện."
            if first_block
            else " Giữ nhịp chuyển mạch gọn, liền ý với previous_text, không mở lại hook."
        )
        blocks.append(
            "\n\n[AI-CONTENT-STUDIO · ĐA AGENT]: "
            "Bước 1 (Strategy/Hook): xác định xung đột chính và lý do người xem cần xem tiếp." + hook_note + " "
            "Bước 2 (CreativeDirector): dùng câu văn nói tiếng Việt tự nhiên, đổi nhịp câu dài/ngắn hợp lý, "
            "không lặp cụm mở đầu giống nhau giữa các đoạn. "
            "Bước 3 (QA Self-Check >=80/100): tự loại bỏ câu liệt kê khô cứng, từ lặp, lời dẫn thừa, "
            "và đảm bảo 100% chi tiết bám đúng evidence_catalog."
        )

    if eng in ("movie_narrator", "hybrid"):
        persp_guide = {
            "omniscient": "kể ngôi thứ ba toàn tri, điềm đạm, bao quát rõ nguyên nhân và hệ quả.",
            "character": "bám sát hành động, mục tiêu và sự thay đổi tâm thế của nhân vật trung tâm (chỉ theo bằng chứng có thật, không tự bịa nội tâm).",
            "detective": "kể theo nhịp lần theo manh mối, nhấn mạnh các chi tiết bất thường và câu hỏi bỏ ngỏ trước bước ngoặt.",
        }[persp]
        blocks.append(
            f"\n\n[MOVIE-NARRATOR · GÓC NHÌN {persp.upper()}]: {persp_guide}"
        )
        if candidate_index == 1:
            blocks.append(" [Bản ứng viên #2]: ưu tiên nhịp nhanh, súc tích, nhấn mạnh cao trào và động cơ.")
        elif candidate_index == 2:
            blocks.append(" [Bản ứng viên #3]: ưu tiên mạch cảm xúc mượt mà, câu nối tự nhiên giữa các tình tiết.")

    blocks.append(schema_guard)
    return "".join(blocks)


def clean_tts_abbreviations(text: str) -> str:
    out = text
    for pattern, replacement in _ABBREV_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def score_segments(rows: List[Dict[str, Any]], group: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Lightweight deterministic QA + 5-Persona retention scoring (0–100)."""
    if not rows:
        return {"score": 0, "personas": {}, "notes": ["Không có đoạn lời kể."]}

    texts = [str(r.get("narration_text") or "").strip() for r in rows]
    word_counts = [len(t.split()) for t in texts]
    total_words = sum(word_counts)

    # 1. Busy Scroller (hook & brevity)
    first_words = word_counts[0] if word_counts else 0
    hook_ok = 8 <= first_words <= 45
    busy_scroller = 88 if hook_ok else 72

    # 2. Skeptical Fact-Checker (evidence coverage)
    ev_hits = sum(1 for r in rows if r.get("evidence_id"))
    fact_checker = int(round(100 * ev_hits / max(1, len(rows))))

    # 3. Niche Enthusiast (non-empty substantive narration)
    avg_len = total_words / max(1, len(rows))
    aim_fit = 0
    for r, c in zip(rows, group):
        wc = len(str(r.get("narration_text") or "").split())
        max_w = int(c.get("max_words") or 65)
        aim_w = int(c.get("aim_words") or max(10, max_w // 2))
        if max(4, int(aim_w * 0.45)) <= wc <= int(max_w * 1.15):
            aim_fit += 1
    niche_score = int(round(65 + 35 * aim_fit / max(1, len(rows))))

    # 4. Visual & Pacing Critic (repetition & opening diversity)
    openers = [" ".join(t.lower().split()[:3]) for t in texts if t.split()]
    unique_ratio = len(set(openers)) / max(1, len(openers))
    pacing_score = int(round(55 + 45 * unique_ratio))

    # 5. Story & Payoff Viewer (smooth Vietnamese transitions)
    connectors = ("thế là", "ngay lúc", "ai ngờ", "vừa lúc", "trong khi", "cuối cùng", "vì vậy", "nhưng", "tuy nhiên", "sau đó", "khiến", "bất ngờ")
    joined = " ".join(texts).lower()
    conn_hits = sum(1 for kw in connectors if kw in joined)
    payoff_score = min(98, 68 + conn_hits * 6 + (8 if avg_len >= 10 else 0))

    # Penalty for harsh acronyms
    abbrev_penalty = 0
    if re.search(r"\bNHK\b", " ".join(texts)):
        abbrev_penalty = 6

    overall = max(
        0,
        min(
            100,
            int(round((busy_scroller + fact_checker + niche_score + pacing_score + payoff_score) / 5)) - abbrev_penalty,
        ),
    )

    notes: List[str] = []
    if pacing_score < 78:
        notes.append("Một vài câu mở đầu hơi lặp.")
    if niche_score < 78:
        notes.append("Độ dài một số đoạn lệch mục tiêu.")
    if abbrev_penalty:
        notes.append("Có từ viết tắt chưa đọc tự nhiên (NHK).")

    return {
        "score": overall,
        "personas": {
            "busy_scroller": busy_scroller,
            "fact_checker": fact_checker,
            "niche_enthusiast": niche_score,
            "pacing_critic": pacing_score,
            "story_payoff": payoff_score,
        },
        "notes": notes,
    }


def select_best_candidate(candidates: List[Tuple[Dict[str, Any], Dict[str, Any]]]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Select the highest-scoring ``(answer, qa_report)`` pair."""
    if not candidates:
        raise ValueError("Không có bản nháp kịch bản nào.")
    return max(candidates, key=lambda pair: (pair[1].get("score", 0), len(pair[0].get("rows", []))))


def export_script_markdown(
    path: Path,
    *,
    title: str,
    engine: str,
    perspective: str,
    segments: List[Any],
    qa_scores: Optional[List[Dict[str, Any]]] = None,
) -> Path:
    """Write a clean human-readable ``script.md`` (movie-narrator style)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    eng_info = SCRIPT_ENGINES.get(normalize_engine(engine), SCRIPT_ENGINES["auto"])
    lines = [
        f"# {title or 'Kịch bản Review Phim'}",
        "",
        f"- **Engine:** {eng_info['label']}",
        f"- **Góc nhìn người kể:** {PERSPECTIVES.get(normalize_perspective(perspective), perspective)}",
        f"- **Tổng số đoạn:** {len(segments)}",
    ]
    if qa_scores:
        avg_qa = round(sum(q.get("score", 0) for q in qa_scores) / max(1, len(qa_scores)), 1)
        lines.append(f"- **Điểm QA trung bình:** {avg_qa}/100")
    lines.extend(["", "## Nội dung lời kể", ""])
    for idx, seg in enumerate(segments, 1):
        txt = getattr(seg, "narration_text", None)
        if txt is None and isinstance(seg, dict):
            txt = seg.get("narration_text") or seg.get("text") or ""
        clip_ids = getattr(seg, "clip_indices", None)
        if clip_ids is None and isinstance(seg, dict):
            clip_ids = seg.get("clip_indices") or []
        lines.append(f"### Đoạn {idx} {f'(Cảnh {clip_ids})' if clip_ids else ''}".strip())
        lines.append("")
        lines.append(str(txt or "").strip())
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
