from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from config import ReviewConfig
from scene_extractor import HighlightClip
from script_generator import ReviewScript, _call_llm_json


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/seguibl.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _load_clean_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Bold clean sans-serif with full Vietnamese diacritics support."""
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/seguisb.ttf",
        "C:/Windows/Fonts/tahomabd.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def generate_seo_metadata(
    cfg: ReviewConfig,
    script: ReviewScript,
    out_dir: Path,
) -> Tuple[Path, Dict]:
    """
    Generate viral high-CTR titles, thumbnail hook lines, SEO description,
    chapters, hashtags, and hidden low-competition niche keywords.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_text = " ".join(s.narration_text for s in script.segments[:8])[:2200]
    lang = "Vietnamese" if cfg.script_language == "vi" else cfg.script_language

    system_prompt = (
        f"You are an elite YouTube & TikTok viral growth strategist writing in {lang}. "
        "Study high-CTR Vietnamese recap channels (e.g. 'ALL IN ONE | Tỷ Phú Xuyên Không Thành Nô Lệ Hầm Mỏ | Tóm Tắt Anime'). "
        "Return strict JSON with keys:\n"
        "- titles: list of 5 ultra-clickable titles using format '[HOOK/FORMAT] | [Câu chuyện gây tò mò nhất] | [Review / Tóm Tắt + Tên]'\n"
        "- thumb_top_line: 2-3 short uppercase words for thumbnail top line (e.g. 'ALL IN ONE', 'FULL TRỌN BỘ', 'CỰC GẮT')\n"
        "- thumb_main_line: 3-5 punchy uppercase words for thumbnail bottom big text (e.g. 'TỶ PHÚ XUYÊN KHÔNG', 'PHẾ VẬT LẬT KÈO')\n"
        "- description: engaging 2-3 sentence video description with CTA\n"
        "- hashtags: list of 8-10 hashtags (starting with #, lowercase no spaces, mixing broad + specific character/title)\n"
        "- niche_tags: list of 14-18 LOW-COMPETITION / HIDDEN long-tail YouTube search keywords (từ khóa ngách ít người biết nhưng có tìm kiếm thật: tên nhân vật + hành động + thể loại + cụm tìm kiếm tự nhiên)\n"
        "- broad_tags: list of 6-8 broad discovery tags"
    )
    user_prompt = json.dumps(
        {
            "movie_title": cfg.movie_title,
            "content_type": cfg.content_type,
            "target_duration_sec": cfg.target_duration_sec,
            "script_excerpt": summary_text,
        },
        ensure_ascii=False,
    )

    try:
        data = _call_llm_json(cfg.llm, system_prompt, user_prompt)
    except Exception:
        data = {
            "titles": [
                f"ALL IN ONE | {cfg.movie_title} - Cú Lật Kèo Không Tưởng | Review Nhanh",
                f"Tóm Tắt {cfg.movie_title} Trong {max(1, cfg.target_duration_sec // 60)} Phút | Cực Cuốn",
            ],
            "thumb_top_line": "ALL IN ONE",
            "thumb_main_line": cfg.movie_title.upper()[:24],
            "description": f"Review chi tiết {cfg.movie_title} với những pha cao trào nghẹt thở nhất.",
            "hashtags": ["#reviewphim", "#tomtatphim", "#phimhay", "#reviewnhanh"],
            "niche_tags": [
                f"tóm tắt {cfg.movie_title.lower()} full",
                f"review {cfg.movie_title.lower()} chi tiết",
                f"giải mã cốt truyện {cfg.movie_title.lower()}",
                "review phim giọng bắc cực cuốn",
            ],
            "broad_tags": ["review phim", "tóm tắt phim", "phim hay mỗi ngày"],
        }

    # Build chapter timestamps from segments
    cursor = cfg.video.intro_duration_sec if cfg.video.intro_title_card else 0.0
    chapters = ["00:00 Mở đầu"]
    for seg in script.segments:
        m = int(cursor // 60)
        s = int(cursor % 60)
        snippet = seg.narration_text[:45].rstrip("., ") + "..."
        chapters.append(f"{m:02d}:{s:02d} {snippet}")
        cursor += float(seg.actual_audio_sec or seg.estimated_duration_sec)

    titles_block = "\n".join(f"{i+1}. {t}" for i, t in enumerate(data.get("titles", [])))
    hashtags_block = " ".join(data.get("hashtags", []))
    niche_tags_block = ", ".join(data.get("niche_tags", []))
    broad_tags_block = ", ".join(data.get("broad_tags", []))
    chapters_block = "\n".join(chapters[:15])

    txt_content = (
        f"=== TIÊU ĐỀ GỢI Ý (HIGH CTR) ===\n{titles_block}\n\n"
        f"=== CHỮ THUMBNAIL ===\nDòng trên: {data.get('thumb_top_line', 'ALL IN ONE')}\nDòng chính: {data.get('thumb_main_line', cfg.movie_title.upper())}\n\n"
        f"=== MÔ TẢ VIDEO ===\n{data.get('description', '')}\n\n"
        f"=== MỐC THỜI GIAN (CHAPTERS) ===\n{chapters_block}\n\n"
        f"=== HASHTAGS ===\n{hashtags_block}\n\n"
        f"=== THẺ TAG NGÁCH ÍT CẠNH TRANH (COPY VÀO YOUTUBE STUDIO) ===\n{niche_tags_block}\n\n"
        f"=== THẺ TAG PHỔ THÔNG ===\n{broad_tags_block}\n"
    )
    meta_txt = out_dir / "metadata.txt"
    meta_txt.write_text(txt_content, encoding="utf-8")
    (out_dir / "metadata.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta_txt, data


def _fit_font_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    start_size: int,
    max_width: int,
    min_size: int = 34,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = start_size
    while size >= min_size:
        f = _load_clean_font(size)
        bbox = draw.textbbox((0, 0), text, font=f, stroke_width=6)
        if (bbox[2] - bbox[0]) <= max_width:
            return f
        size -= 4
    return _load_clean_font(min_size)


def generate_thumbnail(
    video_path: Path,
    clips: List[HighlightClip],
    movie_title: str,
    out_jpg: Path,
    top_line: Optional[str] = None,
    main_line: Optional[str] = None,
) -> Path:
    """
    Pick highest-energy climax frame, boost contrast/vibrance, and render a
    2-tier viral multi-color impact thumbnail (leaving bottom-right clear for duration badge).
    """
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    best_clip = max(clips, key=lambda c: c.score) if clips else None
    ts = (best_clip.start + best_clip.duration * 0.5) if best_clip else 10.0

    raw_frame = out_jpg.with_name("_raw_thumb.jpg")
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{ts:.3f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-vf",
        "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
        "-q:v",
        "2",
        str(raw_frame),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode == 0 and raw_frame.exists():
        img = Image.open(raw_frame).convert("RGB")
        raw_frame.unlink(missing_ok=True)
        # Boost vibrance & contrast for eye-catching YouTube CTR
        img = ImageEnhance.Contrast(img).enhance(1.16)
        img = ImageEnhance.Color(img).enhance(1.24)
        img = ImageEnhance.Sharpness(img).enhance(1.18)
        img = img.convert("RGBA")
    else:
        img = Image.new("RGBA", (1280, 720), (15, 23, 42, 255))

    # Smooth bottom gradient scrim (keeps top face/action bright, makes bottom text pop)
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(overlay)
    for y in range(380, 720):
        alpha = int(((y - 380) / 340) ** 1.25 * 225)
        ov_draw.line([(0, y), (1280, y)], fill=(6, 8, 14, alpha))
    img = Image.alpha_composite(img, overlay).convert("RGB")

    d = ImageDraw.Draw(img)

    # Top-left clean pill badge ("NEW" style)
    badge_font = _load_clean_font(28)
    badge_text = "NEW"
    bb = d.textbbox((0, 0), badge_text, font=badge_font)
    bw, bh = bb[2] - bb[0], bb[3] - bb[1]
    d.rounded_rectangle([(32, 28), (32 + bw + 28, 28 + bh + 20)], radius=12, fill=(255, 255, 255))
    d.text((46, 35), badge_text, font=badge_font, fill=(15, 23, 42))

    # Tier 1: Multi-color bold kicker words at bottom-left (e.g. ALL IN ONE)
    kicker = (top_line or "ALL IN ONE").strip().upper()
    kicker_words = kicker.split()
    kicker_colors = [
        (250, 204, 21),   # Bright Yellow
        (74, 222, 128),   # Neon Green
        (248, 60, 60),    # Vivid Red
        (56, 189, 248),   # Electric Cyan
    ]
    kicker_font = _load_clean_font(54)
    kx = 40
    ky = 505
    for idx, word in enumerate(kicker_words):
        col = kicker_colors[idx % len(kicker_colors)]
        d.text(
            (kx, ky),
            word,
            font=kicker_font,
            fill=col,
            stroke_width=6,
            stroke_fill=(0, 0, 0),
        )
        wb = d.textbbox((0, 0), word + " ", font=kicker_font, stroke_width=6)
        kx += (wb[2] - wb[0]) + 4

    # Tier 2: Giant Neon Magenta/Pink main hook title (safe from bottom-right duration pill)
    main_txt = (main_line or movie_title).strip().upper()[:34]
    main_font = _fit_font_to_width(d, main_txt, start_size=78, max_width=980, min_size=38)
    # Subtle drop shadow + heavy black stroke
    d.text(
        (44, 586),
        main_txt,
        font=main_font,
        fill=(0, 0, 0),
        stroke_width=9,
        stroke_fill=(0, 0, 0),
    )
    d.text(
        (40, 580),
        main_txt,
        font=main_font,
        fill=(244, 63, 210),
        stroke_width=7,
        stroke_fill=(0, 0, 0),
    )

    img.save(out_jpg, quality=94)
    return out_jpg
