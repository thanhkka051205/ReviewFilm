"""v7.61 Reference profile `lucia_story_v1` ("Kể nối cảnh · mẫu 3:29").

Implements the exact specification from:
- Huong_dan_Review_Theo_Mau_TikTok_v1.pdf
- PROMPT_DUNG_CHUNG.txt
- PROMPT_TICH_HOP_TOOL_V16_V17.txt
- SETUP_REVIEW_THAM_CHIEU.json

Pure Python stdlib, zero external dependencies, zero credentials/secrets exported.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import math
import re
from typing import Any

PROFILE_ID = "lucia_story_v1"
PROFILE_VERSION = "1.0.0"
DISPLAY_NAME = "Kể nối cảnh · mẫu 3:29"

GENRE_PROFILES: dict[str, dict[str, Any]] = {
    "anime_recap": {"min": 0.7, "target": 2.2, "max": 5.0, "rule": "Hành động → người chịu tác động → phản ứng. Giữ cảnh thể hiện quy tắc sức mạnh, không bịa tên chiêu."},
    "donghua_3d": {"min": 0.8, "target": 2.4, "max": 5.5, "rule": "Người ra chiêu → biểu hiện → mục tiêu → kết quả. Giữ đủ hiệu ứng để thấy đòn có trúng hay không."},
    "action": {"min": 0.6, "target": 1.8, "max": 4.0, "rule": "Giữ vị trí, hướng di chuyển, nguyên nhân và kết quả của đòn đánh; không bỏ khung phản ứng quan trọng."},
    "wuxia": {"min": 1.0, "target": 2.6, "max": 6.0, "rule": "Giữ người chất vấn, bằng chứng, người đáp và quyết định. Tên phái/chiêu phải có căn cứ."},
    "romance": {"min": 1.4, "target": 3.4, "max": 7.0, "rule": "Ưu tiên ánh nhìn, cử chỉ, vật kỷ niệm và phản ứng có thật. Không suy diễn yêu/ghét chỉ từ một nét mặt."},
    "mystery": {"min": 1.0, "target": 3.0, "max": 6.0, "rule": "Cho thấy manh mối trước suy luận. Không gọi lời khai là sự thật; không tiết lộ thủ phạm trước nguồn."},
    "horror": {"min": 1.0, "target": 3.2, "max": 7.0, "rule": "Giữ khoảng chờ có ý nghĩa và hướng nguy hiểm; không cắt mọi khoảng lặng hoặc dồn hiệu ứng giật mình."},
    "drama": {"min": 1.4, "target": 3.5, "max": 7.5, "rule": "Giữ quyết định và phản ứng; giảm đổi hình ở lời thú nhận, lựa chọn hoặc mất mát."},
    "comedy": {"min": 0.8, "target": 2.4, "max": 6.0, "rule": "Giữ phần chuẩn bị, điểm gây cười và phản ứng. Không kể trước câu chốt hoặc chèn đùa ngoài nguồn."},
    "fantasy": {"min": 1.0, "target": 2.8, "max": 6.0, "rule": "Giải thích quy tắc đúng lúc nó chi phối hành động, không bổ sung lore chưa được nguồn xác nhận."},
    "short_drama": {"min": 0.7, "target": 2.1, "max": 5.0, "rule": "Mở ở mâu thuẫn hiện tại, nối những lần đổi thế; bỏ nhắc lại nhưng giữ căn cứ của mỗi lần lật tình huống."},
    "documentary": {"min": 1.5, "target": 3.8, "max": 8.0, "rule": "Giữ người phát biểu, mốc thời gian và nguồn; không biến cảnh minh họa thành bằng chứng sự kiện."},
    "gaming_story": {"min": 0.8, "target": 2.3, "max": 5.5, "rule": "Giữ mục tiêu, lựa chọn và kết quả nhiệm vụ; tách giao diện khỏi sự kiện trong câu chuyện."},
    "movie_review": {"min": 0.8, "target": 2.5, "max": 6.0, "rule": "Nhận diện thể loại theo từng đoạn và ưu tiên tính dễ hiểu, không ép mọi phim chạy cùng một nhịp."},
}

_PUBLIC_ALLOWLIST = (
    "reference_style",
    "profile_version",
    "genre",
    "aspect_ratio",
    "fps",
    "transition",
    "intro_card",
    "outro_card",
    "decorative_zoom_pan",
    "mirror",
    "automatic_color_change",
    "automatic_crop_or_face_reframe",
    "minimum_gap_sec",
    "pause",
    "advisory_min_video_speed",
    "advisory_max_video_speed",
    "burn_subtitles758",
    "grounded",
    "duration_mode",
    "mode",
)


def apply_profile(opts: dict[str, Any], style: str | None = None) -> dict[str, Any]:
    """Return a NEW effective opts dict with `lucia_story_v1` applied idempotently.

    When style == "off", returns a plain copy leaving original behavior untouched.
    Never overwrites user voice, speed, genre, duration, or secret keys.
    """
    eff = copy.deepcopy(opts or {})
    chosen = (style if style is not None else eff.get("reference_style", PROFILE_ID)) or "off"
    eff["reference_style"] = chosen
    if chosen != PROFILE_ID:
        return eff

    eff.update(
        profile_version=PROFILE_VERSION,
        aspect_ratio="16:9",
        fps=30,
        transition="hard_cut",
        intro_card=False,
        outro_card=False,
        decorative_zoom_pan=False,
        mirror=False,
        automatic_color_change=False,
        automatic_crop_or_face_reframe=False,
        minimum_gap_sec=0,
        advisory_min_video_speed=0.85,
        advisory_max_video_speed=1.2,
        burn_subtitles758=False,
    )
    # Respect explicit user pause override if set; otherwise start at designed 120ms
    if eff.get("pause") in (None, "", 160, 180, 200, 250, 500):
        eff["pause"] = 120
    if eff.get("genre") not in GENRE_PROFILES:
        eff["genre"] = "movie_review"
    return eff


def genre_profile(genre: str | None) -> dict[str, Any]:
    key = str(genre or "movie_review").strip().lower()
    return GENRE_PROFILES.get(key, GENRE_PROFILES["movie_review"])



# v7.62: Hard Python guardrail against raw 1st-person dialogue & hardcoded subtitle watermarks
_WATERMARK_RE = re.compile(
    r"(?i)(?:vietsub|thuyết\s*minh\s*bởi|hoathinh3d|tán\s*tu\s*cô\s*độc|phim\s*mới\s*mỗi\s*ngày|"
    r"xem\s*phim\s*tại|sub\s*bởi|đăng\s*ký\s*kênh|\.com\b|\.vn\b|\.net\b|"
    r"\btập\s*\d+\s*vietsub\b|nhk\b|\btv\b|\byên\s*$)",
)

_FIRST_PERSON_PHRASES_RE = re.compile(
    r"(?i)(?:\bchư\s+vị\b|\bcủa\s+ta\b|\bhãy\s+cùng\s+ta\b|\bta\s+chính\s+là\b|"
    r"\bta\s+đã\s+thành\b|\bta\s+vào\s+sinh\s+ra\s+tử\b|\blàm\s+gì\s+được\s+ta\b|"
    r"\bnếu\s+ngươi\b|\bsao\s+ngươi\b|\bmặc\s+cho\s+ngươi\b|\btrong\s+tay\s+ngươi\b|"
    r"\bbá\s+nghiệp\s+của\s+ta\b|\btên\s+tiểu\s+tử\s+chớ\b|\bhà\s+tất\s+phải\b)"
)

_TA_RE = re.compile(r"(?i)\bta\b")
_NGUOI_RE = re.compile(r"(?i)\bngươi\b")


_THIRD_PERSON_TA_RE = re.compile(
    r"(?i)(?:\b(?:anh|cô|hắn|ông|bà|chúng|người|gã|y|cậu|em|lão|mụ|ả|nàng|chàng)\s+ta\b)"
)



_ROBOTIC_FILLER_RE = re.compile(
    r"(?i)(?:hứa\s+hẹn\s+một\s+kết\s+cục\s+bi\s+tráng|"
    r"mở\s+ra\s+(?:một\s+)?cái\s+kết\s+(?:đầy\s+)?(?:kịch\s+tính|bất\s+ngờ)|"
    r"kết\s+cục\s+bi\s+tráng\s+và\s+đầy\s+bất\s+ngờ|"
    r"\bđại\s+diện\s+môn\s+phái\b|\bkẻ\s+đứng\s+đầu\b|\bphe\s+chính\s+nghĩa\b|"
    r"\bnhân\s+vật\s+chính\b)"
)

def is_raw_dialogue_or_watermark(text: str) -> str | None:
    """Return a short reason tag if text is a watermark or raw 1st-person dialogue line."""
    t = " ".join(str(text or "").split())
    if not t:
        return "empty"
    if _WATERMARK_RE.search(t):
        return "watermark"
    if _ROBOTIC_FILLER_RE.search(t):
        return "robotic_filler"
    if _FIRST_PERSON_PHRASES_RE.search(t):
        return "first_person_dialogue"
    if _NGUOI_RE.search(t):
        return "direct_speech_nguoi"
    cleaned_ta = _THIRD_PERSON_TA_RE.sub("", t)
    if _TA_RE.search(cleaned_ta):
        return "direct_speech_ta"
    return None


def build_episode_digest(scenes: list[dict[str, Any]], max_chars: int = 1600) -> str:
    """Build a condensed whole-episode timeline summary so every batch knows beginning-middle-end."""
    if not scenes:
        return ""
    step = max(1, len(scenes) // 16)
    picked = [scenes[i] for i in range(0, len(scenes), step)]
    if scenes[-1] not in picked:
        picked.append(scenes[-1])
    parts = []
    for s in picked:
        ev = s.get("evidence") or {}
        if isinstance(ev, dict):
            raw = " ".join(str(v) for v in ev.values() if v)
        else:
            raw = str(ev)
        raw = " ".join(raw.split())[:100]
        if raw and not _WATERMARK_RE.search(raw):
            parts.append(f"[{s.get('clip_index')}] {raw}")
    return " -> ".join(parts)[:max_chars]


def build_lucia_prompt(
    genre: str,
    common: dict[str, Any],
    compact_scenes: list[dict[str, Any]],
    duration_mode: str = "balanced",
) -> str:
    """Build the grounded `lucia_story_v1` Vietnamese narration prompt for Step 4."""
    gp = genre_profile(genre)
    first_flag = bool(common.get("first"))
    last_flag = bool(common.get("last"))
    prev_tail = str(common.get("previous") or "").strip()[-600:]
    arc_text = str(common.get("arc") or "").strip()[:700]
    cast_text = str(common.get("cast") or "").strip()[:350]

    lines = [
        "NHIỆM VỤ: Viết lời review phim tiếng Việt, ngôi thứ ba, tự nhiên, nối diễn biến liên tục (bộ quy tắc Kể nối cảnh lucia_story_v1).",
        f"Thể loại: {genre} (nhịp gợi ý {gp['min']}–{gp['max']}s/shot, mục tiêu {gp['target']}s). Điểm cần giữ: {gp['rule']}",
        f"Phim: {common.get('title','')} | Tập: {common.get('episode','')}",
    ]
    if arc_text:
        lines.append(f"Mạch chuyện đã xác nhận: {arc_text}")
    if cast_text:
        lines.append(f"Tên nhân vật/vai vế đã xác minh: {cast_text}")
    if prev_tail and not first_flag:
        lines.append(f"Đoạn kể ngay trước (chỉ để nối mạch, KHÔNG lặp lại câu): {prev_tail}")

    digest_text = str(common.get("episode_digest") or "").strip()[:1600]
    if digest_text:
        lines.append(f"TOÀN CẢNH ĐẦU-ĐUÔI TẬP PHIM (chỉ dùng để hiểu ai là ai và mạch truyện, KHÔNG chép thoại): {digest_text}")

    lines.extend([
        "QUY TẮC BẮT BUỘC (VI PHẠM SẼ BỊ HỆ THỐNG LOẠI BỎ TỰ ĐỘNG):",
        "1. TUYỆT ĐỐI NGÔI THỨ 3 GIÁN TIẾP — CẤM MỌI ĐẠI TỪ THOẠI ('ta', 'ngươi', 'chư vị', 'của ta', 'hãy cùng ta', 'nếu ngươi'). Chuyển hết lời thoại thành câu TƯỜNG THUẬT kể lại ai nói/làm gì!",
        "   - ❌ SAI (chép thoại): Minh Vương Thánh Thể của ta đã thành, ngươi làm gì được ta!",
        "   - ✅ ĐÚNG (review ngôi 3): Hắn ngạo mạn khoe đã luyện thành Minh Vương Thánh Thể, khinh thường thanh tàn kiếm trên tay đối thủ.",
        "   - ❌ SAI (watermark): Tru Tiên tập 102 Vietsub, HoatHinh3D.",
        "   - ✅ ĐÚNG: Bỏ qua mọi chữ quảng cáo/tên tập/vietsub/logo, chỉ kể diễn biến câu chuyện.",
        "2. " + ("Mở thẳng bằng NHÂN VẬT CHÍNH + BỐI CẢNH XUNG ĐỘT (ai đang đối đầu ai, ở đâu, vì sao) — KHÔNG chào, KHÔNG đọc tên phim." if first_flag else "Tiếp nối ngay mạch đang kể (KHÔNG mở lại hook, KHÔNG lặp câu trước)."),
        "3. CẤM DÙNG TỪ MƠ HỒ như 'nhân vật chính', 'kẻ địch', 'đối thủ', 'phe chính nghĩa', 'đối phương', 'mở ra cái kết đầy kịch tính'! Hãy lấy ĐÚNG TÊN RIÊNG / MÔN PHÁI / DANH XƯNG xuất hiện trong tên phim, cốt truyện và phụ đề (ví dụ: Trương Tiểu Phàm, Quỷ Vương, Đạo Huyền, Thanh Vân Môn, Lục Tuyết Kỳ...). Nếu cảnh thực sự chưa có tên, mới dùng miêu tả cụ thể ngoại hình/hành động.",
        "4. Kể chuyện TỰ NHIÊN, CÓ CẢM XÚC, GIÀU HÌNH ẢNH như reviewer phim hàng đầu Việt Nam — thay đổi nhịp câu dài ngắn, nối mượt nguyên nhân → diễn biến → cảm xúc → hệ quả, không viết câu máy móc kiểu báo cáo.",
        "5. KHÔNG ghi dạng 'Tên: lời thoại', KHÔNG chèn số cảnh/mốc giờ/viết tắt (NHK, TV, Vietsub).",
        "6. " + (
            "Mỗi cảnh viết 2–3 câu tiếng Việt chi tiết, kể kỹ diễn biến và cao trào (30–55 tiếng, KHÔNG vượt w)."
            if duration_mode == "detailed"
            else "Mỗi cảnh viết 1–2 câu tiếng Việt giàu chi tiết, không cắt cụt ý (22–40 tiếng, KHÔNG vượt w)."
            if duration_mode == "balanced"
            else "Mỗi cảnh đúng 1 câu tiếng Việt gọn gàng (12–24 tiếng, KHÔNG vượt w)."
        ) + " Gắn đúng clip_index và evidence_id.",
        "7. " + ("Kết trọn vẹn ở kết cục hoặc nút thắt mở của tập phim (KHÔNG bịa plot twist, KHÔNG kêu gọi like/sub)." if last_flag else "Dừng tự nhiên ở diễn biến cuối đoạn để nối sang phần tiếp theo."),
        'CHỈ TRẢ JSON HỢP LỆ (không markdown): {"segments":[{"clip_index":1,"text":"...","evidence_id":"D1"}]}',
        f"DANH SÁCH CẢNH ({len(compact_scenes)} cảnh): " + json.dumps(compact_scenes, ensure_ascii=False),
    ])
    return "\n".join(lines)


def export_effective_setup(opts: dict[str, Any]) -> dict[str, Any]:
    """Export public-only allowlisted configuration (strictly zero API keys/tokens/secrets)."""
    eff = apply_profile(opts)
    out = {k: eff.get(k) for k in _PUBLIC_ALLOWLIST if k in eff}
    out["profile_id"] = eff.get("reference_style", PROFILE_ID)
    out["display_name"] = DISPLAY_NAME if out["profile_id"] == PROFILE_ID else "Mặc định Studio"
    out["genre_profile"] = genre_profile(eff.get("genre"))
    out["credentials"] = "excluded"
    return out


def _safe_csv_cell(val: Any) -> Any:
    """Prevent spreadsheet formula injection (=, +, -, @) when opened in Excel/Sheets."""
    if isinstance(val, (int, float)):
        return val if math.isfinite(val) else ""
    s = str(val if val is not None else "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def build_cut_table(rows: list[dict[str, Any]], fps: int = 30) -> list[dict[str, Any]]:
    """Build frame-accurate [in_frame, out_frame) cut table from measured final audio durations."""
    fps = max(1, int(fps or 30))
    cum_sec = 0.0
    table: list[dict[str, Any]] = []
    for idx, r in enumerate(rows, 1):
        out_dur = max(0.0, float(r.get("output_duration_sec") or 0.0))
        if not math.isfinite(out_dur) or out_dur <= 0:
            continue
        in_sec = cum_sec
        out_sec = cum_sec + out_dur
        in_frame = round(in_sec * fps)
        out_frame = max(in_frame + 1, round(out_sec * fps))
        src_in = r.get("source_in_sec")
        src_out = r.get("source_out_sec")
        speed = None
        if isinstance(src_in, (int, float)) and isinstance(src_out, (int, float)) and src_out > src_in:
            speed = round((src_out - src_in) / out_dur, 4)
        table.append({
            "shot_id": idx,
            "sentence_id": r.get("sentence_id", idx),
            "source_file": str(r.get("source_file") or ""),
            "source_in_sec": round(src_in, 4) if isinstance(src_in, (int, float)) else None,
            "source_out_sec": round(src_out, 4) if isinstance(src_out, (int, float)) else None,
            "output_in_sec": round(in_sec, 4),
            "output_out_sec": round(out_sec, 4),
            "output_in_frame": in_frame,
            "output_out_frame": out_frame,
            "output_fps": fps,
            "speed_factor": speed,
            "narration_text": str(r.get("narration_text") or ""),
            "evidence_ref": str(r.get("evidence_ref") or ""),
            "transition": "hard_cut",
            "status": str(r.get("status") or "rendered_by_time"),
        })
        cum_sec = out_sec
    return table


def export_cut_table_csv(table: list[dict[str, Any]]) -> str:
    cols = [
        "shot_id", "sentence_id", "source_file", "source_in_sec", "source_out_sec",
        "output_in_sec", "output_out_sec", "output_in_frame", "output_out_frame",
        "output_fps", "speed_factor", "narration_text", "evidence_ref", "transition", "status",
    ]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for row in table:
        w.writerow({c: _safe_csv_cell(row.get(c)) for c in cols})
    return buf.getvalue()
