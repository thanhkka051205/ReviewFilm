from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
import threading
from pathlib import Path
from typing import Dict, List, Optional

from config import ContentType, LLMConfig, ReviewConfig, check_cancelled
from scene_extractor import HighlightClip


PLATFORM_SAFE_REPLACEMENTS = [
    (r"\bhiếp dâm\b", "xâm hại"),
    (r"\bma túy\b", "chất cấm"),
    (r"\btự tử\b", "tự kết liễu"),
    (r"\bxác chết\b", "cái xác"),
    (r"\bmáu me\b", "chất lỏng màu đỏ"),
    (r"\bgiết chết\b", "cho đăng xuất"),
    (r"\bgiết\b", "cho bay màu"),
    (r"\bchết\b", "bay màu"),
]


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
    Normalize text so Vietnamese TTS (Edge-TTS / OmniVoice) never stutters or chokes:
    - Platform-safe word replacements
    - Convert dashes/symbols (&, %, /) into natural spoken phrasing
    - Strip unreadable brackets, quotes, markdown, and leftover CJK/Kana/Hangul glyphs when target_lang == 'vi'
    - Fix punctuation spacing
    """
    out = text
    for pat, repl in PLATFORM_SAFE_REPLACEMENTS:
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
    return out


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


def transcribe_video_whisper(
    video_path: Path,
    model_size: str = "base",
    cancel_event: Optional[threading.Event] = None,
) -> List[dict]:
    """Transcribe source video dialogue using faster-whisper with FFmpeg PCM decoding."""
    check_cancelled(cancel_event)
    try:
        import subprocess
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError:
        return []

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
        out = []
        for s in segments:
            check_cancelled(cancel_event)
            if s.text.strip():
                out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()})
        return out
    except Exception as exc:
        if exc.__class__.__name__ == "RenderCancelledError":
            raise
        return []




def search_movie_lore(movie_title: str, llm_cfg: LLMConfig) -> str:
    """
    Search the web for exact character names, relationships, sects, skills, and plot context
    for `movie_title` so the script uses 100% accurate names & honorifics (never 'nam chính').
    """
    title = (movie_title or "").strip()
    if not title or title.lower() in ("phim review", "review video", "video"):
        return ""

    gemini_key = llm_cfg.api_key if llm_cfg.provider == "gemini" else None
    if gemini_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=gemini_key)
            q_prompt = (
                f"Hãy tìm kiếm thông tin chính xác về '{title}' (phim / hoạt hình / truyện). "
                "Liệt kê ngắn gọn bằng tiếng Việt:\n"
                "1. Tên chuẩn của nhân vật chính và các nhân vật xuất hiện liên quan.\n"
                "2. Cách xưng hô, phe phái / tông môn / gia tộc, chiêu thức / bảo vật đặc trưng.\n"
                "3. Tóm tắt nhanh diễn biến chính của tập/phần này để reviewer kể đúng tên và đúng cốt truyện."
            )
            for m in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-neon"):
                try:
                    resp = client.models.generate_content(
                        model=m,
                        contents=q_prompt,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                            temperature=0.2,
                        ),
                    )
                    if resp.text and resp.text.strip():
                        return resp.text.strip()[:2500]
                except Exception:
                    continue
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
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, flags=re.DOTALL)
        cleaned = [re.sub(r"<[^>]+>", "", s).strip() for s in snippets[:6]]
        return " | ".join(c for c in cleaned if c)[:2000]
    except Exception:
        return ""


def _call_llm_json(llm_cfg: LLMConfig, system_prompt: str, user_prompt: str) -> dict:
    """Call OpenAI, Gemini, or OpenAI-compatible LLM with retry & fallback on 503/429."""
    if llm_cfg.provider == "gemini":
        import time
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=llm_cfg.api_key)
        candidates = [llm_cfg.model]
        for fb in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-neon", "gemini-4-hydrogen"):
            if fb not in candidates:
                candidates.append(fb)

        last_err = None
        for model_name in candidates:
            for attempt in range(3):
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
                    if "404" in msg or "NOT_FOUND" in msg:
                        break
                    if "503" in msg or "429" in msg or "UNAVAILABLE" in msg or "RESOURCE_EXHAUSTED" in msg:
                        time.sleep(2.5 * (attempt + 1))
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
    cancel_event: Optional[threading.Event] = None,
) -> ReviewScript:
    """
    Generate a smooth, frame-synced review script for any content_type,
    with emotion tags, natural pacing pauses, and optional multi-voice assignment.
    """
    if transcript is None:
        if cfg.source_srt and cfg.source_srt.exists():
            transcript = parse_srt_file(cfg.source_srt)
        else:
            transcript = transcribe_video_whisper(cfg.input_video, cfg.whisper_model, cancel_event=cancel_event)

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

    eff_speed = max(0.75, min(1.6, float(cfg.omnivoice.speed or 1.12)))
    lore_context = ""
    if getattr(cfg.llm, "enable_web_search", True):
        lore_context = search_movie_lore(cfg.movie_title, cfg.llm)

    target_words = int((cfg.target_duration_sec / 60.0) * 175 * eff_speed)
    lang_label = "Vietnamese" if cfg.script_language == "vi" else cfg.script_language
    persona = CONTENT_PERSONAS.get(cfg.content_type, CONTENT_PERSONAS["movie_review"])
    available_voices = list(cfg.omnivoice.voices.keys()) or ["default"]

    system_prompt = (
        f"{persona} Write in {lang_label}. "
        "PHONG CÁCH GIỌNG VĂN BẮT BUỘC: Giọng kể chuyện của reviewer người miền Bắc — thẳng thắn, tự nhiên, hơi gắt và thô bạo một chút cho cuốn, đậm chất đời thường (dùng tự nhiên kiểu: 'nói thẳng ra là', 'căng đét', 'gáy sớm ăn gì', 'không nói nhiều', 'toang thật sự'). "
        "QUY TẮC BẮT BUỘC VỀ NGÔI KỂ, TÊN NHÂN VẬT & NHỊP ĐỌC LIÊN TỤC: "
        "1) CẤM TUYỆT ĐỐI NGÔI KỂ THỨ 1: Không bao giờ xưng 'tôi', 'mình', 'tao', 'chúng tôi' trong lời dẫn chuyện. BẮT BUỘC dùng ngôi kể thứ 3. "
        "2) CẤM TUYỆT ĐỐI CÁC TỪ CHUNG CHUNG: Cấm hoàn toàn các từ 'nam chính', 'nữ chính', 'nhân vật chính', 'chàng trai kia', 'cô gái kia', 'lão già', 'lão giả', 'một cao thủ', 'nam áo trắng', 'lão già áo trắng'. " 
        "BẮT BUỘC gọi đúng TÊN RIÊNG của nhân vật, tông môn, chiêu thức lấy từ movie_lore_context, title và dialogue_context/SRT (ví dụ: Vương Lâm, Thanh Thủy, Diêu gia, Lôi Tiên Điện, Hô Phong, Hoán Vũ...). Nếu SRT bị lỗi nghe nhầm chính tả (vd 'Nhiêu Gia' -> 'Diêu gia', 'hồ phông' -> 'Hô Phong'), hãy tự đối chiếu movie_lore_context để sửa lại cho chuẩn! "
        "3) CẤM TUYỆT ĐỐI tả kỹ thuật quay phim ('góc quay', 'máy quay', 'ống kính', 'khung hình', 'cận cảnh', 'toàn cảnh'). "
        "4) BÁM SÁT KHUNG HÌNH & CỐT TRUYỆN: Chỉ kể hành động cốt truyện chính và diễn biến nhân vật đang diễn ra trên cảnh đó; CẤM tả dáng đi, ánh mắt, không khí rườm rà và CẤM bịa chuyện không có trên hình. NGHE ĐẾN ĐÂU HIỂU NGAY ĐẾN ĐÓ & ĐỌC KHÔNG NGỪNG: Mỗi đoạn phải kể thẳng AI đang làm GÌ với AI và TẠI SAO ngay tại cảnh đó theo mạch nhân-quả liên tục ('Ngay lập tức...', 'Thấy vậy...', 'Không ngờ...', 'Thế là...'). Câu ngắn dứt khoát, nối đuôi nhau liên tục không nghỉ chết như video review mẫu! "
        "BỘ TỪ KHÓA THEO THỂ LOẠI PHIM (tự nhận diện thể loại phù hợp nhất): "
        "- Hành động/Võ thuật: nghẹt thở, mãn nhãn, cận chiến khốc liệt, tung đòn chí mạng, cuộc thanh trừng, không một động tác thừa. "
        "- Tâm lý/Trinh thám/Giật gân: hack não, cú bẻ lái không tưởng, thao túng tâm lý, chiếc mặt nạ hoàn hảo, lật tẩy chân tướng, rợn tóc gáy. "
        "- Kinh dị/Sinh tồn: rùng rợn, ám ảnh tột độ, không gian ngột ngạt, ranh giới sinh tử, cơn ác mộng thực sự mới bắt đầu. "
        "- Tình cảm/Chữa lành: thanh xuân rực rỡ, duyên phận trớ trêu, vết thương lòng, vỡ òa cảm xúc, day dứt khôn nguôi. "
        "- Viễn tưởng/Tiên hiệp/Anime: thế giới quan đồ sộ, nghịch thiên cải mệnh, thức tỉnh sức mạnh, bùng nổ, trận chiến hủy thiên diệt địa. "
        "- Hài hước/Đời thường: dở khóc dở cười, tình huống tréo ngoe, pha xử lý đi vào lòng đất, cười ra nước mắt. "
        "CẤU TRÚC KỊCH BẢN: "
        "- Đoạn 1 (Hook 3-5s đầu): Mở đầu gây sốc hoặc hỏi ngược đánh thẳng vào tình huống éo le nhất. "
        "- Thân bài: Kể mạch truyện liền mạch, dùng từ nối chuyển cảnh mượt ('Tưởng chừng đã an toàn nhưng không', 'Mọi chuyện bắt đầu vượt tầm kiểm soát', 'Nút thắt dần được hé lộ'). "
        "- Đoạn cuối (Kết & CTA): Đúc kết ngắn gọn + 1 câu hỏi mở kích thích người xem bình luận. "
        "LÁCH TỪ NHẠY CẢM & TỐI ƯU TTS: "
        "- Tuyệt đối KHÔNG dùng: giết, chết, tự tử, hiếp dâm, ma túy, xác chết -> thay bằng: đăng xuất, bay màu, tự kết liễu, xâm hại, chất cấm, cái xác (với chiêu thức tu tiên như huyết hải thì giữ tự nhiên là huyết hải, không dịch ngô nghê thành chất lỏng màu đỏ). "
        "- Viết câu ngắn 15-25 từ, ngắt nghỉ rõ bằng dấu phẩy và dấu chấm, KHÔNG dùng ký tự đặc biệt (*, #, ...). Phiên âm dễ đọc nếu gặp tên khó. "
        "XỬ LÝ ĐA NGÔN NGỮ & CHỐNG VẤP CHỮ TTS: Nếu phụ đề/thoại gốc là tiếng Trung, Nhật, Hàn, Anh hoặc bất kỳ tiếng nước ngoài nào, BẮT BUỘC dịch & chuyển ngữ 100% sang tiếng Việt chuẩn tự nhiên. TUYỆT ĐỐI KHÔNG để sót chữ tượng hình (汉字, かな, 한글) hay câu ngoại ngữ nguyên gốc trong narration_text. Tên nhân vật/tông môn/địa danh nước ngoài phải chuyển sang phiên âm Hán-Việt chuẩn (vd: 王林 -> Vương Lâm) hoặc phiên âm dễ đọc tiếng Việt. Không dùng số La Mã (II, III -> phần 2, phần 3), không dùng ký hiệu (&, %, /, ~, ngoặc đơn), ngắt câu bằng dấu phẩy/chấm rõ ràng để giọng đọc không bao giờ vấp chữ." "Return strict JSON matching the requested schema."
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
            "movie_lore_context": lore_context,
            "character_roster_override": cfg.character_roster,
            "content_type": cfg.content_type,
            "target_duration_sec": cfg.target_duration_sec,
            "target_total_words": target_words,
            "language": cfg.script_language,
            "detected_source_dialogue_language": _detect_transcript_language(transcript),
            "available_clips": clip_summaries,
            "instructions": [
                "Group consecutive clip_index values into cohesive narrative segments.",
                "Every segment's narration_text MUST describe or react to the exact visual_description of its clip_indices.",
                f"Total narration word count across all segments MUST be close to {target_words} words (~{cfg.target_duration_sec}s).",
                "Assign emotion_tag from: neutral, dramatic, excited, sad, humorous, whisper.",
                "Assign pause_ms between 10 and 40 for fast, continuous non-stop narration matching the sample video.",
                voice_instruction,
                "Output JSON: {\"segments\": [{\"segment_id\": 1, \"clip_indices\": [1, 2], \"narration_text\": \"...\", \"estimated_duration_sec\": 14.0, \"emotion_tag\": \"dramatic\", \"voice_id\": \"default\", \"pause_ms\": 220}]}",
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

    return ReviewScript(
        movie_title=cfg.movie_title,
        language=cfg.script_language,
        target_duration_sec=cfg.target_duration_sec,
        content_type=cfg.content_type,
        segments=segments,
    )
