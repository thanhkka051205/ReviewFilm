from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from config import ContentType, LLMConfig, ReviewConfig
from scene_extractor import HighlightClip


CONTENT_PERSONAS: Dict[ContentType, str] = {
    "movie_review": (
        "Bạn là Reviewer Phim triệu view kiểu hiện đại trên YouTube/TikTok (nhịp nhanh, gãy gọn, đời thường, sắc sảo). "
        "Mở đầu bằng 1 câu hook đánh thẳng vào tò mò trong 3 giây đầu. Tả đúng hành động đang diễn ra trên khung hình, "
        "pha chút nhận xét thẳng thắn/hài hước tự nhiên như đang kể chuyện cho bạn bè nghe."
    ),
    "product_review": (
        "Bạn là Reviewer Sản phẩm / Công nghệ / Thời trang thực chiến (nói thẳng vào trải nghiệm thật, đáng tiền hay không, điểm ăn tiền nhất là gì). "
        "Bám sát chi tiết nhìn thấy trên khung hình, không quảng cáo sáo rỗng."
    ),
    "sports_highlight": (
        "Bạn là Bình luận viên thể thao hiện đại, bắt nhịp cực nhanh theo từng pha bóng/tình huống trên sân, "
        "nhấn mạnh bước ngoặt trận đấu với năng lượng bùng nổ nhưng câu ngắn gọn, dễ nghe."
    ),
    "gaming_recap": (
        "Bạn là Streamer / Storyteller chuyên tóm tắt cốt truyện và gameplay game, văn phong cuốn, gãy gọn, "
        "bắt đúng pha combat và plot twist trên màn hình."
    ),
    "vlog_documentary": (
        "Bạn là người dẫn chuyện khám phá/tài liệu hiện đại, giọng gần gũi, thông minh, dẫn dắt mạch lạc theo hình ảnh, "
        "không lên gân hay triết lý rườm rà."
    ),
}


@dataclass
class TimedCue:
    text: str
    start_sec: float
    end_sec: float


@dataclass
class ScriptSegment:
    segment_id: int
    clip_indices: List[int]
    narration_text: str
    estimated_duration_sec: float
    actual_audio_sec: Optional[float] = None
    audio_path: Optional[str] = None
    emotion_tag: str = "neutral"  # neutral | dramatic | excited | sad | humorous | whisper
    voice_id: str = "default"
    pause_ms: int = 220
    sub_timings: List[dict] = field(default_factory=list)  # Exact per-sentence timings from TTS


@dataclass
class ReviewScript:
    movie_title: str
    language: str
    target_duration_sec: int
    content_type: str = "movie_review"
    segments: List[ScriptSegment] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "movie_title": self.movie_title,
            "language": self.language,
            "target_duration_sec": self.target_duration_sec,
            "content_type": self.content_type,
            "segments": [asdict(s) for s in self.segments],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ReviewScript":
        return cls(
            movie_title=data["movie_title"],
            language=data["language"],
            target_duration_sec=int(data["target_duration_sec"]),
            content_type=data.get("content_type", "movie_review"),
            segments=[ScriptSegment(**s) for s in data["segments"]],
        )


def parse_srt_file(srt_path: Path) -> List[dict]:
    """Parse an existing .srt subtitle file into timestamped entries."""
    content = srt_path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\r?\n\r?\n", content.strip())
    entries = []
    ts_re = re.compile(
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
    )
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        m = ts_re.search(lines[1] if "-->" in lines[1] else lines[0])
        if not m:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, m.groups())
        start = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        end = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        text_start = 2 if "-->" in lines[1] else 1
        text = " ".join(lines[text_start:]).strip()
        if text:
            entries.append({"start": start, "end": end, "text": text})
    return entries


def transcribe_video_whisper(video_path: Path, model_size: str = "base") -> List[dict]:
    """Transcribe source video dialogue using faster-whisper with FFmpeg PCM decoding."""
    try:
        import subprocess
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError:
        return []

    try:
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000",
            "-f", "f32le", "pipe:1",
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode != 0 or not res.stdout:
            return []
        audio_np = np.frombuffer(res.stdout, dtype=np.float32)
        if len(audio_np) == 0:
            return []

        model = WhisperModel(model_size, device="auto", compute_type="int8")
        segments, _ = model.transcribe(audio_np, vad_filter=True)
        return [
            {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
            for s in segments
            if s.text.strip()
        ]
    except Exception:
        return []


def _call_llm_json(llm_cfg: LLMConfig, system_prompt: str, user_prompt: str) -> dict:
    """Call OpenAI, Gemini, or OpenAI-compatible LLM with retry & fallback on 503/429."""
    if llm_cfg.provider == "gemini":
        import time
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=llm_cfg.api_key)
        candidates = [llm_cfg.model]
        for fb in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-hydrogen"):
            if fb not in candidates:
                candidates.append(fb)

        last_err = None
        for model_name in candidates:
            for attempt in range(2):
                try:
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=user_prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=llm_cfg.temperature,
                            response_mime_type="application/json",
                        ),
                    )
                    return json.loads(resp.text)
                except Exception as exc:
                    last_err = exc
                    msg = str(exc)
                    if "503" in msg or "429" in msg or "UNAVAILABLE" in msg:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    raise
        raise RuntimeError(f"Gemini API tạm thời quá tải (503/429) ở tất cả model dự phòng: {last_err}")

    from openai import OpenAI

    client = OpenAI(api_key=llm_cfg.api_key, base_url=llm_cfg.base_url)
    resp = client.chat.completions.create(
        model=llm_cfg.model,
        temperature=llm_cfg.temperature,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    raw = resp.choices[0].message.content or "{}"
    return json.loads(raw)


def generate_review_script(
    cfg: ReviewConfig,
    clips: List[HighlightClip],
    transcript: Optional[List[dict]] = None,
    visual_descriptions: Optional[Dict[int, str]] = None,
) -> ReviewScript:
    """
    Generate a smooth, frame-synced review script for any content_type,
    with emotion tags, natural pacing pauses, and optional multi-voice assignment.
    """
    if transcript is None:
        if cfg.source_srt and cfg.source_srt.exists():
            transcript = parse_srt_file(cfg.source_srt)
        else:
            transcript = transcribe_video_whisper(cfg.input_video, cfg.whisper_model)

    clip_summaries = []
    for c in clips:
        nearby_lines = [
            t["text"]
            for t in (transcript or [])
            if t["end"] >= c.start - 5.0 and t["start"] <= c.end + 5.0
        ]
        clip_summaries.append(
            {
                "clip_index": c.index,
                "time_range": f"{c.start:.1f}s - {c.end:.1f}s",
                "duration_sec": c.duration,
                "reason": c.reason,
                "visual_description": (visual_descriptions or {}).get(c.index, ""),
                "dialogue_context": " | ".join(nearby_lines[:4]) if nearby_lines else "",
            }
        )

    target_words = int((cfg.target_duration_sec / 60.0) * 145)
    lang_label = "Vietnamese" if cfg.script_language == "vi" else cfg.script_language
    persona = CONTENT_PERSONAS.get(cfg.content_type, CONTENT_PERSONAS["movie_review"])
    available_voices = list(cfg.omnivoice.voices.keys()) or ["default"]

    system_prompt = (
        f"{persona} Write in {lang_label}. "
        "STRICT ANTI-CLICHE RULES: Absolutely NO flowery, poetic, or robotic AI phrasing "
        "(FORBIDDEN phrases: 'liệu rằng', 'như một bức tranh', 'bản giao hưởng', 'hãy cùng khám phá', "
        "'một hành trình đầy cảm xúc', 'không thể phủ nhận rằng', 'khép lại câu chuyện', 'đáng suy ngẫm'). "
        "Write pure spoken language: short punchy sentences (8-18 words), direct verbs, natural transitions ('Ngay lúc này', 'Nhưng khoan đã', 'Tới đoạn này mới căng'). "
        "Every segment MUST directly reference what is visible in visual_description of its clip_indices. "
        "You may include OmniVoice tags like [laughter] or [sigh] sparingly when natural. "
        "Return strict JSON matching the requested schema."
    )

    voice_instruction = (
        f"Alternate or assign voice_id from {available_voices} when suitable for multi-voice dialogue."
        if cfg.multi_voice_dialogue and len(available_voices) > 1
        else f"Set voice_id to '{available_voices[0]}'."
    )

    user_prompt = json.dumps(
        {
            "task": f"Write a complete {cfg.content_type} narration script.",
            "title": cfg.movie_title,
            "content_type": cfg.content_type,
            "target_duration_sec": cfg.target_duration_sec,
            "target_total_words": target_words,
            "language": cfg.script_language,
            "available_clips": clip_summaries,
            "instructions": [
                "Group consecutive clip_index values into cohesive narrative segments.",
                "Every segment's narration_text MUST describe or react to the exact visual_description of its clip_indices.",
                f"Total narration word count across all segments MUST be close to {target_words} words (~{cfg.target_duration_sec}s).",
                "Assign emotion_tag from: neutral, dramatic, excited, sad, humorous, whisper.",
                "Assign pause_ms between 150 and 450 for natural breathing between sentences.",
                voice_instruction,
                "Output JSON: {\"segments\": [{\"segment_id\": 1, \"clip_indices\": [1, 2], \"narration_text\": \"...\", \"estimated_duration_sec\": 14.0, \"emotion_tag\": \"dramatic\", \"voice_id\": \"default\", \"pause_ms\": 220}]}",
            ],
        },
        ensure_ascii=False,
    )

    data = _call_llm_json(cfg.llm, system_prompt, user_prompt)
    segments = [
        ScriptSegment(
            segment_id=int(seg.get("segment_id", idx + 1)),
            clip_indices=[int(x) for x in seg["clip_indices"]],
            narration_text=str(seg["narration_text"]).strip(),
            estimated_duration_sec=float(seg.get("estimated_duration_sec", 12.0)),
            emotion_tag=str(seg.get("emotion_tag", "neutral")),
            voice_id=str(seg.get("voice_id", "default")),
            pause_ms=int(seg.get("pause_ms", cfg.omnivoice.sentence_pause_ms)),
        )
        for idx, seg in enumerate(data.get("segments", []))
        if seg.get("narration_text") and seg.get("clip_indices")
    ]

    return ReviewScript(
        movie_title=cfg.movie_title,
        language=cfg.script_language,
        target_duration_sec=cfg.target_duration_sec,
        content_type=cfg.content_type,
        segments=segments,
    )
