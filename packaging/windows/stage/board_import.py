"""Import editorial cues as data. Never resolve a path supplied by the board."""

import re
import unicodedata
from pathlib import Path
from script_generator import ReviewScript, ScriptSegment, _sanitize_for_tts_and_platform
from scene_extractor import HighlightClip


def _title(value):
    value = Path(str(value).replace("\\", "/")).stem
    value = re.sub(r'[\x00-\x1f\\/:*?"<>|#%]', "_", value).strip(". ")[:92]
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def read_board(data, cfg, seconds):
    rows = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 3000:
        raise ValueError("Bảng dựng phải có danh sách scenes từ 1 đến 3.000 dòng.")
    name = _title(cfg.input_video.name.removeprefix("Film_"))
    clips, segments, checks, evidence, seen, raw = [], [], [], {}, set(), []
    last = 0
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or _title(row.get("source_file", "")) != name:
            raise ValueError(f"Dòng {i} thuộc tệp khác. Hãy chọn đúng video ghi trong source_file của bảng dựng.")
        code = str(row.get("id") or i).strip()[:40]
        a, b = row.get("source_in_ms"), row.get("source_out_ms")
        if (
            code in seen
            or type(a) is not int
            or type(b) is not int
            or not last <= a < b <= round(seconds * 1000)
            or b - a < 200
        ):
            raise ValueError(
                f"Dòng {i} trùng mã, chồng thời gian hoặc nằm ngoài phim. Kiểm tra mốc nguồn theo mili giây."
            )
        seen.add(code)
        last = b
        line = row.get("narration")
        if not isinstance(line, str) or len(line) > 4000:
            raise ValueError(f"Kiểm tra lời kể dòng {i}.")
        raw.append(line)
        from script_quality import canonical
        text = _sanitize_for_tts_and_platform(canonical(line,cfg.character_roster), cfg.script_language)
        if not text:
            raise ValueError(f"Thiếu lời kể ở dòng {i}.")
        visual = str(row.get("visual") or "").strip()[:2000]
        mark = str(row.get("visual_check") or "Chưa đối chiếu")[:90]
        cut = str(row.get("cut") or "")[:400]
        if mark != "Theo cảnh":
            checks.append(f"{code} · {mark} · {cut}")
        clips.append(HighlightClip(i, a / 1000, b / 1000, 1, cut))
        evidence[str(i)] = dict(
            clip_index=i,
            source=cfg.input_video.name,
            source_in=a / 1000,
            source_out=b / 1000,
            visual_description=visual,
            dialogue_context="",
            board_check=mark,
            board_code=code,
            speech_meaning=str(row.get("speech_meaning") or "")[:600],
            cut=cut,
        )
        segments.append(
            ScriptSegment(
                i,
                [i],
                text,
                len(text.split()) / 3.8,
                pause_ms=cfg.omnivoice.sentence_pause_ms,
                editorial=dict(original=text, visible=visual, sound=cut),
            )
        )
    if data.get("voiceover") and str(data["voiceover"]).split() != " ".join(raw).split():
        raise ValueError("Lời voiceover khác phần narration từng cảnh. Hãy đồng bộ hai bản trước khi nhập.")
    for item in data.get("issues") or []:
        if isinstance(item, dict) and item.get("detail"):
            checks.append(f"{item.get('id', '')} · {str(item['detail'])[:400]}")
    genre = str(data.get("genre") or "")[:100]
    notes = dict(
        imported=True,
        source_kind="Bảng dựng nhập từ JSON",
        source=cfg.input_video.name,
        scene_count=len(rows),
        checks=[
            "Đã giữ mốc nguồn của bảng dựng. Kiểm tra hình trước khi duyệt.",
            str(data.get("timing_note") or "")[:450],
            *checks,
        ],
        genres=[genre] if genre else [],
        roster=cfg.character_roster,
    )
    script = ReviewScript(
        cfg.movie_title,
        cfg.script_language,
        cfg.target_duration_sec,
        "donghua_3d" if genre == "Hoạt hình 3D Trung Quốc" else cfg.content_type,
        segments,
        notes,
    )
    return script, clips, evidence
