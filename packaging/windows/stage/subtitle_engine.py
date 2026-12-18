from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from config import LLMConfig, SubtitleConfig
from script_generator import ReviewScript, ScriptSegment, _call_llm_json


ISO_639_2 = {
    "vi": "vie",
    "en": "eng",
    "zh": "zho",
    "ja": "jpn",
    "ko": "kor",
    "es": "spa",
    "fr": "fra",
    "de": "deu",
    "th": "tha",
    "id": "ind",
}

MIN_CUE_DURATION_SEC = 0.5
MAX_CUE_DURATION_SEC = 5.0


@dataclass
class SubtitleCue:
    index: int
    start: float
    end: float
    text: str


def _normalize_ass_color(color: str, default_alpha: str = "00") -> str:
    """Ensure ASS color is always 8-char &HAABBGGRR (OpenMontage subtitle-sync rule)."""
    c = (color or "").strip().upper()
    if c.startswith("&H"):
        hex_part = c[2:].rstrip("&")
        if len(hex_part) == 6:
            return f"&H{default_alpha}{hex_part}"
        if len(hex_part) == 8:
            return f"&H{hex_part}"
    return "&H00FFFFFF"


def get_aspect_subtitle_profile(width: int, height: int, cfg: Optional[SubtitleConfig] = None) -> dict:
    """
    OpenMontage subtitle-sync aspect-aware profile:
    - Vertical 9:16 (height > width): 3-4 words/cue, <=20 chars/line, font 18, outline 3, shadow 2, margin_v 50
    - Horizontal 16:9 (width >= height): 6-8 words/cue, <=42 chars/line, font 22, outline 2, shadow 1, margin_v 40
    """
    is_vertical = height > width
    if is_vertical:
        base_font = cfg.font_size if (cfg and cfg.font_size and cfg.font_size != 22) else 18
        max_chars = min(cfg.max_chars_per_line, 20) if (cfg and cfg.max_chars_per_line) else 20
        return {
            "is_vertical": True,
            "max_words_per_cue": 4,
            "max_chars_per_line": max_chars,
            "max_lines": 1,
            "font_size": base_font,
            "outline_width": 3,
            "shadow": 2,
            "margin_v": 50,
            "alignment": 2,
        }
    base_font = cfg.font_size if (cfg and cfg.font_size) else 22
    max_chars = cfg.max_chars_per_line if (cfg and cfg.max_chars_per_line) else 42
    return {
        "is_vertical": False,
        "max_words_per_cue": 8,
        "max_chars_per_line": max_chars,
        "max_lines": 2,
        "font_size": base_font,
        "outline_width": 2,
        "shadow": 1,
        "margin_v": 40,
        "alignment": 2,
    }


def _format_srt_time(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _format_ass_time(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    h = cs_total // 360_000
    m = (cs_total % 360_000) // 6000
    s = (cs_total % 6000) // 100
    cs = cs_total % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _clean_sub_text(text: str) -> str:
    clean = re.sub(
        r"\[(?:laughter|sigh|confirmation-[a-z]+|question-[a-z]+|surprise-[a-z]+|dissatisfaction-[a-z]+)\]",
        "",
        text,
    )
    return re.sub(r"\s+", " ", clean).strip()


def _split_text_to_chunks(
    text: str,
    max_chars: int = 42,
    max_words: int = 8,
    max_lines: int = 2,
) -> List[str]:
    clean = _clean_sub_text(text)
    if not clean:
        return []
    clean = re.sub(r"\b(Dr|Mr|Mrs|Ms|Prof|TP|St)\.\s+", r"\1. ", clean, flags=re.IGNORECASE)
    words = clean.split()
    char_limit = max_chars * max(1, max_lines)
    chunks: List[str] = []
    buf: List[str] = []
    for w in words:
        candidate = " ".join(buf + [w])
        if len(candidate) <= char_limit and (len(buf) + 1) <= max_words:
            buf.append(w)
        else:
            if buf:
                chunks.append(" ".join(buf))
            buf = [w]
    if buf:
        chunks.append(" ".join(buf))
    return chunks


def _wrap_two_lines(text: str, max_chars: int = 42) -> str:
    if len(text) <= max_chars:
        return text
    mid = len(text) // 2
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", text) and " " not in text:
        split = min(
            range(max(1, mid - 5), min(len(text), mid + 6)),
            key=lambda k: (text[k] in "、。！？，」』", text[k - 1] not in "、。！？，", abs(k - mid)),
        )
        return text[:split] + "\n" + text[split:]
    best_split = text.rfind(" ", 0, mid + 8)
    if best_split <= 0:
        best_split = text.find(" ", mid)
    if best_split > 0:
        return text[:best_split].strip() + "\n" + text[best_split + 1 :].strip()
    return text


def _clamp_cue_end(start: float, proposed_end: float, window_end: float) -> float:
    """Enforce OpenMontage 0.5s min / 5.0s max cue duration within the available window."""
    dur = proposed_end - start
    clamped_dur = max(MIN_CUE_DURATION_SEC, min(MAX_CUE_DURATION_SEC, dur))
    return min(
        window_end, max(start + min(MIN_CUE_DURATION_SEC, max(0.25, window_end - start)), start + clamped_dur)
    )


def build_cues_for_segments(
    segments: List[ScriptSegment],
    override_texts: Optional[List[str]] = None,
    max_chars_per_line: int = 42,
    time_offset_sec: float = 0.0,
    max_words_per_cue: int = 8,
    max_lines: int = 2,
) -> List[SubtitleCue]:
    """Use measured sentence boundaries. Line wrapping must preserve every word."""
    cues = []
    cursor = float(time_offset_sec)
    for i, seg in enumerate(segments):
        duration = float(seg.actual_audio_sec or seg.estimated_duration_sec)
        text = _clean_sub_text(override_texts[i] if override_texts is not None else seg.narration_text)
        if duration <= 0 or not text:
            raise ValueError(f"Câu {i + 1} không có lời hoặc thời lượng hợp lệ.")
        timings = seg.sub_timings or []
        if override_texts is not None or " ".join(_clean_sub_text(t["text"]) for t in timings) != text:
            timings = [{"start_offset": 0, "end_offset": duration, "text": text}]
        for t in timings:
            start = max(round(cursor + float(t["start_offset"]), 3), cues[-1].end if cues else 0)
            end = round(cursor + min(duration, float(t["end_offset"])), 3)
            if end <= start:
                raise ValueError(f"Mốc SRT sai ở câu {i + 1}.")
            cues.append(
                SubtitleCue(
                    len(cues) + 1, start, end, _wrap_two_lines(_clean_sub_text(t["text"]), max_chars_per_line)
                )
            )
        cursor += duration
    return cues


def write_srt(cues: List[SubtitleCue], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for c in cues:
        lines.append(str(c.index))
        lines.append(f"{_format_srt_time(c.start)} --> {_format_srt_time(c.end)}")
        lines.append(c.text)
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def write_ass(
    primary_cues: List[SubtitleCue],
    out_path: Path,
    cfg: SubtitleConfig,
    secondary_cues: List[SubtitleCue] | None = None,
    width: int = 1920,
    height: int = 1080,
    title_badge: Optional[str] = None,
    badge_start_sec: float = 0.0,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    profile = get_aspect_subtitle_profile(width, height, cfg)
    primary_color = _normalize_ass_color("&H00FFFFFF")
    secondary_color = _normalize_ass_color("&H0000E5FF")
    outline_color = _normalize_ass_color("&H00000000")
    back_color = _normalize_ass_color("&H99000000", default_alpha="99")
    font_px = int(profile["font_size"] * 2)
    sec_font_px = int(profile["font_size"] * 1.5)
    outline_w = profile["outline_width"]
    shadow_w = profile["shadow"]
    margin_v = profile["margin_v"]
    align = profile["alignment"]

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Primary,{cfg.font_name},{font_px},{primary_color},&H000000FF,{outline_color},{back_color},-1,0,0,0,100,100,0,0,3,{max(4, outline_w + 2)},0,{align},40,40,{margin_v},1
Style: Secondary,{cfg.font_name},{sec_font_px},{secondary_color},&H000000FF,{outline_color},{back_color},0,0,0,0,100,100,0,0,3,{max(3, outline_w + 1)},0,{align},40,40,{margin_v + 70},1
Style: TitleBadge,{cfg.font_name},{max(22, int(profile["font_size"] * 1.35))},&H00F8FAFC,&H000000FF,{outline_color},&H990F172A,-1,0,0,0,100,100,0,0,3,2,0,7,36,36,36,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c in primary_cues:
        txt = c.text.replace("\n", "\\N")
        events.append(f"Dialogue: 0,{_format_ass_time(c.start)},{_format_ass_time(c.end)},Primary,,0,0,0,,{txt}")
    if secondary_cues:
        for c in secondary_cues:
            txt = c.text.replace("\n", "\\N")
            events.append(
                f"Dialogue: 0,{_format_ass_time(c.start)},{_format_ass_time(c.end)},Secondary,,0,0,0,,{txt}"
            )
    if title_badge:
        badge_txt = title_badge.strip()[:48].replace("\n", " ")
        b_start = max(0.0, float(badge_start_sec))
        b_end = b_start + 4.0
        events.append(
            f"Dialogue: 1,{_format_ass_time(b_start)},{_format_ass_time(b_end)},TitleBadge,,0,0,0,,{{\\fad(250,400)}}{badge_txt}"
        )
    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def translate_segments(
    segments_text: List[str],
    source_lang: str,
    target_lang: str,
    llm_cfg: LLMConfig,
) -> List[str]:
    if target_lang == source_lang:
        return segments_text
    if llm_cfg.offline_pipeline:
        from offline736 import translate
        return translate(segments_text,source_lang,target_lang,llm_cfg)

    system_prompt = (
        f"You are a professional movie subtitle translator. "
        f"Translate each item from {source_lang} to {target_lang} naturally and concisely. "
        f"Remove any TTS tags like [laughter] or [sigh]. "
        f'Return strict JSON: {{"translations": ["..."]}} with the exact same array length.'
    )

    def batch_translate(batch, retry=True):
        data = _call_llm_json(
            llm_cfg, system_prompt, json.dumps({"segments": batch, "retry": not retry}, ensure_ascii=False)
        )
        phrases = data.get("translations") if isinstance(data, dict) else None

        def valid(text):
            return isinstance(text, str) and bool(text.strip()) and "-->" not in text and len(text) < 1600

        if not isinstance(phrases, list) or len(phrases) != len(batch):
            if retry:
                m = max(1, len(batch) // 2)
                return [line for i in range(0, len(batch), m) for line in batch_translate(batch[i : i + m], False)]
            raise ValueError(f"Bản dịch {target_lang} sai số câu.")
        bad = [i for i, t in enumerate(phrases) if not valid(t)]
        if bad:
            if not retry:
                raise ValueError(f"Bản dịch {target_lang} còn câu trống.")
            for i, text in zip(bad, batch_translate([batch[i] for i in bad], False)):
                phrases[i] = text
        return [" ".join(t.split()) for t in phrases]

    translated = []
    for start in range(0, len(segments_text), 32):
        translated.extend(batch_translate(segments_text[start : start + 32]))
    return translated


def generate_multilingual_subtitles(
    script: ReviewScript,
    sub_cfg: SubtitleConfig,
    llm_cfg: LLMConfig,
    sub_dir: Path,
    width: int = 1920,
    height: int = 1080,
    time_offset_sec: float = 0.0,
) -> Dict[str, Path]:
    """Generate aspect-aware, frame-synced .srt files and .ass burn-in file."""
    sub_dir.mkdir(parents=True, exist_ok=True)
    primary_texts = [s.narration_text for s in script.segments]
    profile = get_aspect_subtitle_profile(width, height, sub_cfg)

    srt_paths: Dict[str, Path] = {}
    all_cues: Dict[str, List[SubtitleCue]] = {}

    primary_cues = build_cues_for_segments(
        script.segments,
        override_texts=None,
        max_chars_per_line=profile["max_chars_per_line"],
        time_offset_sec=time_offset_sec,
        max_words_per_cue=profile["max_words_per_cue"],
        max_lines=profile["max_lines"],
    )
    all_cues[sub_cfg.primary_lang] = primary_cues
    srt_paths[sub_cfg.primary_lang] = write_srt(primary_cues, sub_dir / f"subtitles_{sub_cfg.primary_lang}.srt")

    warnings = []
    for lang in sub_cfg.extra_langs:
        if lang == sub_cfg.primary_lang:
            continue
        try:
            trans_texts = translate_segments(
                [c.text.replace("\n", "" if script.language in ("zh", "ja") else " ") for c in primary_cues],
                script.language,
                lang,
                llm_cfg,
            )
        except Exception as err:
            from config import RenderCancelledError

            if isinstance(err, RenderCancelledError):
                raise
            from studio_quota import QuotaStop, warn

            if isinstance(err, QuotaStop):
                warn(f"Chưa dịch SRT {lang}. " + str(err))
            warnings.append(f"Không tạo được phụ đề dịch [{lang}]. Đã giữ phụ đề lời dẫn gốc.")
            continue
        cues = [
            SubtitleCue(
                i + 1,
                c.start,
                c.end,
                _wrap_two_lines(
                    _clean_sub_text(text), 22 if lang in ("zh", "ja") else profile["max_chars_per_line"]
                ),
            )
            for i, (text, c) in enumerate(zip(trans_texts, primary_cues))
        ]
        all_cues[lang] = cues
        srt_paths[lang] = write_srt(cues, sub_dir / f"subtitles_{lang}.srt")

    warning_path = sub_dir / "subtitle_warnings.txt"
    if warnings:
        warning_path.write_text("\n".join(warnings) + "\n", encoding="utf-8")
        srt_paths["_warnings"] = warning_path
    else:
        warning_path.unlink(missing_ok=True)

    if not sub_cfg.burn_in:
        return srt_paths
    secondary_cues = None
    if sub_cfg.bilingual_burn_in and sub_cfg.extra_langs:
        first_extra = sub_cfg.extra_langs[0]
        secondary_cues = all_cues.get(first_extra)

    badge_title = script.movie_title if getattr(sub_cfg, "title_badge_overlay", False) else None
    ass_path = write_ass(
        primary_cues,
        sub_dir / "subtitles_burnin.ass",
        sub_cfg,
        secondary_cues=secondary_cues,
        width=width,
        height=height,
        title_badge=badge_title,
        badge_start_sec=time_offset_sec,
    )
    srt_paths["_ass_burnin"] = ass_path
    return srt_paths
