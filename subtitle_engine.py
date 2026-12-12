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


@dataclass
class SubtitleCue:
    index: int
    start: float
    end: float
    text: str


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


def _split_text_to_chunks(text: str, max_chars: int = 42) -> List[str]:
    clean = _clean_sub_text(text)
    if not clean:
        return []
    clean = re.sub(r"\b(Dr|Mr|Mrs|Ms|Prof|TP|St)\.\s+", r"\1. ", clean, flags=re.IGNORECASE)
    words = clean.split()
    chunks: List[str] = []
    buf: List[str] = []
    for w in words:
        candidate = " ".join(buf + [w])
        if len(candidate) <= max_chars * 2:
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
    best_split = text.rfind(" ", 0, mid + 8)
    if best_split <= 0:
        best_split = text.find(" ", mid)
    if best_split > 0:
        return text[:best_split].strip() + "\n" + text[best_split + 1 :].strip()
    return text


def build_cues_for_segments(
    segments: List[ScriptSegment],
    override_texts: Optional[List[str]] = None,
    max_chars_per_line: int = 42,
    time_offset_sec: float = 0.0,
) -> List[SubtitleCue]:
    """
    Build frame-accurate SubtitleCues using exact per-sentence `sub_timings`
    recorded by OmniVoice TTS (never drifting across 3-15 min videos).
    """
    cues: List[SubtitleCue] = []
    cursor = float(time_offset_sec)
    cue_idx = 1

    for seg_i, seg in enumerate(segments):
        seg_dur = float(seg.actual_audio_sec or seg.estimated_duration_sec)
        seg_text = override_texts[seg_i] if override_texts else seg.narration_text

        if seg.sub_timings and override_texts is None:
            # Exact millisecond-level alignment from TTS per sentence
            for st in seg.sub_timings:
                s_start = cursor + float(st["start_offset"])
                s_end = cursor + float(st["end_offset"])
                s_dur = max(0.25, s_end - s_start)
                chunks = _split_text_to_chunks(st["text"], max_chars=max_chars_per_line)
                if not chunks:
                    continue
                total_chars = sum(len(c) for c in chunks) or 1
                sub_cur = s_start
                for ch in chunks:
                    share = (len(ch) / total_chars) * s_dur
                    cues.append(
                        SubtitleCue(
                            index=cue_idx,
                            start=sub_cur,
                            end=min(s_end, max(sub_cur + 0.25, sub_cur + share)),
                            text=_wrap_two_lines(ch, max_chars=max_chars_per_line),
                        )
                    )
                    cue_idx += 1
                    sub_cur += share
        else:
            # Proportional fallback (e.g. translated extra languages mapped onto exact segment duration)
            chunks = _split_text_to_chunks(seg_text, max_chars=max_chars_per_line)
            if chunks:
                total_chars = sum(len(c) for c in chunks) or 1
                seg_cur = cursor
                for ch in chunks:
                    share = (len(ch) / total_chars) * seg_dur
                    cues.append(
                        SubtitleCue(
                            index=cue_idx,
                            start=seg_cur,
                            end=min(cursor + seg_dur, max(seg_cur + 0.25, seg_cur + share)),
                            text=_wrap_two_lines(ch, max_chars=max_chars_per_line),
                        )
                    )
                    cue_idx += 1
                    seg_cur += share

        cursor += seg_dur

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
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Primary,{cfg.font_name},{cfg.font_size * 2},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,55,1
Style: Secondary,{cfg.font_name},{int(cfg.font_size * 1.5)},&H0000E5FF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,40,40,125,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c in primary_cues:
        txt = c.text.replace("\n", "\\N")
        events.append(
            f"Dialogue: 0,{_format_ass_time(c.start)},{_format_ass_time(c.end)},Primary,,0,0,0,,{txt}"
        )
    if secondary_cues:
        for c in secondary_cues:
            txt = c.text.replace("\n", "\\N")
            events.append(
                f"Dialogue: 0,{_format_ass_time(c.start)},{_format_ass_time(c.end)},Secondary,,0,0,0,,{txt}"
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

    system_prompt = (
        f"You are a professional movie subtitle translator. "
        f"Translate each item from {source_lang} to {target_lang} naturally and concisely. "
        f"Remove any TTS tags like [laughter] or [sigh]. "
        f"Return strict JSON: {{\"translations\": [\"...\"]}} with the exact same array length."
    )
    user_prompt = json.dumps({"segments": segments_text}, ensure_ascii=False)
    data = _call_llm_json(llm_cfg, system_prompt, user_prompt)
    translated = [str(x).strip() for x in data.get("translations", [])]
    if len(translated) != len(segments_text):
        while len(translated) < len(segments_text):
            translated.append(segments_text[len(translated)])
        translated = translated[: len(segments_text)]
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
    """Generate frame-synced .srt files and .ass burn-in file."""
    sub_dir.mkdir(parents=True, exist_ok=True)
    primary_texts = [s.narration_text for s in script.segments]

    srt_paths: Dict[str, Path] = {}
    all_cues: Dict[str, List[SubtitleCue]] = {}

    primary_cues = build_cues_for_segments(
        script.segments,
        override_texts=None,
        max_chars_per_line=sub_cfg.max_chars_per_line,
        time_offset_sec=time_offset_sec,
    )
    all_cues[sub_cfg.primary_lang] = primary_cues
    srt_paths[sub_cfg.primary_lang] = write_srt(
        primary_cues, sub_dir / f"subtitles_{sub_cfg.primary_lang}.srt"
    )

    for lang in sub_cfg.extra_langs:
        if lang == sub_cfg.primary_lang:
            continue
        trans_texts = translate_segments(
            primary_texts, script.language, lang, llm_cfg
        )
        cues = build_cues_for_segments(
            script.segments,
            override_texts=trans_texts,
            max_chars_per_line=sub_cfg.max_chars_per_line,
            time_offset_sec=time_offset_sec,
        )
        all_cues[lang] = cues
        srt_paths[lang] = write_srt(cues, sub_dir / f"subtitles_{lang}.srt")

    secondary_cues = None
    if sub_cfg.bilingual_burn_in and sub_cfg.extra_langs:
        first_extra = sub_cfg.extra_langs[0]
        secondary_cues = all_cues.get(first_extra)

    ass_path = write_ass(
        primary_cues,
        sub_dir / "subtitles_burnin.ass",
        sub_cfg,
        secondary_cues=secondary_cues,
        width=width,
        height=height,
    )
    srt_paths["_ass_burnin"] = ass_path
    return srt_paths
