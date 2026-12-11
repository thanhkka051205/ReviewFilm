from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import List

from PIL import Image, ImageDraw, ImageFont

from config import ReviewConfig
from scene_extractor import HighlightClip
from script_generator import ReviewScript, _call_llm_json


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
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


def generate_seo_metadata(
    cfg: ReviewConfig,
    script: ReviewScript,
    out_dir: Path,
) -> Path:
    """Generate catchy YouTube/TikTok titles, SEO description, chapters, and hashtags."""
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_text = " ".join(s.narration_text for s in script.segments[:6])[:1500]
    lang = "Vietnamese" if cfg.script_language == "vi" else cfg.script_language

    system_prompt = (
        f"You are a viral YouTube & TikTok movie review growth strategist writing in {lang}. "
        "Return strict JSON with keys: titles (list of 5 catchy hook titles), "
        "description (string), hashtags (list of strings)."
    )
    user_prompt = json.dumps(
        {
            "movie_title": cfg.movie_title,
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
                f"Review Phim {cfg.movie_title} - Cú Twist Khiến Bạn Không Thể Rời Mắt",
                f"Tóm Tắt Nhanh {cfg.movie_title} Trong {cfg.target_duration_sec // 60} Phút",
            ],
            "description": f"Review chi tiết phim {cfg.movie_title}.",
            "hashtags": ["#reviewphim", "#tomtatphim", "#phimhay"],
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
    chapters_block = "\n".join(chapters[:15])

    txt_content = (
        f"=== TIÊU ĐỀ GỢI Ý (HIGH CTR) ===\n{titles_block}\n\n"
        f"=== MÔ TẢ VIDEO ===\n{data.get('description', '')}\n\n"
        f"=== MỐC THỜI GIAN (CHAPTERS) ===\n{chapters_block}\n\n"
        f"=== HASHTAGS ===\n{hashtags_block}\n"
    )
    meta_txt = out_dir / "metadata.txt"
    meta_txt.write_text(txt_content, encoding="utf-8")
    (out_dir / "metadata.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta_txt


def generate_thumbnail(
    video_path: Path,
    clips: List[HighlightClip],
    movie_title: str,
    out_jpg: Path,
) -> Path:
    """Pick highest-energy climax frame and render a bold YouTube/TikTok thumbnail."""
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
        img = Image.open(raw_frame).convert("RGBA")
        raw_frame.unlink(missing_ok=True)
    else:
        img = Image.new("RGBA", (1280, 720), (15, 23, 42, 255))

    # Dark gradient overlay at bottom
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(400, 720):
        alpha = int(((y - 400) / 320) * 210)
        draw.line([(0, y), (1280, y)], fill=(10, 10, 15, alpha))
    img = Image.alpha_composite(img, overlay).convert("RGB")

    d = ImageDraw.Draw(img)
    badge_font = _load_font(34)
    title_font = _load_font(68)

    # Top-left badge
    d.rounded_rectangle([(44, 40), (340, 100)], radius=12, fill=(220, 38, 38))
    d.text((64, 52), "REVIEW PHIM", font=badge_font, fill=(255, 255, 255))

    # Bottom title with stroke
    title_up = movie_title.upper()[:36]
    d.text(
        (48, 590),
        title_up,
        font=title_font,
        fill=(250, 204, 21),
        stroke_width=4,
        stroke_fill=(0, 0, 0),
    )

    img.save(out_jpg, quality=92)
    return out_jpg
