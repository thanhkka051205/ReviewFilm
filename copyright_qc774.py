"""YouTube Copyright & Original Content QC for Auto Review Studio 7.74 FINAL R3.

Important policy grounding:
- Transformations such as cropping, horizontal flipping, color grading, or speed changes
  DO NOT guarantee avoiding YouTube Content ID claims.
- This module never claims a video is guaranteed claim-free.
- Separately reports story_coverage_ratio (plot completeness >= 60%) and
  original_footage_ratio (raw source video usage for copyright review).
"""
from __future__ import annotations

from typing import Any

POLICY_VERSION = "774.3-yt-qc"
POLICY_DISCLAIMER_VI = (
    "Lưu ý bản quyền YouTube: crop, lật hình, đổi màu hoặc thay đổi tốc độ KHÔNG bảo đảm tránh Content ID "
    "và không công cụ nào bảo đảm video chắc chắn không bị khiếu nại. "
    "Ưu tiên bình luận/phân tích nguyên bản, hình minh họa/sơ đồ được cấp phép và tắt hoặc hạ thấp âm thanh/nhạc gốc."
)


def _merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    cleaned = sorted((max(0.0, float(a)), max(0.0, float(b))) for a, b in intervals if float(b) > float(a))
    if not cleaned:
        return []
    merged: list[tuple[float, float]] = [cleaned[0]]
    for a, b in cleaned[1:]:
        pa, pb = merged[-1]
        if a <= pb:
            merged[-1] = (pa, max(pb, b))
        else:
            merged.append((a, b))
    return merged


def evaluate_copyright_qc(
    timeline_clips: list[dict[str, Any]],
    total_source_duration: float,
    *,
    story_coverage_ratio: float | None = None,
    source_audio_volume: float = 0.0,
    has_original_music: bool = False,
    max_continuous_clip_s: float = 10.0,
    aspect_ratio: str = "16:9",
) -> dict[str, Any]:
    """Evaluate copyright risk indicators independently from the 60% story coverage metric."""
    src_dur = max(0.0, float(total_source_duration))
    raw_intervals: list[tuple[float, float]] = []
    long_clips: list[dict[str, Any]] = []
    total_clip_duration = 0.0

    for idx, clip in enumerate(timeline_clips or []):
        try:
            a = float(clip.get("source_in", clip.get("start", 0.0)) or 0.0)
            b = float(clip.get("source_out", clip.get("end", a)) or a)
        except (ValueError, TypeError):
            continue
        if b <= a:
            continue
        span = b - a
        total_clip_duration += span
        raw_intervals.append((a, b))
        if span > max_continuous_clip_s:
            long_clips.append({
                "index": idx,
                "source_in": round(a, 2),
                "source_out": round(b, 2),
                "duration_s": round(span, 2),
                "risk": "high" if span > 20.0 else "medium",
                "message": f"Đoạn hình gốc liên tục {span:.1f}s ({a:.1f}s–{b:.1f}s) vượt ngưỡng gợi ý {max_continuous_clip_s:.0f}s.",
            })

    merged = _merge_intervals(raw_intervals)
    unique_raw_sec = sum(b - a for a, b in merged)
    original_footage_ratio = (unique_raw_sec / src_dur) if src_dur > 0 else 0.0

    warnings: list[dict[str, Any]] = []
    if original_footage_ratio > 0.70:
        warnings.append({
            "code": "HIGH_ORIGINAL_FOOTAGE_RATIO",
            "original_footage_ratio": round(original_footage_ratio, 4),
            "message": (
                f"Tỷ lệ hình ảnh phim gốc sử dụng là {original_footage_ratio*100:.1f}%. "
                "Cân nhắc bổ sung bình luận phân tích sâu, sơ đồ hoặc hình minh họa có giấy phép."
            ),
        })
    if source_audio_volume > 0.05:
        warnings.append({
            "code": "SOURCE_AUDIO_EXPOSURE",
            "source_audio_volume": round(float(source_audio_volume), 3),
            "message": (
                f"Âm thanh gốc đang để mức {source_audio_volume*100:.0f}%, có nguy cơ kích hoạt Content ID âm thanh/nhạc phim."
            ),
        })
    if has_original_music:
        warnings.append({
            "code": "ORIGINAL_MUSIC_DETECTED",
            "message": "Phát hiện nhạc phim gốc trong đoạn sử dụng; khuyến nghị thay bằng nhạc nền không bản quyền hoặc tắt tiếng gốc.",
        })
    if long_clips:
        warnings.append({
            "code": "LONG_CONTINUOUS_SOURCE_CLIPS",
            "count": len(long_clips),
            "message": f"Có {len(long_clips)} đoạn phim gốc chạy liên tục trên {max_continuous_clip_s:.0f}s.",
        })

    if original_footage_ratio > 0.80 or source_audio_volume > 0.25 or has_original_music:
        risk_level = "high"
    elif long_clips or original_footage_ratio > 0.55 or source_audio_volume > 0.05:
        risk_level = "medium"
    else:
        risk_level = "low"

    recommendations = [
        "Giữ chất lượng xuất chuẩn 16:9, không cắt méo nhân vật.",
        "Tăng cường lời bình và phân tích nguyên bản thay vì mô tả thuần túy hoặc đọc lại phụ đề.",
        "Có thể xen kẽ đồ họa, sơ đồ nhân vật/sự kiện và hình minh họa có giấy phép hợp lệ.",
        "Không dùng crop/lật hình/đổi màu/đổi tốc độ với kỳ vọng chắc chắn tránh Content ID.",
    ]

    return {
        "policy_version": POLICY_VERSION,
        "risk_level": risk_level,
        "claim_free_guaranteed": False,
        "disclaimer": POLICY_DISCLAIMER_VI,
        "aspect_ratio": aspect_ratio,
        # Strictly separated metrics per R3 spec:
        "story_coverage_ratio": round(float(story_coverage_ratio), 4) if story_coverage_ratio is not None else None,
        "original_footage_ratio": round(original_footage_ratio, 4),
        "unique_source_seconds": round(unique_raw_sec, 3),
        "total_clip_seconds": round(total_clip_duration, 3),
        "long_continuous_clips": long_clips,
        "warnings": warnings,
        "recommendations": recommendations,
    }
