"""Hierarchical 3-level recap context builder (v7.47).

Inspired by:
- VideoRecap (Islam et al., CVPR 2024): clip -> segment/act -> global episode/season summary.
- zenstory-ai/video-recap-skills: multi-episode season continuity and recap pacing.
- zcbacxc/movie-narrator: configurable perspective and narrative arc framing.

Builds rich local structural context with zero extra LLM calls and zero hallucination:
every fact is strictly grounded in the episode's verified subtitles/evidence.
"""

from __future__ import annotations
import re
from typing import List, Dict, Any
from source_context import references


_STOP_WORDS = frozenset(
    "là của và có trong này đó được với cho không một những các để đã sẽ đang nhưng vì nên "
    "rồi khi lúc nếu thì cũng còn lại mà hay hoặc như thế đây ấy kia họ chúng tôi bạn anh "
    "chị em ông bà cô chú cậu mình người rất quá lắm luôn ngay".split()
)


def _segment_label(idx: int, total: int) -> str:
    if total <= 1:
        return "Toàn tập"
    ratio = idx / max(1, total - 1)
    if idx == 0:
        return "Hồi mở đầu · Thiết lập bối cảnh & xung đột"
    if idx == total - 1:
        return "Hồi kết · Giải quyết / Cao trào & nối tập sau"
    if ratio < 0.45:
        return "Hồi phát triển · Leo thang tình huống"
    if ratio < 0.78:
        return "Hồi bước ngoặt · Bí mật & quyết định"
    return "Hồi cao trào · Đối đầu trực diện"


def _top_terms(texts: List[str], limit: int = 8) -> List[str]:
    counts: Dict[str, int] = {}
    for raw in texts:
        for tok in re.findall(r"[A-Za-zÀ-ỹ][A-Za-zÀ-ỹ0-9]{1,}", raw):
            low = tok.casefold()
            if low in _STOP_WORDS or len(low) < 2:
                continue
            counts[tok] = counts.get(tok, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].casefold()))
    return [k for k, _ in ranked[:limit]]


def build_hierarchy(
    selected: List[Dict[str, Any]],
    episode_num: int = 1,
    segment_sec: float = 180.0,
    max_segments: int = 8,
) -> Dict[str, Any]:
    """Group ordered beats into acts/segments and build a global episode digest."""
    if not selected:
        return {"episode": episode_num, "segments": [], "global_arc": "", "by_clip": {}}

    total_span = max(
        1.0,
        float(selected[-1].get("source_out", 0)) - float(selected[0].get("source_in", 0)),
    )
    # Adaptive segment count: ~3-6 acts for 7-25m episodes, up to 8 for 1-3h movies
    n_seg = max(1, min(max_segments, round(total_span / max(60.0, segment_sec))))
    if len(selected) <= 4:
        n_seg = 1

    buckets: List[List[Dict[str, Any]]] = [[] for _ in range(n_seg)]
    for pos, beat in enumerate(selected):
        b_idx = min(n_seg - 1, int(pos * n_seg / len(selected)))
        buckets[b_idx].append(beat)

    segments: List[Dict[str, Any]] = []
    by_clip: Dict[int, Dict[str, Any]] = {}
    for i, items in enumerate(buckets):
        if not items:
            continue
        texts = [
            " ".join(str(v) for v in references(c).values())
            for c in items
        ]
        # Pick up to 2 short anchor lines grounded in evidence
        anchors = [t.strip()[:140] for t in texts if t.strip()][:2]
        label = _segment_label(i, len(buckets))
        t_in = round(float(items[0].get("source_in", 0)), 1)
        t_out = round(float(items[-1].get("source_out", 0)), 1)
        terms = _top_terms(texts, limit=6)
        seg_info = {
            "act": i + 1,
            "total_acts": len(buckets),
            "label": label,
            "start": t_in,
            "end": t_out,
            "beats": len(items),
            "keywords": terms,
            "anchors": anchors,
        }
        segments.append(seg_info)
        for c in items:
            by_clip[int(c["clip_index"])] = {
                "act": i + 1,
                "total_acts": len(buckets),
                "label": label,
                "keywords": terms[:4],
            }

    arc_lines = [
        f"Tập {episode_num} · {len(selected)} cảnh chính chia {len(segments)} hồi:"
    ]
    for s in segments:
        kw = ", ".join(s["keywords"][:4])
        arc_lines.append(
            f"- Hồi {s['act']}/{s['total_acts']} ({s['start']}–{s['end']}s · {s['label']})"
            + (f" | Từ khóa: {kw}" if kw else "")
        )
    return {
        "episode": episode_num,
        "segments": segments,
        "global_arc": "\n".join(arc_lines)[:1400],
        "by_clip": by_clip,
    }
