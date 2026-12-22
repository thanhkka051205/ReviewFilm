from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from config import LLMConfig, ReviewConfig
from scene_extractor import HighlightClip
from script_generator import ReviewScript, _call_llm_json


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
        if cfg.llm.offline_pipeline:
            raise ValueError("Local metadata template")
        data = _call_llm_json(cfg.llm, system_prompt, user_prompt)
    except Exception as err:
        from studio_quota import QuotaStop,warn
        if isinstance(err,QuotaStop):
            warn("Đã dùng mô tả mẫu do " + str(err))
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

    if cfg.llm.offline_pipeline:
        data.update(titles=[f"Review {cfg.movie_title}", f"{cfg.movie_title} | Tóm tắt diễn biến"],
                    thumb_top_line="REVIEW",thumb_main_line=cfg.movie_title.upper()[:24],
                    description=summary_text, niche_tags=[f"review {cfg.movie_title}",f"tóm tắt {cfg.movie_title}"], broad_tags=["review phim","tóm tắt phim"])

    # Build chapter timestamps from segments
    cursor = cfg.video.intro_duration_sec if cfg.video.intro_title_card else 0.0
    chapters = ["00:00 Mở đầu"]
    for seg in script.segments:
        m = int(cursor // 60)
        s = int(cursor % 60)
        snippet = seg.narration_text[:45].rstrip("., ") + "..."
        chapters.append(f"{m:02d}:{s:02d} {snippet}")
        cursor += float(seg.actual_audio_sec or seg.estimated_duration_sec)

    titles_block = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(data.get("titles", [])))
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
    (out_dir / "metadata.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta_txt, data


def _enhance_frame_with_gemini(
    base_img: Image.Image,
    movie_title: str,
    llm_cfg: Optional[LLMConfig],
) -> Image.Image:
    """
    Send the cleaned (subtitle-cropped) climax frame to Gemini image generation/editing
    to remove any stray text/subtitles and upscale/enhance it into crisp, vivid 4K artwork.
    Falls back gracefully to local enhancement if Gemini image API is unavailable.
    """
    if (
        not llm_cfg
        or llm_cfg.offline_pipeline
        or llm_cfg.billing_mode != "legacy"
        or llm_cfg.provider != "gemini"
        or not llm_cfg.enable_vision
        or os.getenv("REVIEW_AI_THUMBNAIL") != "1"
    ):
        return base_img
    api_key = llm_cfg.api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return base_img

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key, http_options={"timeout": 30000})
        prompt = (
            f"Enhance this video frame for '{movie_title}' into an ultra-sharp, vibrant 4K cinematic YouTube thumbnail artwork. "
            "Completely remove any remaining subtitles, captions, channel logos, or overlaid text from the image. "
            "Dramatically sharpen the main character and action, boost rim lighting, glowing effects, and color contrast "
            "so it looks eye-catching and clickable. Keep the bottom-left area slightly darker and uncluttered for title text. "
            "Do NOT draw any text or letters onto the image."
        )
        buf = io.BytesIO()
        base_img.convert("RGB").save(buf, format="JPEG", quality=92)
        img_bytes = buf.getvalue()

        for model_name in ("gemini-3.5-flash-image", "gemini-3.8-flash-image", "imagen-3.0-generate-002"):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=[
                        types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                    ),
                )
                for cand in getattr(resp, "candidates", []) or []:
                    for part in getattr(cand.content, "parts", []) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            enhanced = Image.open(io.BytesIO(inline.data)).convert("RGB")
                            return enhanced
            except Exception:
                continue
    except Exception:
        pass

    return base_img


def _fit_font_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    start_size: int,
    max_width: int,
    min_size: int = 72,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = start_size
    while size >= min_size:
        f = _load_clean_font(size)
        bbox = draw.textbbox((0, 0), text, font=f, stroke_width=14)
        if (bbox[2] - bbox[0]) <= max_width:
            return f
        size -= 8
    return _load_clean_font(min_size)


def save_thumbnail_preset(
    preset_path: Path,
    black_bars: bool,
    bar_top_text: str,
    bar_bottom_text: str,
    top_line: str,
    main_line: str,
) -> Path:
    preset_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "black_bars": bool(black_bars),
        "bar_top_text": bar_top_text or "Review Phim: {movie_title}",
        "bar_bottom_text": bar_bottom_text or "",
        "top_line": top_line or "ALL IN ONE",
        "main_line": main_line or "{movie_title}",
    }
    preset_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return preset_path


def load_thumbnail_preset(preset_path: Path) -> dict:
    if not preset_path.exists():
        return {}
    try:
        return json.loads(preset_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def generate_thumbnail(
    video_path: Path,
    clips: List[HighlightClip],
    movie_title: str,
    out_jpg: Path,
    top_line: Optional[str] = None,
    main_line: Optional[str] = None,
    crop_bottom_pct: float = 0.16,
    crop_top_pct: float = 0.0,
    llm_cfg: Optional[LLMConfig] = None,
    black_bars: bool = False,
    bar_top_text: Optional[str] = None,
    bar_bottom_text: Optional[str] = None,
    timestamp_sec: Optional[float] = None,
) -> Path:
    """
    Extract climax frame with hardsub/titles cropped out, optionally enhance via Gemini
    into ultra-sharp 4K (3840x2160) artwork, and render 2-tier multi-color impact text
    under YouTube's 2MB upload limit.
    """
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    best_clip = max(clips, key=lambda c: c.score) if clips else None
    ts = (
        float(timestamp_sec)
        if (timestamp_sec is not None and timestamp_sec >= 0)
        else ((best_clip.start + best_clip.duration * 0.5) if best_clip else 10.0)
    )

    # 4K 16:9 canvas (3840x2160)
    tw, th = 3840, 2160
    raw_frame = out_jpg.with_name("_raw_thumb.jpg")

    # Crop out any existing subtitles/titles at bottom & top BEFORE scaling
    c_bot = max(0.0, min(0.30, float(crop_bottom_pct)))
    c_top = max(0.0, min(0.20, float(crop_top_pct)))
    keep_h_expr = f"ih*(1-{c_bot + c_top:.4f})"
    crop_y_expr = f"ih*{c_top:.4f}"
    vf_chain = (
        f"crop=iw:{keep_h_expr}:0:{crop_y_expr},"
        f"scale={tw}:{th}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={tw}:{th},"
        f"unsharp=5:5:1.1:5:5:0.0"
    )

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
        vf_chain,
        "-q:v",
        "1",
        str(raw_frame),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode == 0 and raw_frame.exists():
        img = Image.open(raw_frame).convert("RGB")
        raw_frame.unlink(missing_ok=True)
    else:
        img = Image.new("RGB", (tw, th), (15, 23, 42))

    # Send cleaned frame to Gemini Image API for 4K sharp enhancement & stray text removal
    if llm_cfg is not None:
        enhanced = _enhance_frame_with_gemini(img, movie_title, llm_cfg)
        if enhanced.size != (tw, th):
            enhanced = enhanced.resize((tw, th), Image.Resampling.LANCZOS)
        img = enhanced

    # Vibrant color & sharpness boost
    img = ImageEnhance.Contrast(img).enhance(1.16)
    img = ImageEnhance.Color(img).enhance(1.24)
    img = ImageEnhance.Sharpness(img).enhance(1.25)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=110, threshold=2))
    img = img.convert("RGBA")

    # Smooth bottom dark scrim so 2-tier text pops cleanly
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(overlay)
    scrim_start = int(th * 0.52)
    for y in range(scrim_start, th):
        alpha = int(((y - scrim_start) / (th - scrim_start)) ** 1.25 * 228)
        ov_draw.line([(0, y), (tw, y)], fill=(6, 8, 14, alpha))
    img = Image.alpha_composite(img, overlay).convert("RGB")

    d = ImageDraw.Draw(img)

    # Top-left clean pill badge ("NEW" style scaled for 4K)
    badge_font = _load_clean_font(84)
    badge_text = "NEW"
    bb = d.textbbox((0, 0), badge_text, font=badge_font)
    bw, bh = bb[2] - bb[0], bb[3] - bb[1]
    d.rounded_rectangle([(96, 84), (96 + bw + 84, 84 + bh + 60)], radius=36, fill=(255, 255, 255))
    d.text((138, 105), badge_text, font=badge_font, fill=(15, 23, 42))

    # Tier 1: Multi-color bold kicker words at bottom-left (e.g. ALL IN ONE)
    kicker = (top_line or "ALL IN ONE").strip().upper()
    kicker_words = kicker.split()
    kicker_colors = [
        (250, 204, 21),  # Bright Yellow
        (74, 222, 128),  # Neon Green
        (248, 60, 60),  # Vivid Red
        (56, 189, 248),  # Electric Cyan
    ]
    kicker_font = _load_clean_font(162)
    kx = 120
    ky = 1515
    for idx, word in enumerate(kicker_words):
        col = kicker_colors[idx % len(kicker_colors)]
        d.text(
            (kx, ky),
            word,
            font=kicker_font,
            fill=col,
            stroke_width=18,
            stroke_fill=(0, 0, 0),
        )
        wb = d.textbbox((0, 0), word + " ", font=kicker_font, stroke_width=18)
        kx += (wb[2] - wb[0]) + 12

    # Tier 2: Giant Neon Magenta/Pink main hook title (safe from bottom-right duration pill)
    main_txt = (main_line or movie_title).strip().upper()[:34]
    main_font = _fit_font_to_width(d, main_txt, start_size=234, max_width=2940, min_size=110)
    d.text(
        (132, 1758),
        main_txt,
        font=main_font,
        fill=(0, 0, 0),
        stroke_width=26,
        stroke_fill=(0, 0, 0),
    )
    d.text(
        (120, 1740),
        main_txt,
        font=main_font,
        fill=(244, 63, 210),
        stroke_width=20,
        stroke_fill=(0, 0, 0),
    )

    # v0.3.23: Optional Top/Bottom Black Bars with custom text (auto-swapping {movie_title})
    if black_bars:
        bar_h = 240
        d.rectangle([(0, 0), (tw, bar_h)], fill=(8, 10, 16))
        d.rectangle([(0, th - bar_h), (tw, th)], fill=(8, 10, 16))
        t_txt = (bar_top_text or f"Review Phim: {movie_title}").replace("{movie_title}", movie_title).strip()
        b_txt = (bar_bottom_text or "").replace("{movie_title}", movie_title).strip()
        if t_txt:
            bf_top = _fit_font_to_width(d, t_txt, start_size=108, max_width=tw - 220, min_size=56)
            tb = d.textbbox((0, 0), t_txt, font=bf_top)
            d.text(
                ((tw - (tb[2] - tb[0])) // 2, (bar_h - (tb[3] - tb[1])) // 2 - 8),
                t_txt,
                font=bf_top,
                fill=(250, 204, 21),
            )
        if b_txt:
            bf_bot = _fit_font_to_width(d, b_txt, start_size=96, max_width=tw - 220, min_size=52)
            bb2 = d.textbbox((0, 0), b_txt, font=bf_bot)
            d.text(
                ((tw - (bb2[2] - bb2[0])) // 2, th - bar_h + (bar_h - (bb2[3] - bb2[1])) // 2 - 8),
                b_txt,
                font=bf_bot,
                fill=(255, 255, 255),
            )

    # Save crisp 4K JPEG while keeping file size <= 1.95 MB (YouTube thumbnail limit is 2MB)
    for q in (94, 90, 86, 82, 76):
        img.save(out_jpg, quality=q, optimize=True)
        if out_jpg.stat().st_size <= 1_950_000:
            break

    return out_jpg
