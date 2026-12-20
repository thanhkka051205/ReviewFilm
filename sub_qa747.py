"""v7.47 Full-Auto Subtitle QA & Repair (OP/ED strip + OCR clean + Gemini auto-review).

No manual approval needed: automatically removes OP/ED/trailer/logo cues, fixes
OCR typos/reversed text/flicker duplicates, and optionally runs a single-call
Gemini QA pass to repair broken Vietnamese wording and character names.
"""

from __future__ import annotations

import json
from typing import Any

import providers742 as provider
import srt_clean746 as cleaner

QA_SCHEMA = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "text", "delete"],
                "properties": {
                    "id": {"type": "integer"},
                    "text": {"type": "string"},
                    "delete": {"type": "boolean"},
                },
            },
        }
    },
}


def gemini_qa_cues(
    cues: list[cleaner.Cue],
    title: str = "",
    glossary: str = "",
    characters: str = "",
    stop=None,
) -> tuple[list[cleaner.Cue], dict[str, Any]]:
    """Run Gemini QA over cleaned cues to delete remaining noise and fix Vietnamese typos."""
    info = {"used_gemini": False, "fixed": 0, "deleted": 0, "note": ""}
    if not cues:
        return cues, info
    if not provider.configured():
        info["note"] = "Chưa có GEMINI_API_KEY nên chỉ dùng lọc tự động OCR + OP/ED cục bộ."
        return cues, info

    chunk_size = 200
    result_cues: list[cleaner.Cue] = []
    for start_idx in range(0, len(cues), chunk_size):
        chunk = cues[start_idx : start_idx + chunk_size]
        payload_items = [{"id": i, "text": c.text} for i, c in enumerate(chunk, 1)]
        prompt = (
            f"Bạn là biên tập viên phụ đề anime/phim chuyên nghiệp cho bộ '{title}'. "
            "Nhiệm vụ: KIỂM DUYỆT TỰ ĐỘNG danh sách phụ đề tiếng Việt trích bằng OCR dưới đây.\n"
            "Quy tắc bắt buộc:\n"
            "1. Nếu câu là rác OCR không thể cứu, ký tự lạ, logo đài/NHK, chữ ngược, hoặc lời bài hát OP/ED/trailer không phải thoại phim: đặt delete=true.\n"
            "2. Sửa sạch lỗi chính tả tiếng Việt, dấu câu, lỗi OCR (ví dụ 'thông mỉnh' -> 'thông minh', 'phán chiếu' -> 'phản chiếu', 'bắt thường' -> 'bất thường', 'mấy tắm' -> 'mấy tấm').\n"
            "3. Chuẩn hóa đúng tên nhân vật theo bảng tên và danh sách nhân vật. KHÔNG bịa thêm tình tiết.\n"
            "4. Giữ nguyên ý nghĩa thoại và id của từng câu.\n"
            f"Bảng tên (glossary): {glossary[:800]}\n"
            f"Nhân vật: {characters[:800]}\n"
            'Trả JSON đúng mẫu {"items":[{"id":1,"text":"...","delete":false}]}.\n'
            "Dữ liệu phụ đề:\n"
            + json.dumps(payload_items, ensure_ascii=False)
        )
        try:
            ans, _ = provider.gemini(
                prompt,
                stop=stop,
                schema=QA_SCHEMA,
                max_output_tokens=16384,
            )
            items = ans.get("items") if isinstance(ans, dict) else None
            if not isinstance(items, list):
                result_cues.extend(chunk)
                continue
            info["used_gemini"] = True
            by_id = {int(it["id"]): it for it in items if isinstance(it, dict) and str(it.get("id", "")).isdigit()}
            for i, c in enumerate(chunk, 1):
                it = by_id.get(i)
                if not it:
                    result_cues.append(c)
                    continue
                if it.get("delete") is True:
                    info["deleted"] += 1
                    continue
                fixed_text = cleaner.sanitize_for_tts(str(it.get("text") or "").strip())
                if not fixed_text:
                    info["deleted"] += 1
                    continue
                if fixed_text != c.text:
                    info["fixed"] += 1
                result_cues.append(cleaner.Cue(start=c.start, end=c.end, text=fixed_text))
        except Exception as exc:
            info["note"] = f"Gemini kiểm duyệt tạm gián đoạn ({exc}); đã giữ bản lọc sạch OCR + OP/ED."
            result_cues.extend(chunk)

    return result_cues, info


def auto_clean_and_qa_srt(
    srt_text: str,
    total_duration: float | None = None,
    title: str = "",
    glossary: str = "",
    characters: str = "",
    use_gemini: bool = True,
    stop=None,
) -> tuple[str, dict[str, Any]]:
    """Full-auto pipeline: OP/ED strip -> OCR clean/dedupe -> Gemini QA & repair."""
    raw_cues = cleaner.parse_srt(srt_text)
    cleaned_cues, stats = cleaner.clean_cues(raw_cues, total_duration=total_duration, strip_op_ed=True)
    qa_info = {"used_gemini": False, "fixed": 0, "deleted": 0, "note": ""}
    if use_gemini and cleaned_cues:
        cleaned_cues, qa_info = gemini_qa_cues(
            cleaned_cues,
            title=title,
            glossary=glossary,
            characters=characters,
            stop=stop,
        )
    final_srt = cleaner.format_srt(cleaned_cues)
    stats["gemini_qa"] = qa_info
    stats["final_cues"] = len(cleaned_cues)
    return final_srt, stats
