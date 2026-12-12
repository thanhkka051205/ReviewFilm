from __future__ import annotations

import gc
import json
import re
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from config import ContentType, LLMConfig, ReviewConfig, ReviewStyle, check_cancelled, gemini_generate_with_fallback
from scene_extractor import HighlightClip


PLATFORM_SAFE_REPLACEMENTS = [
    (r"\bhiếp dâm\b", "xâm hại"),
    (r"\bma túy\b", "chất cấm"),
    (r"\btự tử\b", "tự kết liễu"),
    (r"\bxác chết\b", "cái xác"),
    (r"\bmáu me\b", "thương tích đầy mình"),
    (r"\bgiết chết\b", "cho đăng xuất"),
    (r"\bgiết\b", "cho bay màu"),
    (r"\bchết\b", "bay màu"),
]

ABBREV_REPLACEMENTS = [
    (r"\bDr\.\s*", "Bác sĩ "),
    (r"\bMr\.\s*", "Ông "),
    (r"\bMrs\.\s*", "Bà "),
    (r"\bMs\.\s*", "Cô "),
    (r"\bProf\.\s*", "Giáo sư "),
    (r"\bTP\.\s*", "Thành phố "),
]

GENERIC_FORBIDDEN_RE = re.compile(
    r"\b(nam chính|nữ chính|nhân vật chính|nam áo trắng|nữ áo trắng|chàng trai kia|cô gái kia|lão giả|lão già áo trắng|người đàn ông kia)\b",
    flags=re.IGNORECASE,
)

# OpenMontage script-director rule: Segment 1 must hook in 2-3s (ban slow meta-setup lead-ins)
SLOW_OPENING_FILLER_RE = re.compile(
    r"^\s*(?:hôm nay|chào mừng|xin chào|trong video này|bộ phim kể về|sau đây là|chúng ta sẽ cùng)\b",
    flags=re.IGNORECASE,
)

FOREIGN_SCRIPT_RE = re.compile(
    r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af\u0e00-\u0e7f\u0400-\u04ff]+"
)


def _detect_transcript_language(transcript: Optional[List[dict]]) -> str:
    """Detect dominant language/script of source SRT or Whisper transcript."""
    if not transcript:
        return "unknown"
    sample = " ".join(t.get("text", "") for t in transcript[:40])
    if re.search(r"[\u3040-\u30ff]", sample):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", sample):
        return "ko"
    if re.search(r"[\u4e00-\u9fff]", sample):
        return "zh"
    if re.search(r"[\u0e00-\u0e7f]", sample):
        return "th"
    if re.search(r"[\u0400-\u04ff]", sample):
        return "ru"
    if re.search(r"[ăâđêôơưĂÂĐÊÔƠƯáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", sample):
        return "vi"
    return "en_or_latin"


def _sanitize_for_tts_and_platform(text: str, target_lang: str = "vi") -> str:
    """
    Normalize text so TTS never stutters or chokes:
    - Strip leading colons/bullets (v0.4.3)
    - Expand Dr./Mr./TP. abbreviations (v0.3.7)
    - Platform-safe word replacements
    - Convert dashes/symbols (&, %, /) into natural spoken phrasing
    - Strip unreadable brackets, quotes, markdown, and leftover CJK/Kana/Hangul glyphs when target_lang == 'vi'
    """
    out = re.sub(r"^[\s:;\-–—•*#]+", "", str(text or "")).strip()
    if target_lang == "vi":
        for pat, repl in PLATFORM_SAFE_REPLACEMENTS:
            out = re.sub(pat, repl, out, flags=re.IGNORECASE)
        for pat, repl in ABBREV_REPLACEMENTS:
            out = re.sub(pat, repl, out, flags=re.IGNORECASE)

    out = out.replace("&", " và ").replace("%", " phần trăm")
    out = re.sub(r"\s*[—–]+\s*", ", ", out)
    out = re.sub(r"--+", ", ", out)
    out = out.replace("...", ".").replace("..", ".")
    out = re.sub(r"(?<=\S)/(?=\S)", ", ", out)
    out = re.sub(r'[*#_~`【】「」『』()\[\]{}"“”‘’<>|\\]', " ", out)

    if target_lang == "vi":
        out = FOREIGN_SCRIPT_RE.sub(" ", out)

    out = re.sub(r"\s+([,.!?;:])", r"\1", out)
    out = re.sub(r"([,.!?;:])(?=\S)", r"\1 ", out)
    out = re.sub(r"([,.!?;:])\s*\1+", r"\1", out)
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r"^[\s:;\-–—•]+", "", out).strip()
    return out


CONTENT_PERSONAS: Dict[ContentType, str] = {
    "movie_review": (
        "Bạn là Reviewer Phim triệu view kiểu hiện đại trên YouTube/TikTok (nhịp nhanh, gãy gọn, đời thường, sắc sảo). "
        "Mở đầu bằng 1 câu hook đánh thẳng vào hành động hoặc kết quả gây tò mò ngay trong 2-3 giây đầu. Kể thẳng diễn biến đang xảy ra trên khung hình, "
        "pha nhận xét sắc bén tự nhiên như đang kể chuyện cho bạn bè nghe."
    ),
    "anime_recap": (
        "Bạn là Reviewer Anime / Hoạt hình 3D Tiên Hiệp chuyên nghiệp, am hiểu tu vi, tông môn, chiêu thức. "
        "Giọng kể nhiệt huyết, gãy gọn, nắm bắt cực nhanh từng pha giao đấu, đột phá cảnh giới và cú lật kèo."
    ),
    "short_drama": (
        "Bạn là người kể chuyện Phim Ngắn / Drama tổng tài, báo thù, xuyên không với nhịp dồn dập, bắt đúng cao trào, "
        "vả mặt cực gắt, nhấn mạnh mâu thuẫn nhân vật rõ ràng ngay từng giây."
    ),
    "documentary": (
        "Bạn là người dẫn chuyện khám phá/tài liệu hiện đại, giọng gần gũi, thông minh, dẫn dắt mạch lạc theo hình ảnh, "
        "không lên gân hay triết lý rườm rà."
    ),
    "gaming_story": (
        "Bạn là Streamer / Storyteller chuyên tóm tắt cốt truyện và gameplay game, văn phong cuốn, gãy gọn, "
        "bắt đúng pha combat và plot twist trên màn hình."
    ),
}

REVIEW_STYLE_GUIDES: Dict[ReviewStyle, str] = {
    "storyteller": (
        "PHONG CÁCH KỂ CHUYỆN CUỐN HÚT: Kể mạch lạc theo trình tự nhân-quả của cảnh, giữ nhịp liên tục, "
        "giọng tự nhiên, kịch tính vừa đủ, kết nối mượt giữa các phân cảnh."
    ),
    "concise": (
        "PHONG CÁCH NGẮN GỌN, SÚC TÍCH: Bám sát diễn biến, câu nào cũng phải có thông tin mới, tuyệt đối không lan man, "
        "không tả thừa dáng đi/ánh mắt/không khí; chỉ chêm 1 nhận xét ngắn sắc lẹm ở điểm bước ngoặt."
    ),
    "witty": (
        "PHONG CÁCH HÀI HƯỚC, CHÂM BIẾM: Thẳng thắn, hơi gắt và cà khịa đúng chỗ ('gáy sớm ăn gì', 'pha xử lý đi vào lòng đất'), "
        "nhưng vẫn giữ mạch cốt truyện rõ ràng, nghe đến đâu hiểu ngay đến đó."
    ),
    "deep_analysis": (
        "PHONG CÁCH PHÂN TÍCH CHIỀU SÂU: Vừa kể diễn biến trên cảnh vừa bóc tách động cơ nhân vật, ẩn ý chi tiết và bước ngoặt tâm lý, "
        "kết bài có đánh giá tổng thể bộ phim rõ ràng."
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
    sub_timings: List[dict] = field(default_factory=list)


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


def _split_long_whisper_segment(start: float, end: float, text: str) -> List[dict]:
    """v0.3.11: Split overly long Whisper segments (>8s or multi-sentence) into clean sentence cues."""
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    dur = max(0.2, end - start)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", clean) if s.strip()]
    if len(sentences) <= 1 and dur <= 8.5:
        return [{"start": round(start, 2), "end": round(end, 2), "text": clean}]

    if len(sentences) <= 1:
        # Split long single run-on clause by commas or word count
        words = clean.split()
        chunk_sz = max(6, len(words) // max(2, int(dur // 5.0)))
        sentences = [" ".join(words[i : i + chunk_sz]) for i in range(0, len(words), chunk_sz)]

    total_chars = max(1, sum(len(s) for s in sentences))
    out: List[dict] = []
    cur = start
    for idx, sent in enumerate(sentences):
        share = dur * (len(sent) / total_chars)
        nxt = end if idx == len(sentences) - 1 else min(end, cur + max(0.4, share))
        out.append({"start": round(cur, 2), "end": round(nxt, 2), "text": sent})
        cur = nxt
    return out


def transcribe_video_whisper(
    video_path: Path,
    model_size: str = "base",
    cancel_event: Optional[threading.Event] = None,
) -> List[dict]:
    """Transcribe source video dialogue using faster-whisper with FFmpeg PCM decoding & memory cleanup."""
    check_cancelled(cancel_event)
    try:
        import subprocess
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError:
        return []

    model = None
    try:
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-fflags", "+genpts",
            "-i", str(video_path), "-vn", "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "16000",
            "-f", "f32le", "pipe:1",
        ]
        res = subprocess.run(cmd, capture_output=True)
        check_cancelled(cancel_event)
        if res.returncode != 0 or not res.stdout:
            return []
        audio_np = np.frombuffer(res.stdout, dtype=np.float32)
        if len(audio_np) == 0:
            return []

        check_cancelled(cancel_event)
        model = WhisperModel(model_size, device="auto", compute_type="int8")
        segments, _ = model.transcribe(audio_np, vad_filter=True)
        out: List[dict] = []
        last_norm = ""
        for s in segments:
            check_cancelled(cancel_event)
            txt = s.text.strip()
            if not txt:
                continue
            for item in _split_long_whisper_segment(float(s.start), float(s.end), txt):
                norm = item["text"].lower()
                # v0.3.10: Deduplicate consecutive identical subtitle lines
                if norm and norm != last_norm:
                    out.append(item)
                    last_norm = norm
        return out
    except Exception as exc:
        if exc.__class__.__name__ == "RenderCancelledError":
            raise
        return []
    finally:
        if model is not None:
            del model
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def search_movie_lore(movie_title: str, llm_cfg: LLMConfig) -> str:
    """
    Search the web for exact character names, relationships, sects, skills, and plot context
    for `movie_title` so the script uses 100% accurate names & honorifics (never 'nam chính').
    """
    title = (movie_title or "").strip()
    if not title or title.lower() in ("phim review", "review video", "video"):
        return ""

    if llm_cfg.provider == "gemini" and llm_cfg.api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=llm_cfg.api_key)
            resp = client.models.generate_content(
                model="gemini-3.5-flash-lite" if (not llm_cfg.model or "gemini-2." in llm_cfg.model) else llm_cfg.model,
                contents=(
                    f"Tra cứu nhanh thông tin phim/truyện '{title}': liệt kê chính xác tên các nhân vật chính và phụ, "
                    "mối quan hệ/xưng hô giữa các nhân vật, tên tông môn/chiêu thức/địa danh đặc trưng (viết chuẩn Hán-Việt nếu là phim Trung/tiên hiệp), "
                    "và tóm tắt ngắn bối cảnh cốt truyện."
                ),
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.2,
                ),
            )
            txt = (resp.text or "").strip()
            if txt:
                return txt[:2500]
        except Exception:
            pass

    try:
        import urllib.parse
        import urllib.request

        q = urllib.parse.quote_plus(f"{title} nhân vật cốt truyện")
        req = urllib.request.Request(
            f"https://html.duckduckgo.com/html/?q={q}",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            html_txt = r.read().decode("utf-8", errors="ignore")
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html_txt, flags=re.S)
        clean = [re.sub(r"<[^>]+>", "", s).strip() for s in snippets[:5]]
        if clean:
            return " | ".join(clean)[:1800]
    except Exception:
        pass
    return ""


def _call_llm_json(llm_cfg: LLMConfig, system_prompt: str, user_prompt: str) -> dict:
    if not llm_cfg.api_key:
        raise RuntimeError(
            "LLM API key is missing. Set OPENAI_API_KEY or GEMINI_API_KEY in your .env file or UI."
        )

    if llm_cfg.provider == "gemini":
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=llm_cfg.api_key)
        resp = gemini_generate_with_fallback(
            client,
            llm_cfg.model,
            f"{system_prompt}\n\n{user_prompt}",
            types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=llm_cfg.temperature,
            ),
        )
        return json.loads(resp.text)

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
    return json.loads(resp.choices[0].message.content)


def _summarize_long_transcript(transcript: List[dict], movie_title: str, llm_cfg: LLMConfig) -> str:
    """v0.2.88: For long movies (>250 subtitle lines), summarize dialogue in chunks so AI retains full plot."""
    if not transcript or len(transcript) <= 250:
        return ""
    chunk_size = 180
    summaries: List[str] = []
    for i in range(0, min(len(transcript), 900), chunk_size):
        chunk = transcript[i : i + chunk_size]
        lines = [f"[{c['start']:.0f}s] {c['text']}" for c in chunk]
        try:
            res = _call_llm_json(
                llm_cfg,
                "Tóm tắt ngắn gọn mạch truyện và tên nhân vật xuất hiện trong đoạn phụ đề phim. Trả về JSON: {\"summary\": \"...\"}",
                json.dumps({"movie": movie_title, "lines": lines}, ensure_ascii=False),
            )
            if res.get("summary"):
                summaries.append(str(res["summary"]).strip())
        except Exception:
            continue
    return " | ".join(summaries)[:2600]


def _deduplicate_adjacent_sentences(segments: List[ScriptSegment]) -> List[ScriptSegment]:
    """v0.3.1: Remove accidental repeated boundary sentence between consecutive segments."""
    prev_last = ""
    for seg in segments:
        sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", seg.narration_text) if s.strip()]
        if sents and prev_last and sents[0].lower() == prev_last.lower():
            sents = sents[1:]
            if sents:
                seg.narration_text = " ".join(sents)
        if sents:
            prev_last = sents[-1]
    return segments



def _expand_script_to_target_words(
    cfg: ReviewConfig,
    segments: List[ScriptSegment],
    clip_map: Dict[int, dict],
    lore_context: str,
    target_words: int,
    eff_speed: float,
    cancel_event: Optional[threading.Event] = None,
) -> List[ScriptSegment]:
    """Ensure generated script reaches at least ~80% of target_words so review matches target duration (e.g. 65% of movie)."""
    for _pass in range(2):
        cur_words = sum(len(s.narration_text.split()) for s in segments)
        if cur_words >= int(target_words * 0.80) or target_words < 120:
            break
        check_cancelled(cancel_event)
        scale = min(2.6, target_words / max(1, cur_words))
        payload_segs = [
            {
                "segment_id": s.segment_id,
                "clip_indices": s.clip_indices,
                "clips": [clip_map.get(cid, {}) for cid in s.clip_indices],
                "current_text": s.narration_text,
                "target_words_for_segment": max(35, int(round(len(s.narration_text.split()) * scale))),
            }
            for s in segments
        ]
        try:
            res = _call_llm_json(
                cfg.llm,
                (
                    "Bạn là biên tập viên kịch bản review phim ngôi thứ 3. Kịch bản hiện tại bị NGẮN HƠN NHIỀU so với thời lượng mục tiêu. "
                    "Hãy viết MỞ RỘNG và CHI TIẾT HƠN TỪNG ĐOẠN dưới đây bằng cách kể kỹ hơn diễn biến, đối thoại, chiêu thức và tình huống đang chiếu trong clips/dialogue_context/visual_description của đoạn đó "
                    "(TUYỆT ĐỐI không bịa cảnh ngoài phim, không dùng từ chung chung 'nam chính/nữ chính', không thêm lời chào rườm rà). "
                    "Mỗi đoạn phải đạt sát `target_words_for_segment` từ. "
                    "Trả về JSON: {\"segments\": [{\"segment_id\": 1, \"narration_text\": \"...\", \"estimated_duration_sec\": 18.0}]}"
                ),
                json.dumps(
                    {
                        "movie_title": cfg.movie_title,
                        "total_target_words": target_words,
                        "character_roster": cfg.character_roster,
                        "lore_context": lore_context[:1200],
                        "segments": payload_segs,
                    },
                    ensure_ascii=False,
                ),
            )
            expanded_map = {
                int(item["segment_id"]): item
                for item in res.get("segments", [])
                if item.get("narration_text")
            }
            wps = 2.9 * eff_speed
            for s in segments:
                if s.segment_id in expanded_map:
                    new_txt = _sanitize_for_tts_and_platform(
                        str(expanded_map[s.segment_id]["narration_text"]),
                        target_lang=cfg.script_language,
                    )
                    if len(new_txt.split()) > len(s.narration_text.split()):
                        s.narration_text = new_txt
                        s.estimated_duration_sec = round(len(new_txt.split()) / max(1.5, wps), 2)
        except Exception:
            break
    return segments


def _audit_and_refine_segments(
    cfg: ReviewConfig,
    segments: List[ScriptSegment],
    clip_map: Dict[int, dict],
    lore_context: str,
    eff_speed: float,
    cancel_event: Optional[threading.Event] = None,
) -> List[ScriptSegment]:
    """
    v0.4.5 + v0.3.15 + v0.3.6 + OpenMontage script-director / edit-director Standalone Test:
    Audit each generated block for:
    1) Generic forbidden terms ('nam chính', 'nữ chính', 'nam áo trắng'...)
    2) Slow meta-setup lead-in in Segment 1 (must hook in first 2-3s on action/result)
    3) Severe duration overshoot (>1.35x clip duration) or undershoot (<0.35x)
    Rewrite ONLY the flagged blocks so pacing, standalone clarity & scene sync stay tight without spoilers.
    """
    wps = 2.9 * eff_speed
    flagged = []
    for idx, seg in enumerate(segments):
        clip_dur = sum(clip_map.get(cid, {}).get("duration_sec", 8.0) for cid in seg.clip_indices)
        words = len(seg.narration_text.split())
        est_sec = words / max(1.5, wps)
        has_generic = bool(GENERIC_FORBIDDEN_RE.search(seg.narration_text))
        slow_hook = (idx == 0) and bool(SLOW_OPENING_FILLER_RE.search(seg.narration_text))
        too_long = clip_dur > 4.0 and est_sec > clip_dur * 1.35
        too_short = clip_dur > 6.0 and est_sec < clip_dur * 0.35
        if has_generic or slow_hook or too_long or too_short:
            target_w = max(12, int(round(clip_dur * wps)))
            flagged.append(
                {
                    "segment_id": seg.segment_id,
                    "clip_indices": seg.clip_indices,
                    "clips": [clip_map.get(cid, {}) for cid in seg.clip_indices],
                    "current_text": seg.narration_text,
                    "target_words": target_w,
                    "issues": [
                        x
                        for x, cond in (
                            ("contains_generic_pronoun", has_generic),
                            ("slow_filler_opening_hook_needed", slow_hook),
                            ("too_long_vs_video", too_long),
                            ("too_short_vs_video", too_short),
                        )
                        if cond
                    ],
                }
            )

    if not flagged:
        return segments

    check_cancelled(cancel_event)
    try:
        fix_res = _call_llm_json(
            cfg.llm,
            (
                "Bạn là biên tập viên kịch bản review phim ngôi thứ 3 (áp dụng OpenMontage Script Director & Edit Director). "
                "Hãy viết lại CHỈ những đoạn bị gắn cờ dưới đây sao cho: "
                "1) Tuyệt đối không dùng 'nam chính', 'nữ chính', 'nhân vật chính', 'nam áo trắng', 'người đàn ông kia' — bắt buộc gọi đúng TÊN RIÊNG từ character_roster/lore_context hoặc vai trò cụ thể. "
                "2) Nếu bị gắn cờ slow_filler_opening_hook_needed: cắt bỏ hoàn toàn lời chào/giới thiệu rườm rà ('Hôm nay...', 'Bộ phim kể về...'), lao thẳng vào tình huống/hành động đắt giá nhất trong 2-3 giây đầu. "
                "3) Standalone Test & Payoff: mỗi đoạn phải rõ chủ ngữ-hành động-kết quả, không bỏ lửng giữa chừng trước khi trả lời tình huống của cảnh, KHÔNG kể trước sự việc của cảnh sau. "
                "4) Số từ bám sát target_words để khớp khít với độ dài đoạn hình. "
                "Trả về JSON: {\"segments\": [{\"segment_id\": 1, \"narration_text\": \"...\"}]}"
            ),
            json.dumps(
                {
                    "movie_title": cfg.movie_title,
                    "character_roster": cfg.character_roster,
                    "lore_context": lore_context[:1200],
                    "flagged_segments": flagged[:12],
                },
                ensure_ascii=False,
            ),
        )
        fixed_map = {
            int(item["segment_id"]): _sanitize_for_tts_and_platform(str(item["narration_text"]), target_lang=cfg.script_language)
            for item in fix_res.get("segments", [])
            if item.get("narration_text")
        }
        for seg in segments:
            if seg.segment_id in fixed_map and fixed_map[seg.segment_id]:
                seg.narration_text = fixed_map[seg.segment_id]
    except Exception:
        pass
    return segments


def generate_review_script(
    cfg: ReviewConfig,
    clips: List[HighlightClip],
    transcript: Optional[List[dict]] = None,
    visual_descriptions: Optional[Dict[int, str]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> ReviewScript:
    """
    Generate a smooth, frame-synced review script for any content_type & review_style,
    with OpenMontage script-director / edit-director hook & standalone quality gates,
    story adherence control, anti-spoiler per-block auditing, and TTS sanitization.
    """
    if transcript is None:
        if cfg.source_srt and cfg.source_srt.exists():
            transcript = parse_srt_file(cfg.source_srt)
        else:
            transcript = transcribe_video_whisper(cfg.input_video, cfg.whisper_model, cancel_event=cancel_event)

    clip_summaries = []
    clip_map: Dict[int, dict] = {}
    for c in clips:
        nearby_lines = [
            t["text"]
            for t in (transcript or [])
            if t["end"] >= c.start - 5.0 and t["start"] <= c.end + 5.0
        ]
        summary_item = {
            "clip_index": c.index,
            "time_range": f"{c.start:.1f}s - {c.end:.1f}s",
            "duration_sec": c.duration,
            "reason": c.reason,
            "visual_description": (visual_descriptions or {}).get(c.index, ""),
            "dialogue_context": " | ".join(nearby_lines[:4]) if nearby_lines else "",
        }
        clip_summaries.append(summary_item)
        clip_map[c.index] = summary_item

    eff_speed = max(0.75, min(1.6, float(cfg.omnivoice.speed or 1.12)))
    lore_context = ""
    if getattr(cfg.llm, "enable_web_search", True):
        lore_context = search_movie_lore(cfg.movie_title, cfg.llm)

    long_plot_summary = _summarize_long_transcript(transcript or [], cfg.movie_title, cfg.llm)

    # v0.4.0: Calibrated word rate matching speaking speed
    target_words = int((cfg.target_duration_sec / 60.0) * 175 * eff_speed)
    lang_label = "Vietnamese" if cfg.script_language == "vi" else cfg.script_language
    persona = CONTENT_PERSONAS.get(cfg.content_type, CONTENT_PERSONAS["movie_review"])
    style_guide = REVIEW_STYLE_GUIDES.get(getattr(cfg, "review_style", "storyteller"), REVIEW_STYLE_GUIDES["storyteller"])
    adherence = max(1, min(10, int(getattr(cfg, "story_adherence", 8))))
    adherence_note = (
        f"MỨC BÁM PHIM = {adherence}/10: "
        + (
            "Ưu tiên tối đa kể sát diễn biến cốt truyện trên từng cảnh, nhận xét thật thưa và ngắn."
            if adherence >= 8
            else ("Cân bằng giữa kể diễn biến và chen nhận xét/phân tích." if adherence >= 5 else "Bình luận, phân tích và pha trò nhiều hơn bên cạnh việc bám mạch truyện.")
        )
    )
    available_voices = list(cfg.omnivoice.voices.keys()) or ["default"]

    system_prompt = (
        f"{persona} {style_guide} {adherence_note} Write in {lang_label}. "
        "PHONG CÁCH GIỌNG VĂN BẮT BUỘC: Giọng kể chuyện của reviewer người miền Bắc — thẳng thắn, tự nhiên, hơi gắt nhẹ cho cuốn, đậm chất đời thường. "
        "QUY TẮC BẮT BUỘC VỀ NGÔI KỂ, TÊN NHÂN VẬT & NHỊP ĐỌC LIÊN TỤC: "
        "1) CẤM TUYỆT ĐỐI NGÔI KỂ THỨ 1: Không bao giờ xưng 'tôi', 'mình', 'tao', 'chúng tôi' trong lời dẫn chuyện. BẮT BUỘC dùng ngôi kể thứ 3. "
        "2) CẤM TUYỆT ĐỐI CÁC TỪ CHUNG CHUNG: Cấm hoàn toàn các từ 'nam chính', 'nữ chính', 'nhân vật chính', 'chàng trai kia', 'cô gái kia', 'lão già', 'lão giả', 'một cao thủ', 'nam áo trắng', 'lão già áo trắng'. "
        "BẮT BUỘC gọi đúng TÊN RIÊNG của nhân vật, tông môn, chiêu thức lấy từ movie_lore_context, character_roster_override, title và dialogue_context/SRT. Nếu SRT bị lỗi nghe nhầm chính tả, hãy tự đối chiếu movie_lore_context để sửa lại cho chuẩn! Nếu không chắc tên một nhân vật phụ, gọi theo vai trò cụ thể chứ không đoán bừa. "
        "3) CẤM TUYỆT ĐỐI tả kỹ thuật quay phim ('góc quay', 'máy quay', 'ống kính', 'khung hình', 'cận cảnh', 'toàn cảnh') và CẤM tả dáng đi, ánh mắt, không khí rườm rà. "
        "4) BÁM SÁT CẢNH HIỆN TẠI & CHỐNG SPOILER: Mỗi đoạn chỉ kể đúng AI đang làm GÌ với AI và TẠI SAO ở ngay clip đó, TUYỆT ĐỐI không kể trước sự việc của đoạn phim sau! Nối mạch mượt giữa các cảnh cách quãng ('Ngay lập tức...', 'Thấy vậy...', 'Không ngờ...'). Câu ngắn dứt khoát, đọc liên tục không nghỉ chết. "
        "5) OPENMONTAGE SCRIPT & EDIT DIRECTOR (STANDALONE TEST): Mỗi đoạn phải tự đứng vững về nghĩa (không dùng đại từ mơ hồ thiếu chủ ngữ, không dắt vòng vo kiểu mở bài), và phải khép lại trọn vẹn kết quả/payoff của cảnh đó trước khi chuyển cảnh. "
        "CẤU TRÚC KỊCH BẢN: "
        "- Đoạn 1 (Hook 2-3s đầu): CẤM mở đầu kiểu 'Hôm nay...', 'Chào mừng...', 'Bộ phim kể về...'. Lao thẳng vào hành động hoặc tình huống éo le + vai trò nhân vật trước rồi mới gọi tên để kéo chú ý ngay lập tức. "
        "- Thân bài: Kể mạch truyện liền mạch theo từng khối clip, phân bổ đều toàn mạch phim, không dồn cục một chỗ. "
        "- Đoạn cuối (Kết & Đánh giá): Đúc kết ngắn gọn đánh giá tổng thể bộ phim + 1 câu hỏi mở kích thích bình luận. "
        "LÁCH TỪ NHẠY CẢM & TỐI ƯU TTS: "
        "- Tuyệt đối KHÔNG dùng: giết, chết, tự tử, hiếp dâm, ma túy, xác chết -> thay bằng: cho bay màu, đăng xuất, tự kết liễu, xâm hại, chất cấm, cái xác (với chiêu thức tu tiên như huyết hải thì giữ tự nhiên là huyết hải). "
        "- KHÔNG viết tắt kiểu 'Dr.', 'Mr.', 'Mrs.', 'TP.', KHÔNG để dấu ':' hay '-' ở đầu câu, KHÔNG dùng số La Mã hoặc ký tự đặc biệt (*, #, ...). "
        "XỬ LÝ ĐA NGÔN NGỮ: Nếu ngôn ngữ đầu ra là tiếng Việt, dịch & chuyển ngữ 100% sang tiếng Việt chuẩn, tên nhân vật viết chữ Latin (Hán-Việt), TUYỆT ĐỐI không để sót chữ Hán/Hàn/Nhật. "
        "Return strict JSON matching the requested schema."
    )

    voice_instruction = (
        f"Alternate or assign voice_id from {available_voices} when suitable for multi-voice dialogue."
        if cfg.multi_voice_dialogue and len(available_voices) > 1
        else f"Set voice_id to '{available_voices[0]}'."
    )

    user_prompt = json.dumps(
        {
            "task": f"Write a complete {cfg.content_type} narration script in '{getattr(cfg, 'review_style', 'storyteller')}' style.",
            "title": cfg.movie_title,
            "movie_lore_context": lore_context,
            "long_movie_plot_summary": long_plot_summary,
            "character_roster_override": cfg.character_roster,
            "content_type": cfg.content_type,
            "review_style": getattr(cfg, "review_style", "storyteller"),
            "story_adherence": adherence,
            "target_duration_sec": cfg.target_duration_sec,
            "target_total_words": target_words,
            "language": cfg.script_language,
            "detected_source_dialogue_language": _detect_transcript_language(transcript),
            "available_clips": clip_summaries,
            "instructions": [
                "Group consecutive clip_index values into cohesive narrative segments.",
                "Segment 1 MUST pass the 2-3s Hook rule: start immediately with action/conflict/result, zero meta-intro.",
                "Every segment MUST pass the Standalone Test: clear subject, complete beat payoff, zero unresolved pronouns or spoilers for later clips.",
                f"Total narration word count across all segments MUST be close to {target_words} words (~{cfg.target_duration_sec}s).",
                "Assign emotion_tag from: neutral, dramatic, excited, sad, humorous, whisper.",
                "Assign pause_ms between 10 and 40 for fast, continuous non-stop narration.",
                voice_instruction,
                'Output JSON: {"segments": [{"segment_id": 1, "clip_indices": [1, 2], "narration_text": "...", "estimated_duration_sec": 14.0, "emotion_tag": "dramatic", "voice_id": "default", "pause_ms": 20}]}',
            ],
        },
        ensure_ascii=False,
    )

    data = _call_llm_json(cfg.llm, system_prompt, user_prompt)
    raw_segments = data.get("segments", [])
    if cfg.script_language == "vi" and any(
        FOREIGN_SCRIPT_RE.search(str(s.get("narration_text", ""))) for s in raw_segments
    ):
        fix_prompt = json.dumps(
            {
                "task": "Translate and transliterate ALL remaining foreign characters (Chinese/Japanese/Korean/etc.) into natural Vietnamese so Vietnamese TTS reads smoothly with zero stuttering.",
                "segments": [
                    {"segment_id": s.get("segment_id"), "narration_text": s.get("narration_text")}
                    for s in raw_segments
                ],
                "output_format": {"segments": [{"segment_id": 1, "narration_text": "..."}]},
            },
            ensure_ascii=False,
        )
        try:
            fixed = _call_llm_json(
                cfg.llm,
                "You are a Vietnamese localization & TTS editor. Output 100% pure Vietnamese text with Sino-Vietnamese character names and zero foreign characters or symbols. Return strict JSON.",
                fix_prompt,
            )
            fixed_map = {int(x["segment_id"]): str(x["narration_text"]) for x in fixed.get("segments", []) if x.get("narration_text")}
            for s in raw_segments:
                sid = int(s.get("segment_id", 0))
                if sid in fixed_map:
                    s["narration_text"] = fixed_map[sid]
        except Exception:
            pass

    segments = [
        ScriptSegment(
            segment_id=int(seg.get("segment_id", idx + 1)),
            clip_indices=[int(x) for x in seg["clip_indices"]],
            narration_text=_sanitize_for_tts_and_platform(str(seg["narration_text"]), target_lang=cfg.script_language),
            estimated_duration_sec=float(seg.get("estimated_duration_sec", 12.0)),
            emotion_tag=str(seg.get("emotion_tag", "neutral")),
            voice_id=str(seg.get("voice_id", "default")),
            pause_ms=int(seg.get("pause_ms", cfg.omnivoice.sentence_pause_ms)),
        )
        for idx, seg in enumerate(raw_segments)
        if seg.get("narration_text") and seg.get("clip_indices")
    ]

    segments = _expand_script_to_target_words(cfg, segments, clip_map, lore_context, target_words, eff_speed, cancel_event=cancel_event)
    segments = _audit_and_refine_segments(cfg, segments, clip_map, lore_context, eff_speed, cancel_event=cancel_event)
    segments = _deduplicate_adjacent_sentences(segments)

    return ReviewScript(
        movie_title=cfg.movie_title,
        language=cfg.script_language,
        target_duration_sec=cfg.target_duration_sec,
        content_type=cfg.content_type,
        segments=segments,
    )
