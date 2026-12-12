from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

import gradio as gr
from dotenv import load_dotenv

from config import (
    ClipRuleConfig,
    LLMConfig,
    OmniVoiceConfig,
    ReviewConfig,
    SubtitleConfig,
    VideoOutputConfig,
    VoiceProfile,
)
from metadata_generator import generate_seo_metadata, generate_thumbnail
from scene_extractor import HighlightClip, compute_auto_target_duration, extract_highlights, get_video_duration, validate_clip_rules
from script_generator import ReviewScript, generate_review_script
from subtitle_engine import generate_multilingual_subtitles
from tts_omnivoice import synthesize_script_audio
from video_assembler import assemble_final_video
from vision_analyzer import analyze_clips_with_vision

if Path(".env").exists():
    load_dotenv(".env", override=True)
elif Path(".env.example").exists():
    load_dotenv(".env.example", override=True)

CONTENT_TYPE_CHOICES = [
    ("Review / Tóm tắt Phim", "movie_review"),
    ("Review Sản phẩm / Công nghệ / Thời trang", "product_review"),
    ("Bình luận / Highlight Thể thao", "sports_highlight"),
    ("Review / Kể chuyện Game", "gaming_recap"),
    ("Vlog / Tài liệu / Khám phá", "vlog_documentary"),
]


def estimate_eta_html(
    duration_mode: str,
    coverage_pct: int,
    duration_min: float,
    ken_burns: bool,
    xfade_sec: float,
    enable_vision: bool,
    ov_mode: str,
) -> str:
    """Compute realistic completion time estimate in minutes."""
    is_auto = str(duration_mode).startswith("🤖")
    dur = float(duration_min if duration_min is not None else 6.0)
    vision_min = 0.5 if enable_vision else 0.1
    tts_gpu_min = dur * 0.08
    tts_cpu_min = 0.15 if ov_mode == "edge_tts" else dur * 0.45
    render_mult = 1.0 + (0.65 if ken_burns else 0.0) + (0.25 if float(xfade_sec or 0.0) > 0 else 0.0)
    render_min = dur * 0.25 * render_mult

    gpu_low = round(0.7 + vision_min + tts_gpu_min + render_min * 0.85, 1)
    gpu_high = round(1.1 + vision_min + tts_gpu_min + render_min * 1.25, 1)
    cpu_low = round(0.9 + vision_min + tts_cpu_min * 0.8 + render_min, 1)
    cpu_high = round(1.3 + vision_min + tts_cpu_min * 1.2 + render_min * 1.35, 1)

    mode_note = "API Server" if ov_mode == "api" else "GPU NVIDIA (CUDA)"
    label = f"Tự động giữ {int(coverage_pct or 65)}% video" if is_auto else f"{dur:.1f} phút"
    return (
        f"<div class='eta-card'>"
        f"<span>⏱️ <b>Ước tính ({label}):</b></span> "
        f"<span class='eta-gpu'>~{gpu_low}–{gpu_high} phút ({mode_note})</span> "
        f"<span class='eta-sep'>|</span> "
        f"<span class='eta-cpu'>~{cpu_low}–{cpu_high} phút (CPU tối ưu 3x)</span>"
        f"</div>"
    )


def _spinner_html(text: str, done: bool = False) -> str:
    if done:
        return f"<div class='status-pill status-done'>✅ {text}</div>"
    return (
        f"<div class='status-pill status-busy'>"
        f"<span class='spin-ring'></span>"
        f"<span>{text}</span>"
        f"</div>"
    )


def _resolve_video_path(uploaded_video: Optional[str], local_path: str) -> Path:
    if local_path and local_path.strip():
        p = Path(local_path.strip().strip('"'))
        if p.exists():
            return p
    if uploaded_video:
        p = Path(uploaded_video)
        if p.exists():
            return p
    raise FileNotFoundError("Vui lòng chọn file video hoặc nhập đúng đường dẫn video trên máy.")


def _build_config(
    video_path: Path, source_srt_file: Optional[str], movie_title: str, content_type: str, duration_mode: str, coverage_pct: int, duration_min: float, aspect_ratio: str,
    max_clip_sec: float, min_gap_sec: float, anti_cid: bool, mirror_flip: bool, color_grade_anti_cid: bool, ken_burns: bool,
    speed_factor: float, pitch_shift: float, xfade_sec: float,
    crop_remove_hardsub: bool, crop_bottom_pct: int, crop_top_pct: int, blur_hardsub: bool, delogo_rect: str,
    intro_card: bool, outro_card: bool, outro_cta_text: str,
    enable_vision: bool, llm_provider: str, llm_model: str, llm_api_key: str, llm_base_url: str,
    primary_lang: str, extra_langs: list[str], burn_in: bool, bilingual: bool,
    ov_mode: str, edge_voice_choice: str, ov_api_url: str, ref_audio: Optional[str], ref_text: str,
    ref_audio_2: Optional[str], ref_text_2: str, multi_voice: bool,
    instruct: str, voice_speed: float, clone_steps: int, pause_ms: int, preprocess_ref: bool,
    bgm_file: Optional[str], orig_vol: float, bgm_vol: float,
    output_dir: str,
) -> ReviewConfig:
    width, height = (1080, 1920) if aspect_ratio.startswith("9:16") else (1920, 1080)
    primary_ref = ref_audio if ref_audio else (os.getenv("OMNIVOICE_REF_AUDIO") or None)
    primary_text = (ref_text or "").strip() or None

    voices = {
        "default": VoiceProfile(
            voice_id="default",
            ref_audio=primary_ref,
            ref_text=primary_text,
            prompt_cache=os.getenv("OMNIVOICE_PROMPT_CACHE") or None,
            instruct=(instruct or "").strip() or "male, low pitch, young adult",
            speed=float(voice_speed),
        )
    }
    if ref_audio_2:
        voices["mc_2"] = VoiceProfile(
            voice_id="mc_2",
            ref_audio=ref_audio_2,
            ref_text=(ref_text_2 or "").strip() or None,
            speed=float(voice_speed),
        )

    return ReviewConfig(
        input_video=video_path,
        output_dir=Path((output_dir or "").strip() or "output_review"),
        movie_title=(movie_title or "").strip() or "Review Video",
        content_type=content_type,  # type: ignore[arg-type]
        multi_voice_dialogue=bool(multi_voice and ref_audio_2),
        duration_mode="auto" if str(duration_mode).startswith("🤖") else "manual",
        target_coverage_pct=int(coverage_pct),
        target_duration_sec=int(
            compute_auto_target_duration(get_video_duration(video_path), int(coverage_pct))
            if str(duration_mode).startswith("🤖")
            else duration_min * 60
        ),
        script_language=primary_lang,
        source_srt=Path(source_srt_file) if source_srt_file else None,
        clips=ClipRuleConfig(
            max_clip_sec=min(float(max_clip_sec), 14.0),
            min_gap_sec=max(float(min_gap_sec), 8.0),
        ),
        omnivoice=OmniVoiceConfig(
            mode=ov_mode,  # type: ignore[arg-type]
            edge_voice=edge_voice_choice,
            api_url=(ov_api_url or "").strip() or "http://localhost:8000",
            ref_audio=primary_ref,
            ref_text=primary_text,
            instruct=(instruct or "").strip() or None,
            speed=float(voice_speed),
            num_step=int(clone_steps),
            sentence_pause_ms=int(pause_ms),
            preprocess_ref_audio=bool(preprocess_ref),
            voices=voices,
        ),
        llm=LLMConfig(
            provider=llm_provider,  # type: ignore[arg-type]
            model=(llm_model or "").strip() or "gpt-4o-mini",
            api_key=(llm_api_key or "").strip() or os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY"),
            base_url=(llm_base_url or "").strip() or None,
            enable_vision=enable_vision,
        ),
        subtitles=SubtitleConfig(
            primary_lang=primary_lang,
            extra_langs=[l for l in extra_langs if l != primary_lang],
            burn_in=burn_in,
            bilingual_burn_in=bilingual,
        ),
        video=VideoOutputConfig(
            width=width,
            height=height,
            bgm_path=bgm_file if bgm_file else None,
            orig_audio_volume=float(orig_vol),
            bgm_volume=float(bgm_vol),
            crop_remove_hardsub=bool(crop_remove_hardsub),
            crop_bottom_pct=float(crop_bottom_pct or 0) / 100.0,
            crop_top_pct=float(crop_top_pct or 0) / 100.0,
            blur_hardsub=bool(blur_hardsub),
            delogo_rect=(delogo_rect or "").strip() or None,
            anti_cid_slight_crop=bool(anti_cid),
            mirror_flip=bool(mirror_flip),
            color_grade_anti_cid=bool(color_grade_anti_cid),
            ken_burns=bool(ken_burns),
            speed_factor=float(speed_factor),
            audio_pitch_shift=float(pitch_shift),
            xfade_sec=float(xfade_sec),
            intro_title_card=intro_card,
            outro_cta_card=outro_card,
            outro_cta_text=(outro_cta_text or "").strip() or "Đừng quên LIKE, SHARE & SUBSCRIBE!",
        ),
    )


def step_generate_script(*args, progress=gr.Progress()):
    (
        uploaded_video, local_path, source_srt_file, movie_title, content_type, duration_mode, coverage_pct, duration_min, aspect_ratio,
        max_clip_sec, min_gap_sec, anti_cid, mirror_flip, color_grade_anti_cid, ken_burns, speed_factor, pitch_shift, xfade_sec,
        crop_remove_hardsub, crop_bottom_pct, crop_top_pct, blur_hardsub, delogo_rect, intro_card, outro_card, outro_cta_text,
        enable_vision, llm_provider, llm_model, llm_api_key, llm_base_url,
        primary_lang, extra_langs, burn_in, bilingual,
        ov_mode, edge_voice_choice, ov_api_url, ref_audio, ref_text, ref_audio_2, ref_text_2, multi_voice,
        instruct, voice_speed, clone_steps, pause_ms, preprocess_ref,
        bgm_file, orig_vol, bgm_vol, output_dir,
    ) = args

    video_path = _resolve_video_path(uploaded_video, local_path)
    cfg = _build_config(
        video_path, source_srt_file, movie_title, content_type, duration_mode, coverage_pct, duration_min, aspect_ratio,
        max_clip_sec, min_gap_sec, anti_cid, mirror_flip, color_grade_anti_cid, ken_burns, speed_factor, pitch_shift, xfade_sec,
        crop_remove_hardsub, crop_bottom_pct, crop_top_pct, blur_hardsub, delogo_rect, intro_card, outro_card, outro_cta_text,
        enable_vision, llm_provider, llm_model, llm_api_key, llm_base_url,
        primary_lang, extra_langs, burn_in, bilingual,
        ov_mode, edge_voice_choice, ov_api_url, ref_audio, ref_text, ref_audio_2, ref_text_2, multi_voice,
        instruct, voice_speed, clone_steps, pause_ms, preprocess_ref,
        bgm_file, orig_vol, bgm_vol, output_dir,
    )
    cfg.output_dir.mkdir(parents=True, exist_ok=True)

    progress(0.15, desc="1/6 Đang phân tích cảnh highlight (≤14s, ≥8s)...")
    clips = extract_highlights(cfg.input_video, cfg.target_duration_sec, cfg.clips)
    (cfg.output_dir / "clips.json").write_text(
        json.dumps([c.to_dict() for c in clips], ensure_ascii=False, indent=2), encoding="utf-8"
    )

    visual_desc = {}
    if cfg.llm.enable_vision:
        progress(0.45, desc="2/6 Vision AI đang đọc hình ảnh từng cảnh...")
        visual_desc = analyze_clips_with_vision(
            cfg.input_video, clips, cfg.llm, cfg.output_dir / "keyframes", cfg.script_language
        )

    progress(0.75, desc=f"3/6 Đang viết kịch bản {cfg.content_type} chuẩn Reviewer...")
    script = generate_review_script(cfg, clips, visual_descriptions=visual_desc)
    script_json_str = json.dumps(script.to_dict(), ensure_ascii=False, indent=2)
    (cfg.output_dir / "script.json").write_text(script_json_str, encoding="utf-8")

    clip_rows = [
        [c.index, round(c.start, 2), round(c.end, 2), round(c.duration, 2), round(c.score, 2), visual_desc.get(c.index, c.reason)]
        for c in clips
    ]
    dur_str = f"{cfg.target_duration_sec // 60}p{cfg.target_duration_sec % 60:02d}s"
    msg = f"Đã trích xuất {len(clips)} cảnh (giữ cao trào, mục tiêu {dur_str}) & tạo {len(script.segments)} đoạn kịch bản ({cfg.content_type})."
    return _spinner_html(msg, done=True), clip_rows, script_json_str


def step_render_from_script(script_json_str, *args, progress=gr.Progress()):
    (
        uploaded_video, local_path, source_srt_file, movie_title, content_type, duration_mode, coverage_pct, duration_min, aspect_ratio,
        max_clip_sec, min_gap_sec, anti_cid, mirror_flip, color_grade_anti_cid, ken_burns, speed_factor, pitch_shift, xfade_sec,
        crop_remove_hardsub, crop_bottom_pct, crop_top_pct, blur_hardsub, delogo_rect, intro_card, outro_card, outro_cta_text,
        enable_vision, llm_provider, llm_model, llm_api_key, llm_base_url,
        primary_lang, extra_langs, burn_in, bilingual,
        ov_mode, edge_voice_choice, ov_api_url, ref_audio, ref_text, ref_audio_2, ref_text_2, multi_voice,
        instruct, voice_speed, clone_steps, pause_ms, preprocess_ref,
        bgm_file, orig_vol, bgm_vol, output_dir,
    ) = args

    video_path = _resolve_video_path(uploaded_video, local_path)
    cfg = _build_config(
        video_path, source_srt_file, movie_title, content_type, duration_mode, coverage_pct, duration_min, aspect_ratio,
        max_clip_sec, min_gap_sec, anti_cid, mirror_flip, color_grade_anti_cid, ken_burns, speed_factor, pitch_shift, xfade_sec,
        crop_remove_hardsub, crop_bottom_pct, crop_top_pct, blur_hardsub, delogo_rect, intro_card, outro_card, outro_cta_text,
        enable_vision, llm_provider, llm_model, llm_api_key, llm_base_url,
        primary_lang, extra_langs, burn_in, bilingual,
        ov_mode, edge_voice_choice, ov_api_url, ref_audio, ref_text, ref_audio_2, ref_text_2, multi_voice,
        instruct, voice_speed, clone_steps, pause_ms, preprocess_ref,
        bgm_file, orig_vol, bgm_vol, output_dir,
    )
    clips_json_path = cfg.output_dir / "clips.json"
    raw_clips = json.loads(clips_json_path.read_text(encoding="utf-8"))
    clips = [
        HighlightClip(
            index=c["index"], start=c["start"], end=c["end"],
            score=c["score"], reason=c.get("reason", "highlight"),
        )
        for c in raw_clips
    ]
    validate_clip_rules(clips, max_clip_sec=14.0, min_gap_sec=8.0)

    script = ReviewScript.from_dict(json.loads(script_json_str))

    def _on_tts_progress(idx: int, total: int, voice_id: str) -> None:
        frac = 0.22 + 0.36 * (idx / max(1, total))
        progress(frac, desc=f"4/6 OmniVoice ({voice_id}): đang đọc đoạn {idx}/{total}...")

    progress(0.22, desc="4/6 Đang khởi động OmniVoice & đọc từng đoạn...")
    script = synthesize_script_audio(
        script, cfg.omnivoice, cfg.output_dir / "audio", progress_callback=_on_tts_progress
    )

    progress(0.55, desc="5/6 Đang đồng bộ phụ đề đa ngôn ngữ từng câu...")
    sub_paths = generate_multilingual_subtitles(
        script, cfg.subtitles, cfg.llm, cfg.output_dir / "subtitles",
        width=cfg.video.width, height=cfg.video.height,
        time_offset_sec=cfg.video.intro_duration_sec if cfg.video.intro_title_card else 0.0,
    )

    progress(0.75, desc="6/6 Đang dựng video hoàn chỉnh bằng FFmpeg...")
    final_mp4 = cfg.output_dir / f"{cfg.movie_title.replace(' ', '_')}_review.mp4"
    assemble_final_video(
        cfg, clips, script, sub_paths, work_dir=cfg.output_dir / "tmp_ffmpeg", output_mp4=final_mp4
    )

    progress(0.92, desc="Đang tạo Metadata SEO & Thumbnail...")
    meta_txt = generate_seo_metadata(cfg, script, cfg.output_dir)
    thumb_jpg = generate_thumbnail(cfg.input_video, clips, cfg.movie_title, cfg.output_dir / "thumbnail.jpg")

    out_files = [str(p) for k, p in sub_paths.items() if not k.startswith("_") and p.exists()]
    out_files.append(str(meta_txt))
    return _spinner_html(f"Hoàn tất! Video đã lưu tại: {final_mp4}", done=True), str(final_mp4), str(thumb_jpg), out_files


def run_all_in_one(*args, progress=gr.Progress()):
    _, clip_rows, script_json_str = step_generate_script(*args, progress=progress)
    status_html, final_mp4, thumb_jpg, out_files = step_render_from_script(script_json_str, *args, progress=progress)
    return status_html, clip_rows, script_json_str, final_mp4, thumb_jpg, out_files


CUSTOM_CSS = """
:root, .dark, body, .gradio-container {
  --studio-bg: #090d16;
  --studio-card: #121928;
  --studio-input: #0c1220;
  --studio-border: #223047;
  --studio-accent: #f59e0b;
  --studio-sky: #38bdf8;

  --background-fill-primary: #0f1624 !important;
  --background-fill-secondary: #121928 !important;
  --block-background-fill: #121928 !important;
  --block-border-color: #223047 !important;
  --block-label-background-fill: #182235 !important;
  --block-label-border-color: #2a3a54 !important;
  --block-label-text-color: #cbd5e1 !important;
  --block-title-text-color: #f8fafc !important;
  --panel-background-fill: #121928 !important;
  --panel-border-color: #223047 !important;
  --input-background-fill: #0c1220 !important;
  --input-background-fill-focus: #0f172a !important;
  --input-border-color: #2b3b55 !important;
  --input-border-color-focus: #f59e0b !important;
  --body-text-color: #f1f5f9 !important;
  --body-text-color-subdued: #94a3b8 !important;
  --color-accent: #f59e0b !important;
  --color-accent-soft: rgba(245, 158, 11, 0.16) !important;
  --border-color-primary: #223047 !important;
  --button-secondary-background-fill: #1a2436 !important;
  --button-secondary-background-fill-hover: #24324a !important;
  --button-secondary-border-color: #334155 !important;
  --button-secondary-text-color: #f1f5f9 !important;
  --checkbox-background-color: #0c1220 !important;
  --checkbox-border-color: #475569 !important;
  --table-odd-background-fill: #0f1624 !important;
  --table-even-background-fill: #141d2e !important;
  --table-border-color: #223047 !important;
}

body, .gradio-container {
  background: radial-gradient(circle at top left, #131d33 0%, #090d16 55%, #070a12 100%) !important;
  color: #f1f5f9 !important;
  font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif !important;
  animation: fadeIn 0.35s ease-out;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}
@keyframes pulseAmber {
  0%, 100% { box-shadow: 0 4px 14px rgba(245, 158, 11, 0.3); }
  50% { box-shadow: 0 4px 22px rgba(245, 158, 11, 0.55); }
}
@keyframes shimmerMove {
  0% { background-position: -200% 0; }
  100% { background-position: 200% 0; }
}

/* Fix Gradio 6 Dropdown Popup & Inputs (no white-on-white!) */
ul.options, .options, [role="listbox"], .gradio-dropdown ul.options {
  background: #131c2e !important;
  border: 1px solid #334155 !important;
  border-radius: 10px !important;
  box-shadow: 0 16px 36px rgba(0, 0, 0, 0.72) !important;
  padding: 4px !important;
}
ul.options li.item, .options .item, [role="option"] {
  background: transparent !important;
  color: #e2e8f0 !important;
  border-radius: 6px !important;
  padding: 9px 12px !important;
  font-size: 13.5px !important;
}
ul.options li.item:hover,
ul.options li.item.active,
.options .item:hover,
[role="option"]:hover,
[role="option"][aria-selected="true"] {
  background: rgba(245, 158, 11, 0.18) !important;
  color: #fbbf24 !important;
}
input, textarea, select, .wrap-inner, .secondary-wrap {
  background-color: #0c1220 !important;
  color: #f1f5f9 !important;
  border-color: #2b3b55 !important;
}
input::placeholder, textarea::placeholder {
  color: #64748b !important;
}

/* File Upload Dropzone & Cards */
.block, .form, .accordion {
  background: rgba(18, 25, 40, 0.88) !important;
  border: 1px solid #223047 !important;
  border-radius: 12px !important;
}
.upload-container, [data-testid="file"] .wrap {
  background: #0c1220 !important;
  border: 1.5px dashed #334155 !important;
  border-radius: 10px !important;
  color: #cbd5e1 !important;
}
.upload-container:hover, [data-testid="file"] .wrap:hover {
  border-color: #f59e0b !important;
}

/* Hero Banner */
.hero-header {
  background: linear-gradient(135deg, rgba(24, 34, 56, 0.95), rgba(13, 19, 33, 0.98));
  border: 1px solid #283852;
  border-left: 4px solid #f59e0b;
  border-radius: 14px;
  padding: 16px 20px;
  margin-bottom: 10px;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
}
.hero-title {
  font-size: 22px;
  font-weight: 800;
  color: #f8fafc;
  letter-spacing: -0.02em;
  margin-bottom: 6px;
}
.hero-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.hero-badge {
  background: rgba(56, 189, 248, 0.1);
  border: 1px solid rgba(56, 189, 248, 0.25);
  color: #7dd3fc;
  font-size: 12px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 999px;
}
.hero-badge.amber {
  background: rgba(245, 158, 11, 0.12);
  border-color: rgba(245, 158, 11, 0.35);
  color: #fbbf24;
}

.spin-ring {
  display: inline-block;
  width: 16px;
  height: 16px;
  border: 2.5px solid rgba(56, 189, 248, 0.25);
  border-top-color: #38bdf8;
  border-radius: 50%;
  animation: spin 0.75s linear infinite;
  vertical-align: middle;
  margin-right: 8px;
}
.eta-card {
  background: linear-gradient(135deg, rgba(24, 34, 56, 0.92), rgba(15, 23, 42, 0.96));
  border: 1px solid #2c3d59;
  border-radius: 12px;
  padding: 11px 16px;
  font-size: 13px;
  color: #e2e8f0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.eta-gpu { color: #34d399; font-weight: 600; }
.eta-cpu { color: #fbbf24; font-weight: 600; }
.eta-sep { color: #64748b; }
.status-pill {
  padding: 11px 15px;
  border-radius: 10px;
  font-size: 13.5px;
  font-weight: 500;
  display: flex;
  align-items: center;
}
.status-busy {
  background: rgba(56, 189, 248, 0.12);
  border: 1px solid rgba(56, 189, 248, 0.4);
  color: #7dd3fc;
}
.status-done {
  background: rgba(16, 185, 129, 0.14);
  border: 1px solid rgba(16, 185, 129, 0.4);
  color: #6ee7b7;
}

button.primary {
  background: linear-gradient(135deg, #f59e0b, #ea580c) !important;
  border: none !important;
  color: #ffffff !important;
  font-weight: 700 !important;
  min-height: 46px !important;
  border-radius: 10px !important;
  animation: pulseAmber 2.8s infinite;
  transition: transform 0.15s ease, filter 0.15s ease !important;
}
button.primary:hover { transform: translateY(-1px); filter: brightness(1.06); }
button.secondary {
  background: #1a2436 !important;
  border: 1px solid #334155 !important;
  color: #e2e8f0 !important;
  min-height: 46px !important;
  border-radius: 10px !important;
  font-weight: 600 !important;
}
button.secondary:hover {
  background: #24324a !important;
  border-color: #475569 !important;
}

.progress-bar-wrap .progress-bar {
  background: linear-gradient(90deg, #f59e0b, #38bdf8, #818cf8, #f59e0b) !important;
  background-size: 200% 100% !important;
  animation: shimmerMove 1.4s linear infinite !important;
}
.generating {
  border-color: #f59e0b !important;
  box-shadow: 0 0 18px rgba(245, 158, 11, 0.25) !important;
}

/* Mobile Responsive Adjustments */
@media (max-width: 768px) {
  .gradio-container { padding: 8px !important; }
  .hero-header { padding: 12px 14px; }
  .hero-title { font-size: 18px; }
  .gr-row { flex-direction: column !important; gap: 10px !important; }
  button.primary, button.secondary { width: 100% !important; font-size: 14px !important; }
  .eta-card { font-size: 12px; padding: 9px 12px; }
}
"""

STUDIO_THEME = gr.themes.Default(
    primary_hue="amber",
    secondary_hue="sky",
    neutral_hue="slate",
).set(
    body_background_fill="#090d16",
    body_background_fill_dark="#090d16",
    background_fill_primary="#0f1624",
    background_fill_primary_dark="#0f1624",
    background_fill_secondary="#121928",
    background_fill_secondary_dark="#121928",
    block_background_fill="#121928",
    block_background_fill_dark="#121928",
    block_border_color="#223047",
    block_border_color_dark="#223047",
    input_background_fill="#0c1220",
    input_background_fill_dark="#0c1220",
    input_border_color="#2b3b55",
    input_border_color_dark="#2b3b55",
    body_text_color="#f1f5f9",
    body_text_color_dark="#f1f5f9",
    block_label_text_color="#cbd5e1",
    block_label_text_color_dark="#cbd5e1",
    block_title_text_color="#f8fafc",
    block_title_text_color_dark="#f8fafc",
    button_secondary_background_fill="#1a2436",
    button_secondary_background_fill_dark="#1a2436",
    button_secondary_text_color="#f1f5f9",
    button_secondary_text_color_dark="#f1f5f9",
)

with gr.Blocks(title="Auto Review Studio Pro") as demo:
    gr.HTML(
        """
        <div class="hero-header">
          <div class="hero-title">🎬 Auto Review Studio Pro</div>
          <div class="hero-badges">
            <span class="hero-badge amber">✂️ Cắt cảnh ≤14s &amp; ≥8s</span>
            <span class="hero-badge">🎭 5 Thể loại chuẩn 2026</span>
            <span class="hero-badge">🎙️ OmniVoice Clone 80–100%</span>
            <span class="hero-badge">⏱️ Khớp từng câu sub &amp; khung hình</span>
            <span class="hero-badge">📱 PC &amp; Điện thoại</span>
          </div>
        </div>
        """
    )

    eta_banner = gr.HTML(
        value=estimate_eta_html("🤖 Tự động (giữ 60–70% nội dung & cao trào)", 65, 6.0, False, 0.35, True, os.getenv("OMNIVOICE_MODE", "local"))
    )

    with gr.Row():
        with gr.Column(scale=1):
            local_path = gr.Textbox(label="Đường dẫn video trên máy (khuyên dùng cho mọi định dạng)", placeholder=r"D:\Movies\Inception.mp4")
            uploaded_video = gr.File(label="Hoặc chọn / kéo thả video bất kỳ (.mp4, .mkv, .avi, .mov)", file_types=["video"])
            source_srt_file = gr.File(label="File phụ đề .srt gốc có sẵn (tùy chọn — bỏ qua Whisper để chạy nhanh hơn)", file_types=[".srt"])
            with gr.Row():
                movie_title = gr.Textbox(label="Tiêu đề / Tên chủ đề", value="Phim Review")
                content_type = gr.Dropdown(choices=CONTENT_TYPE_CHOICES, value="movie_review", label="Thể loại nội dung")
            duration_mode = gr.Radio(
                ["🤖 Tự động (giữ 60–70% nội dung & cao trào)", "🎚️ Tùy chỉnh phút"],
                value="🤖 Tự động (giữ 60–70% nội dung & cao trào)",
                label="Chế độ thời lượng review",
            )
            with gr.Row():
                coverage_pct = gr.Slider(5, 90, value=65, step=5, label="Tỷ lệ giữ nội dung (%) — Tự động", visible=True)
                duration_min = gr.Slider(1, 15, value=6, step=0.5, label="Thời lượng thủ công (phút)", visible=False)
                aspect_ratio = gr.Dropdown(["16:9 Ngang (YouTube 1080p)", "9:16 Dọc (TikTok / Shorts)"], value="16:9 Ngang (YouTube 1080p)", label="Khung hình")
            output_dir = gr.Textbox(label="Thư mục xuất", value="output_review")

            with gr.Accordion("🛡️ Lách Bản Quyền YouTube / TikTok & Crop Mất Sub Gốc", open=True):
                with gr.Row():
                    max_clip_sec = gr.Slider(4, 14, value=14, step=0.5, label="Tối đa/cảnh (≤14s)")
                    min_gap_sec = gr.Slider(8, 20, value=8, step=0.5, label="Cách nhau (≥8s)")
                with gr.Row():
                    crop_remove_hardsub = gr.Checkbox(label="✂️ Crop bỏ sạch Sub cứng gốc (không viền đen)", value=True)
                    anti_cid = gr.Checkbox(label="Zoom/Crop 5% viền lách Content ID", value=True)
                with gr.Row() as crop_pct_row:
                    crop_bottom_pct = gr.Slider(0, 30, value=14, step=1, label="Cắt đáy bỏ Hardsub (%)")
                    crop_top_pct = gr.Slider(0, 20, value=0, step=1, label="Cắt mép trên bỏ tiêu đề/logo (%)")
                with gr.Row():
                    color_grade_anti_cid = gr.Checkbox(label="🎨 Chỉnh màu & độ nét nhẹ (đổi hash khung hình)", value=True)
                    mirror_flip = gr.Checkbox(label="🪞 Lật gương ngang (hflip lách bản quyền)", value=False)
                    ken_burns = gr.Checkbox(label="🎥 Ken Burns (Zoom/Pan nhẹ)", value=False)
                with gr.Row():
                    speed_factor = gr.Slider(0.95, 1.15, value=1.03, step=0.01, label="Tốc độ hình (1.03x)")
                    pitch_shift = gr.Slider(0.92, 1.08, value=1.02, step=0.01, label="Biến tấu pitch nền")
                    xfade_sec = gr.Slider(0.0, 0.8, value=0.20, step=0.05, label="Chuyển cảnh xfade (s)")
                with gr.Row():
                    blur_hardsub = gr.Checkbox(label="Làm mờ thêm dải đáy (boxblur)", value=False)
                    delogo_rect = gr.Textbox(label="Xóa logo góc (x=..:y=..:w=..:h=..)", placeholder="x=20:y=20:w=160:h=60")
                with gr.Row():
                    intro_card = gr.Checkbox(label="Chèn Intro Title Card (3s)", value=True)
                    outro_card = gr.Checkbox(label="Chèn Outro CTA (4s)", value=True)
                outro_cta_text = gr.Textbox(label="Nội dung Outro CTA", value="Đừng quên LIKE, SHARE & SUBSCRIBE để đón xem video mới nhất!", visible=True)

            with gr.Accordion("Vision AI, Kịch Bản & Phụ Đề", open=True):
                enable_vision = gr.Checkbox(label="Bật Vision AI đọc hình ảnh từng cảnh", value=True)
                with gr.Row():
                    llm_provider = gr.Dropdown(["openai", "gemini", "openai_compatible"], value=os.getenv("LLM_PROVIDER", "openai"), label="AI Provider")
                    llm_model = gr.Textbox(label="Model", value=os.getenv("LLM_MODEL", "gpt-4o-mini"))
                llm_api_key = gr.Textbox(label="API Key (tự đọc từ .env nếu để trống)", type="password", value=os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY") or "")
                llm_base_url = gr.Textbox(label="Base URL (tuỳ chọn)", value=os.getenv("LLM_BASE_URL") or "")
                with gr.Row():
                    primary_lang = gr.Dropdown(["vi", "en", "zh", "ja", "ko"], value="vi", label="Ngôn ngữ chính")
                    extra_langs = gr.CheckboxGroup(["vi", "en", "zh", "ja", "ko"], value=["vi", "en"], label="Phụ đề đa ngôn ngữ")
                with gr.Row():
                    burn_in = gr.Checkbox(label="Gắn cứng phụ đề", value=True)
                    bilingual = gr.Checkbox(label="Phụ đề song ngữ", value=False)

            with gr.Accordion("🎙️ Giọng Đọc Review (Edge-TTS Miền Bắc / OmniVoice Clone)", open=True):
                with gr.Row():
                    ov_mode = gr.Radio(
                        [
                            ("🎙️ Edge-TTS Giọng Bắc (Chuẩn & Siêu nhanh 5s)", "edge_tts"),
                            ("🧬 OmniVoice Clone (80–100% theo file mẫu)", "local"),
                            ("🌐 API Server (port 8000)", "api"),
                        ],
                        value=os.getenv("OMNIVOICE_MODE", "edge_tts"),
                        label="Chế độ Giọng Đọc",
                    )
                    voice_speed = gr.Slider(0.7, 1.5, value=1.08, step=0.02, label="Tốc độ đọc")
                edge_voice_choice = gr.Dropdown(
                    [("Nam Miền Bắc — Chuẩn Reviewer (NamMinh)", "vi-VN-NamMinhNeural"), ("Nữ Miền Bắc — Tự nhiên (HoaiMy)", "vi-VN-HoaiMyNeural")],
                    value="vi-VN-NamMinhNeural",
                    label="Chọn giọng Edge-TTS",
                    visible=(os.getenv("OMNIVOICE_MODE", "edge_tts") == "edge_tts"),
                )
                pause_ms = gr.Slider(0, 600, value=80, step=20, label="Ngắt nhịp giữa câu (ms)")
                with gr.Group(visible=(os.getenv("OMNIVOICE_MODE", "edge_tts") != "edge_tts")) as clone_group:
                    with gr.Row():
                        clone_steps = gr.Slider(16, 56, value=32, step=4, label="Độ chi tiết Clone (num_step)")
                        preprocess_ref = gr.Checkbox(label="Tự lọc nhiễu & cắt chuẩn 9.5s giọng mẫu", value=True)
                    ov_api_url = gr.Textbox(label="API URL", value=os.getenv("OMNIVOICE_API_URL", "http://localhost:8000"), visible=(os.getenv("OMNIVOICE_MODE", "edge_tts") == "api"))
                    ref_audio = gr.Audio(label="Giọng Clone chính (WAV/MP3 3–10s)", type="filepath")
                    ref_text = gr.Textbox(label="Transcript giọng chính", value=os.getenv("OMNIVOICE_REF_TEXT") or "")
                    instruct = gr.Textbox(label="Voice Design (nếu không upload giọng mẫu)", value=os.getenv("OMNIVOICE_INSTRUCT", "male, low pitch, young adult"))
                multi_voice = gr.Checkbox(label="Bật Đa Giọng (2 MC tung hứng / chuyển giọng theo đoạn)", value=False)
                with gr.Group(visible=False) as mc2_group:
                    ref_audio_2 = gr.Audio(label="Giọng Clone phụ #2 (mc_2)", type="filepath")
                    ref_text_2 = gr.Textbox(label="Transcript giọng phụ #2", value="")
                bgm_file = gr.Audio(label="Nhạc nền BGM", type="filepath")
                with gr.Row():
                    orig_vol = gr.Slider(0.0, 0.5, value=0.04, step=0.02, label="Âm lượng gốc")
                    bgm_vol = gr.Slider(0.0, 0.5, value=0.10, step=0.02, label="Âm lượng BGM")

        with gr.Column(scale=1):
            with gr.Row():
                btn_all = gr.Button("🚀 Chạy Tự Động Tất Cả", variant="primary")
                btn_script = gr.Button("📝 1. Phân Tích & Tạo Kịch Bản", variant="secondary")
                btn_render = gr.Button("🎞️ 2. Dựng Video & Xuất Metadata", variant="secondary")
            status_box = gr.HTML(value=_spinner_html("Sẵn sàng xử lý. Chọn video và bấm Chạy Tự Động!", done=True))
            video_out = gr.Video(label="Video Hoàn Chỉnh (.mp4)")
            with gr.Row():
                thumb_out = gr.Image(label="Thumbnail Tự Động (.jpg)")
                files_out = gr.File(label="Tải Phụ đề (.srt) & metadata.txt", file_count="multiple")
            with gr.Tab("Kịch Bản AI (Có emotion_tag, voice_id, pause_ms)"):
                script_editor = gr.Code(label="script.json", language="json", lines=16)
            with gr.Tab("Cảnh Highlight & Mô Tả Vision"):
                clips_table = gr.Dataframe(headers=["#", "Start", "End", "Dur", "Score", "Vision / Lý do"], interactive=False)

    # Dynamic Show / Hide Controls
    duration_mode.change(
        lambda m: (gr.update(visible=str(m).startswith("🤖")), gr.update(visible=not str(m).startswith("🤖"))),
        inputs=[duration_mode],
        outputs=[coverage_pct, duration_min],
    )
    crop_remove_hardsub.change(
        lambda on: gr.update(visible=bool(on)),
        inputs=[crop_remove_hardsub],
        outputs=[crop_pct_row],
    )
    outro_card.change(
        lambda on: gr.update(visible=bool(on)),
        inputs=[outro_card],
        outputs=[outro_cta_text],
    )
    ov_mode.change(
        lambda m: (
            gr.update(visible=(m == "edge_tts")),
            gr.update(visible=(m != "edge_tts")),
            gr.update(visible=(m == "api")),
        ),
        inputs=[ov_mode],
        outputs=[edge_voice_choice, clone_group, ov_api_url],
    )
    multi_voice.change(
        lambda on: gr.update(visible=bool(on)),
        inputs=[multi_voice],
        outputs=[mc2_group],
    )

    # Dynamic ETA updates
    for ctrl in [duration_mode, coverage_pct, duration_min, ken_burns, xfade_sec, enable_vision, ov_mode]:
        ctrl.change(
            estimate_eta_html,
            inputs=[duration_mode, coverage_pct, duration_min, ken_burns, xfade_sec, enable_vision, ov_mode],
            outputs=[eta_banner],
        )

    common_inputs = [
        uploaded_video, local_path, source_srt_file, movie_title, content_type, duration_mode, coverage_pct, duration_min, aspect_ratio,
        max_clip_sec, min_gap_sec, anti_cid, mirror_flip, color_grade_anti_cid, ken_burns, speed_factor, pitch_shift, xfade_sec,
        crop_remove_hardsub, crop_bottom_pct, crop_top_pct, blur_hardsub, delogo_rect, intro_card, outro_card, outro_cta_text,
        enable_vision, llm_provider, llm_model, llm_api_key, llm_base_url,
        primary_lang, extra_langs, burn_in, bilingual,
        ov_mode, edge_voice_choice, ov_api_url, ref_audio, ref_text, ref_audio_2, ref_text_2, multi_voice,
        instruct, voice_speed, clone_steps, pause_ms, preprocess_ref,
        bgm_file, orig_vol, bgm_vol, output_dir,
    ]
    btn_script.click(
        lambda: _spinner_html("Đang phân tích cảnh, đọc Vision AI & viết kịch bản...", done=False),
        outputs=[status_box],
    ).then(step_generate_script, inputs=common_inputs, outputs=[status_box, clips_table, script_editor])

    btn_render.click(
        lambda: _spinner_html("Đang thuyết minh OmniVoice & dựng video FFmpeg...", done=False),
        outputs=[status_box],
    ).then(step_render_from_script, inputs=[script_editor] + common_inputs, outputs=[status_box, video_out, thumb_out, files_out])

    btn_all.click(
        lambda: _spinner_html("Đang chạy tự động toàn bộ quy trình (có thể mất vài phút)...", done=False),
        outputs=[status_box],
    ).then(run_all_in_one, inputs=common_inputs, outputs=[status_box, clips_table, script_editor, video_out, thumb_out, files_out])


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=None, inbrowser=True, theme=STUDIO_THEME, css=CUSTOM_CSS)
