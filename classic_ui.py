from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Optional

import gradio as gr
from dotenv import load_dotenv
from tts_omnivoice import voice_report

from config import (
    ClipRuleConfig,
    LLMConfig,
    OmniVoiceConfig,
    RenderCancelledError,
    ReviewConfig,
    SubtitleConfig,
    VideoOutputConfig,
    VoiceProfile,
    check_cancelled,
)
from metadata_generator import (
    generate_seo_metadata,
    generate_thumbnail,
    load_thumbnail_preset,
    save_thumbnail_preset,
)
from studio_tools import (
    check_dependencies_status,
    install_or_update_dependency,
    batch_split_video_tool,
    cleanup_temp_workspace,
    delete_named_preset,
    list_presets,
    load_named_preset,
    merge_videos_tool,
    save_named_preset,
    standalone_tts_tool,
)
from scene_extractor import (
    HighlightClip,
    check_media_health,
    compute_auto_target_duration,
    detect_hardsub_region,
    ensure_h264_working_copy,
    extract_highlights,
    get_video_duration,
    validate_clip_rules,
)
from script_generator import ReviewScript, generate_review_script
from story_outputs import deliver_documents, existing_documents, document_paths
from video_assembler import build_color_filter_chain
from vision_analyzer import analyze_clips_with_vision
from review_timeline import _source_signature
from timeline_ui import TimelinePanel

load_dotenv(".env" if Path(".env").exists() else ".env.example", override=False)

# Guard against Gradio 6 sending None for hidden/uninitialized Sliders
_orig_slider_preprocess = gr.Slider.preprocess


def _safe_slider_preprocess(self, payload):
    if payload is None:
        return self.value
    return _orig_slider_preprocess(self, payload)


gr.Slider.preprocess = _safe_slider_preprocess

CANCEL_EVENT = threading.Event()

CONTENT_TYPE_CHOICES = [
    ("Tự nhận diện theo phim", "movie_review"),
    ("Ngôn tình · Tình cảm", "romance"),
    ("Anime Nhật Bản", "anime_recap"),
    ("HH3D / Donghua", "donghua_3d"),
    ("Kiếm hiệp", "wuxia"),
    ("Hành động & võ thuật", "action"),
    ("Phim ngắn nhiều tập", "short_drama"),
    ("Trinh thám & phá án", "mystery"),
    ("Kỳ ảo & chuyển sinh", "fantasy"),
    ("Tâm lý & gia đình", "drama"),
    ("Kinh dị", "horror"),
    ("Hài", "comedy"),
    ("Phim tài liệu", "documentary"),
    ("Cốt truyện game", "gaming_story"),
]


def preview_script_docs(folder, raw):
    if not raw or not raw.strip() or not folder:
        return "", [], ""
    try:
        script = ReviewScript.from_dict(json.loads(raw))
        base = Path(folder)
        path = base / "scene_evidence.json"
        evidence = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        docs = deliver_documents(base / "Loi_doc_du_kien.txt", script, evidence)
        return Path(docs[0]).read_text(encoding="utf-8"), docs, Path(docs[2]).read_text(encoding="utf-8")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        return "", [], f"Chưa thể xem trước. Hãy kiểm tra phần lời và cấu trúc JSON. {exc}"


def _has_cuda() -> bool:
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def estimate_eta_html(
    uploaded_video: Optional[str],
    local_path: str,
    duration_mode: str,
    coverage_pct: int,
    duration_min: float,
    ken_burns: bool,
    xfade_sec: float,
    enable_vision: bool,
    ov_mode: str,
    whisper_model: str,
    source_srt_file: Optional[str],
) -> str:
    """Compute real per-video completion time estimate using actual video duration & hardware."""
    is_auto = str(duration_mode).startswith("🤖")
    src_dur_sec: Optional[float] = None
    try:
        vpath = _resolve_video_path(uploaded_video, local_path)
        src_dur_sec = float(get_video_duration(vpath))
    except Exception:
        src_dur_sec = None

    if not src_dur_sec:
        return "<div class='eta-card'>Chọn video để dự trù lời dẫn. Thời lượng chốt sau khi tạo giọng.</div>"
    if is_auto:
        if src_dur_sec and src_dur_sec > 0:
            target_sec = compute_auto_target_duration(src_dur_sec)
            dur = max(0.5, target_sec / 60.0)
            src_m, src_s = int(src_dur_sec // 60), int(src_dur_sec % 60)
            spread = 0.06 + 0.08 * min(1, max(0, (src_dur_sec - 1500) / 2100))

            def stamp(seconds):
                minutes, seconds = divmod(round(seconds), 60)
                return f"{minutes}:{seconds:02d}"

            label = f"Phim {src_m}:{src_s:02d} → dự trù {stamp(target_sec * (1 - spread))}–{stamp(target_sec * (1 + spread))} · chốt theo giọng đọc"
        else:
            dur = 6.0
            label = "Chọn phim để tính khoảng thời lượng lời dẫn"
    else:
        dur = float(duration_min if duration_min is not None else 6.0)
        if src_dur_sec and src_dur_sec > 0:
            src_m, src_s = int(src_dur_sec // 60), int(src_dur_sec % 60)
            label = f"Video gốc {src_m}p{src_s:02d}s → Review {dur:.1f} phút"
        else:
            label = f"Thủ công {dur:.1f} phút"

    src_min = (src_dur_sec / 60.0) if (src_dur_sec and src_dur_sec > 0) else dur * 2.0
    vision_min = (0.35 + dur * 0.08) if enable_vision else 0.1
    if source_srt_file:
        whisper_cpu_add = 0.0
    elif whisper_model == "large-v3-turbo":
        whisper_cpu_add = max(1.2, src_min * 0.45)
    else:
        whisper_cpu_add = max(0.2, src_min * 0.07)

    tts_scale = {
        "openai_tts": 0.45,
        "elevenlabs_tts": 0.30,
        "edge_tts": 0.18,
        "gemini_tts": 0.45,
        "piper_tts": 0.20,
        "api": 0.35,
    }
    tts_gpu_min = dur * tts_scale.get(ov_mode, 0.14)
    tts_cpu_min = dur * tts_scale.get(ov_mode, 0.95)
    render_mult = 1.0 + (0.65 if ken_burns else 0.0) + (0.25 if float(xfade_sec or 0.0) > 0 else 0.0)
    render_min = dur * 0.25 * render_mult

    gpu_low = round(0.4 + vision_min + tts_gpu_min + render_min * 0.85, 1)
    gpu_high = round(0.8 + vision_min + tts_gpu_min + render_min * 1.25, 1)
    cpu_low = round(0.5 + vision_min + whisper_cpu_add + tts_cpu_min * 0.85 + render_min, 1)
    cpu_high = round(0.9 + vision_min + whisper_cpu_add * 1.35 + tts_cpu_min * 1.25 + render_min * 1.35, 1)

    health_warn = ""
    try:
        vp_chk = _resolve_video_path(uploaded_video, local_path)
        hw_msg = check_media_health(vp_chk)
        if hw_msg:
            health_warn = f"<div style='width:100%;color:#fca5a5;font-weight:600;margin-top:4px'>⚠️ {hw_msg}</div>"
    except Exception:
        pass

    has_cuda = _has_cuda()
    hw_badge = "🟢 Máy bạn: GPU NVIDIA" if has_cuda else "💻 Máy bạn: CPU"
    mode_note = "API Server" if ov_mode == "api" else "GPU NVIDIA"
    return (
        f"<div class='eta-card'>"
        f"<span><b>Ước tính · {label}</b></span> <span>⏱️ Thời gian xử lý ước tính</span> "
        f"<span class='eta-gpu'>~{gpu_low}–{gpu_high} phút ({mode_note})</span> "
        f"<span class='eta-sep'>|</span> "
        f"<span class='eta-cpu'>~{cpu_low}–{cpu_high} phút (CPU)</span> "
        f"<span class='eta-sep'>|</span> "
        f"<span style='color:#7dd3fc;font-weight:600'>{hw_badge}</span>"
        f"{health_warn}"
        f"</div>"
    )


def _spinner_html(text: str, state: str = "busy") -> str:
    if state == "done":
        return f"<div class='status-pill status-done'>✅ {text}</div>"
    if state == "warn":
        return f"<div class='status-pill status-warn'>⚠️ {text}</div>"
    if state == "err":
        return f"<div class='status-pill status-err'>❌ {text}</div>"
    return f"<div class='status-pill status-busy'><span class='spin-ring'></span><span>{text}</span></div>"


def _processing_card_html(title: str = "Đang tạo video Review...") -> str:
    return (
        f"<div class='processing-card'>"
        f"  <div class='processing-left'>"
        f"    <div class='big-loader'></div>"
        f"    <div>"
        f"      <div class='processing-title'>{title}</div>"
        f"      <div class='processing-sub'>Hệ thống đang xử lý từng công đoạn. Bạn có thể bấm <b>Hủy tạo video</b> bất cứ lúc nào.</div>"
        f"    </div>"
        f"  </div>"
        f"  <div class='eq-bars'><span></span><span></span><span></span><span></span><span></span></div>"
        f"</div>"
    )


def _format_seo_html(seo_data: dict) -> str:
    titles = seo_data.get("titles", [])
    hashtags = " ".join(seo_data.get("hashtags", []))
    niche = ", ".join(seo_data.get("niche_tags", []))
    desc = seo_data.get("description", "")
    titles_li = "".join(f"<li>{t}</li>" for t in titles)
    return (
        f"<div class='seo-card'>"
        f"  <div class='seo-header'>🔥 Tiêu Đề Viral, Hashtags &amp; Từ Khóa Ngách (Chuẩn YouTube / TikTok)</div>"
        f"  <div class='seo-section'><div class='seo-label'>🎯 Tiêu đề gợi ý (High CTR):</div><ol class='seo-list'>{titles_li}</ol></div>"
        f"  <div class='seo-section'><div class='seo-label'>📝 Mô tả ngắn:</div><div class='seo-text'>{desc}</div></div>"
        f"  <div class='seo-section'><div class='seo-label'>🏷️ Hashtags:</div><div class='seo-code'>{hashtags}</div></div>"
        f"  <div class='seo-section'><div class='seo-label'>💎 Từ khóa ngách ít cạnh tranh (Copy vào mục Thẻ / Tags):</div><div class='seo-code'>{niche}</div></div>"
        f"</div>"
    )


def _resolve_video_path(uploaded_video: Optional[str], local_path: str) -> Path:
    if local_path and local_path.strip():
        p = Path(local_path.strip().strip('"'))
        if p.is_file():
            return p
        raise FileNotFoundError("Không thấy đường dẫn phim đã nhập. Hãy sửa hoặc xóa đường dẫn.")
    if uploaded_video:
        p = Path(uploaded_video)
        if p.exists():
            return p
    raise FileNotFoundError("Vui lòng chọn file video hoặc nhập đúng đường dẫn video trên máy.")


def _ensure_staging_dir(staging_dir_str: str) -> Path:
    if staging_dir_str and Path(staging_dir_str).exists():
        return Path(staging_dir_str)
    return Path(tempfile.mkdtemp(prefix="autoreview_stage_"))


def _build_config(
    video_path: Path,
    source_srt_file: Optional[str],
    whisper_model: str,
    movie_title: str,
    content_type: str,
    duration_mode: str,
    coverage_pct: int,
    duration_min: float,
    aspect_ratio: str,
    max_clip_sec: float,
    min_gap_sec: float,
    anti_cid: bool,
    mirror_flip: bool,
    color_grade_anti_cid: bool,
    ken_burns: bool,
    speed_factor: float,
    pitch_shift: float,
    xfade_sec: float,
    crop_remove_hardsub: bool,
    crop_bottom_pct: int,
    crop_top_pct: int,
    blur_hardsub: bool,
    delogo_rect: str,
    intro_card: bool,
    outro_card: bool,
    outro_cta_text: str,
    enable_vision: bool,
    enable_web_search: bool,
    llm_provider: str,
    llm_model: str,
    llm_api_key: str,
    llm_base_url: str,
    primary_lang: str,
    extra_langs: list[str],
    burn_in: bool,
    bilingual: bool,
    ov_mode: str,
    edge_voice_choice: str,
    ov_api_url: str,
    ref_audio: Optional[str],
    ref_text: str,
    ref_audio_2: Optional[str],
    ref_text_2: str,
    multi_voice: bool,
    instruct: str,
    voice_speed: float,
    clone_steps: int,
    pause_ms: int,
    preprocess_ref: bool,
    bgm_file: Optional[str],
    orig_vol: float,
    bgm_vol: float,
    elastic_av_sync: bool,
    ad_skip_mode: str,
    ad_skip_ranges: str,
    use_char_roster: bool,
    char_roster_df,
    review_style: str,
    story_adherence: int,
    ad_skip_action: str,
    auto_h264_proxy: bool,
    color_brightness: float,
    color_contrast: float,
    color_saturation: float,
    color_sharpness: float,
    color_vignette: bool,
    thumb_black_bars: bool,
    thumb_bar_top_text: str,
    thumb_bar_bottom_text: str,
    color_preset: str,
    audio_enhance_preset: str,
    smart_face_reframe: bool,
    title_badge_overlay: bool,
    gemini_tts_voice: str,
    piper_model_box: str,
    cloud_model: str,
    cloud_voice: str,
    cloud_key: str,
    staging_dir: Path,
) -> ReviewConfig:
    cloud_model, cloud_voice, cloud_key = ((value or "").strip() for value in (cloud_model, cloud_voice, cloud_key))
    writing_key = (llm_api_key or "").strip() or os.getenv(
        {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}.get(llm_provider, "OPENAI_COMPATIBLE_API_KEY")
    )
    voice_overrides = {}
    if ov_mode == "openai_tts":
        voice_overrides = {
            "openai_tts_key": cloud_key
            or (writing_key if llm_provider == "openai" else None)
            or os.getenv("OPENAI_API_KEY"),
            **({"openai_tts_model": cloud_model} if cloud_model else {}),
            **({"openai_tts_voice": cloud_voice} if cloud_voice else {}),
        }
    elif ov_mode == "elevenlabs_tts":
        voice_overrides = {
            "elevenlabs_api_key": cloud_key or os.getenv("ELEVENLABS_API_KEY"),
            **({"elevenlabs_model": cloud_model} if cloud_model else {}),
            **({"elevenlabs_voice_id": cloud_voice} if cloud_voice else {}),
        }
    elif ov_mode == "gemini_tts" and cloud_model:
        voice_overrides = {"gemini_tts_model": cloud_model}
    size = (1280, 720) if "720p" in aspect_ratio else (1920, 1080)
    width, height = size[::-1] if aspect_ratio.startswith("9:16") else size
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
    if ref_audio_2 and ov_mode == "local" and multi_voice:
        voices["mc_2"] = VoiceProfile(
            voice_id="mc_2",
            ref_audio=ref_audio_2,
            ref_text=(ref_text_2 or "").strip() or None,
            speed=float(voice_speed),
        )

    parsed_roster = []
    if use_char_roster and char_roster_df is not None:
        rows = char_roster_df.values.tolist() if hasattr(char_roster_df, "values") else list(char_roster_df)
        for r in rows:
            if len(r) >= 2 and str(r[0]).strip():
                if str(r[0]).casefold() not in {"none", "nan"}:
                    parsed_roster.append({"name": str(r[0]).strip(), "role": str(r[1] or "").strip()})

    return ReviewConfig(
        input_video=video_path,
        output_dir=staging_dir,
        movie_title=(
            video_path.stem.replace("_", " ").strip()
            if (not (movie_title or "").strip() or (movie_title or "").strip() == "Phim Review")
            else (movie_title or "").strip()
        ),
        content_type=content_type,  # type: ignore[arg-type]
        multi_voice_dialogue=bool(ov_mode == "local" and multi_voice and ref_audio_2),
        duration_mode="auto" if str(duration_mode).startswith("🤖") else "manual",
        target_coverage_pct=int(coverage_pct),
        target_duration_sec=int(
            compute_auto_target_duration(get_video_duration(video_path))
            if str(duration_mode).startswith("🤖")
            else duration_min * 60
        ),
        script_language=primary_lang,
        whisper_model=(whisper_model or "base").strip(),
        source_srt=Path(source_srt_file) if source_srt_file else None,
        review_style=(review_style or "storyteller"),  # type: ignore[arg-type]
        story_adherence=int(story_adherence or 8),
        character_roster=parsed_roster,
        ad_skip_mode=ad_skip_mode or "off",
        ad_skip_ranges=(ad_skip_ranges or "").strip(),
        ad_skip_action=(ad_skip_action or "cut"),  # type: ignore[arg-type]
        elastic_av_sync=bool(elastic_av_sync),
        thumb_black_bars=bool(thumb_black_bars),
        thumb_bar_top_text=(thumb_bar_top_text or "").strip(),
        thumb_bar_bottom_text=(thumb_bar_bottom_text or "").strip(),
        clips=ClipRuleConfig(
            max_clip_sec=min(float(max_clip_sec), 14.0),
            min_gap_sec=max(float(min_gap_sec), 8.0),
        ),
        omnivoice=OmniVoiceConfig(
            mode=ov_mode,  # type: ignore[arg-type]
            edge_voice=edge_voice_choice,
            gemini_tts_voice=(gemini_tts_voice or "Charon").strip(),
            gemini_api_key=(cloud_key if ov_mode == "gemini_tts" else "")
            or (writing_key if llm_provider == "gemini" else None)
            or os.getenv("GEMINI_API_KEY"),
            piper_model=(piper_model_box or "vi_VN-vais1000-medium").strip(),
            api_url=(ov_api_url or "").strip() or "http://localhost:8000",
            ref_audio=primary_ref,
            ref_text=primary_text,
            instruct=(instruct or "").strip() or None,
            speed=float(voice_speed),
            num_step=int(clone_steps),
            sentence_pause_ms=int(pause_ms),
            preprocess_ref_audio=bool(preprocess_ref),
            voices=voices,
            **voice_overrides,
        ),
        llm=LLMConfig(
            provider=llm_provider,  # type: ignore[arg-type]
            model=(llm_model or "").strip() or "gpt-4o-mini",
            api_key=writing_key,
            base_url=((llm_base_url or "").strip() or None) if llm_provider == "openai_compatible" else None,
            enable_vision=enable_vision,
            enable_web_search=bool(enable_web_search),
        ),
        subtitles=SubtitleConfig(
            primary_lang=primary_lang,
            extra_langs=[l for l in (extra_langs or []) if l != primary_lang],
            burn_in=burn_in,
            bilingual_burn_in=bilingual,
            title_badge_overlay=bool(title_badge_overlay),
        ),
        video=VideoOutputConfig(
            width=width,
            height=height,
            bgm_path=bgm_file if bgm_file else None,
            orig_audio_volume=float(orig_vol),
            bgm_volume=float(bgm_vol),
            crop_remove_hardsub=bool(crop_remove_hardsub),
            auto_detect_sub_region=bool(crop_remove_hardsub and not (crop_bottom_pct or crop_top_pct)),
            crop_bottom_pct=float(crop_bottom_pct or 0) / 100.0,
            crop_top_pct=float(crop_top_pct or 0) / 100.0,
            blur_hardsub=bool(blur_hardsub),
            delogo_rect=(delogo_rect or "").strip() or None,
            anti_cid_slight_crop=bool(anti_cid),
            mirror_flip=bool(mirror_flip),
            audio_enhance_preset=audio_enhance_preset or "clean_speech",
            smart_face_reframe=bool(smart_face_reframe),
            color_grade_anti_cid=bool(color_grade_anti_cid),
            color_preset=color_preset or "custom",
            color_brightness=float(color_brightness or 0.0),
            color_contrast=float(color_contrast or 1.04),
            color_saturation=float(color_saturation or 1.08),
            color_sharpness=float(color_sharpness or 0.35),
            color_vignette=bool(color_vignette),
            ken_burns=bool(ken_burns),
            speed_factor=float(speed_factor),
            audio_pitch_shift=float(pitch_shift),
            xfade_sec=float(xfade_sec),
            auto_h264_proxy=bool(auto_h264_proxy),
            intro_title_card=intro_card,
            outro_cta_card=outro_card,
            outro_cta_text=(outro_cta_text or "").strip()
            or "Đừng quên LIKE, SHARE & SUBSCRIBE để đón xem video mới nhất!",
        ),
    )


def prepare_confirmation(action_type: str, last_style: str, script_json_str: str, *args):
    """Show pre-run warning & confirmation box and hide the 3 main action buttons."""
    (
        uploaded_video,
        local_path,
        source_srt_file,
        whisper_model,
        movie_title,
        content_type,
        duration_mode,
        coverage_pct,
        duration_min,
        aspect_ratio,
        *_rest,
    ) = args
    cur_style = args[58] if len(args) > 58 else "storyteller"
    # Extract ov_mode from fixed position near end
    ov_mode = args[37]
    ref_audio = args[40]

    action_labels = {
        "all": "🚀 Chạy Tự Động Tất Cả (Phân tích + Kịch bản + Giọng đọc + Dựng Video)",
        "script": "📝 1. Phân Tích Cảnh & Tạo Kịch Bản",
        "render": "Dựng từ kịch bản từ Kịch Bản",
    }

    warnings = []
    if action_type in ("all", "render"):
        writer, writer_key, voice_key = args[29], args[31], args[78]
        if ov_mode == "gemini_tts" and not (
            voice_key or (writer == "gemini" and writer_key) or os.getenv("GEMINI_API_KEY")
        ):
            warnings.append("Chưa có khóa Gemini TTS. Nhập khóa ở phần giọng đọc hoặc chọn dịch vụ khác.")
        if ov_mode == "openai_tts" and not (
            voice_key or (writer == "openai" and writer_key) or os.getenv("OPENAI_API_KEY")
        ):
            warnings.append("Chưa có khóa OpenAI Voice.")
        if ov_mode == "elevenlabs_tts" and (
            not (voice_key or os.getenv("ELEVENLABS_API_KEY")) or not (args[77] or os.getenv("ELEVENLABS_VOICE_ID"))
        ):
            warnings.append("ElevenLabs cần cả API key và Voice ID.")
    if ov_mode == "local" and action_type in ("all", "render"):
        clone_note = "đã nạp giọng mẫu" if ref_audio else "chưa nạp bản thu"
        warnings.append(
            f"⚠️ <b>Cảnh báo Giọng Clone (OmniVoice local — {clone_note}):</b> "
            f"Nếu máy chạy CPU (không có GPU NVIDIA), bước tạo giọng đọc có thể mất nhiều phút."
        )
    if not source_srt_file and whisper_model == "large-v3-turbo" and action_type in ("all", "script"):
        warnings.append(
            "⚠️ <b>Cảnh báo Whisper large-v3-turbo (~1.62 GB):</b> Bạn chưa tải lên file <code>.srt</code>. "
            "Chạy <code>large-v3-turbo</code> trên CPU sẽ tốn nhiều RAM (~2+ GB) và thời gian nghe thoại lâu hơn <code>base</code>."
        )

    try:
        vp_chk = _resolve_video_path(uploaded_video, local_path)
        hw_msg = check_media_health(vp_chk)
        if hw_msg:
            warnings.append(f"⚠️ <b>Cảnh báo file phim:</b> {hw_msg}")
    except Exception:
        pass
    if (
        action_type in ("all", "render")
        and (script_json_str or "").strip()
        and last_style
        and cur_style
        and last_style != cur_style
    ):
        warnings.append(
            f"⚠️ <b>Đã đổi phong cách Review ({last_style} → {cur_style}):</b> "
            "Kịch bản cũ vẫn dùng văn phong trước đó. Nếu bấm <b>Chạy Tự Động Tất Cả</b>, app sẽ tự viết lại lời bình mới!"
        )
    if action_type == "render" and script_json_str:
        try:
            old = json.loads(script_json_str)
            if old.get("content_type", "movie_review") != content_type or not old.get("notes", {}).get("version"):
                warnings.append(
                    "Bạn đang dựng theo lời đã lưu. Để áp dụng thể loại hoặc hướng dẫn mới, hãy chọn <b>Viết kịch bản</b> trước."
                )
        except (ValueError, TypeError, AttributeError):
            warnings.append("Hãy kiểm tra lại dữ liệu trong mục Lời bình.")
    if not warnings:
        warnings.append("✅ <b>Cấu hình ổn định:</b> Sẵn sàng xử lý ngay.")

    warnings_html = "".join(f"<div class='warn-item'>{w}</div>" for w in warnings)
    dur_label = "Tự động theo giọng đọc" if str(duration_mode).startswith("🤖") else f"{duration_min} phút"
    srt_label = "Có file .srt sẵn (bỏ qua Whisper)" if source_srt_file else f"Whisper {whisper_model}"

    html = (
        f"<div class='confirm-card'>"
        f"  <div class='confirm-title'>⚠️ Xác nhận trước khi bắt đầu</div>"
        f"  <div class='confirm-meta'>"
        f"    <div><b>Tác vụ:</b> {action_labels.get(action_type, action_type)}</div>"
        f"    <div><b>Tiêu đề:</b> {movie_title or 'Review Video'} &nbsp;|&nbsp; <b>Thời lượng:</b> {dur_label} &nbsp;|&nbsp; <b>Thoại gốc:</b> {srt_label}</div>"
        f"  </div>"
        f"  <div class='confirm-warnings'>{warnings_html}</div>"
        f"</div>"
    )
    return (
        action_type,
        gr.update(visible=False),  # action_row hidden
        gr.update(visible=True),  # confirm_box shown
        html,
        _spinner_html("Đang chờ bạn xác nhận để bắt đầu...", state="warn"),
    )


def cancel_confirmation():
    return (
        "",
        gr.update(visible=True),  # action_row
        gr.update(visible=False),  # confirm_box
        _spinner_html("Đã quay lại chỉnh sửa thông số.", state="done"),
    )


def start_processing_ui(action_type: str):
    CANCEL_EVENT.clear()
    title_map = {
        "all": "Đang tạo video tự động (Phân tích → Giọng đọc → FFmpeg)...",
        "script": "Đang phân tích cảnh & viết kịch bản AI...",
        "render": "Đang tạo giọng đọc & dựng video hoàn chỉnh...",
    }
    return (
        gr.update(visible=False),  # action_row
        gr.update(visible=False),  # confirm_box
        gr.update(visible=True),  # processing_box
        _processing_card_html(title_map.get(action_type, "Đang tạo video...")),
        gr.update(visible=False),  # save_confirm_row
        _spinner_html("Đang khởi chạy tiến trình...", state="busy"),
    )


def request_cancel_generation():
    CANCEL_EVENT.set()
    return (
        _spinner_html("🛑 Đã hủy tạo video ngay lập tức.", state="warn"),
        gr.update(visible=True),  # action_row restored immediately
        gr.update(visible=False),  # processing_box hidden immediately
    )


def execute_confirmed_action(
    action_type: str, staging_dir_str: str, script_json_str: str, *args, progress=gr.Progress()
):
    staging_dir = _ensure_staging_dir(staging_dir_str if action_type == "render" else "")
    cur_style = args[58] if len(args) > 58 else "storyteller"

    def _emit(
        status_html,
        clips_val=gr.update(),
        script_val=gr.update(),
        video_val=gr.update(),
        thumb_val=gr.update(),
        files_val=gr.update(),
        seo_val=gr.update(),
        act_vis=False,
        proc_vis=True,
        save_vis=False,
        style_val=gr.update(),
        proc_title="Đang xử lý...",
        main_tab=gr.update(),
        step_tab=gr.update(),
    ):
        return (
            str(staging_dir),
            status_html,
            clips_val,
            script_val,
            video_val,
            thumb_val,
            files_val,
            seo_val,
            gr.update(visible=act_vis),
            gr.update(visible=proc_vis),
            gr.update(visible=save_vis),
            style_val,
            _processing_card_html(proc_title),
            main_tab,
            step_tab,
        )

    try:
        (
            uploaded_video,
            local_path,
            source_srt_file,
            whisper_model,
            movie_title,
            content_type,
            duration_mode,
            coverage_pct,
            duration_min,
            aspect_ratio,
            max_clip_sec,
            min_gap_sec,
            anti_cid,
            mirror_flip,
            color_grade_anti_cid,
            ken_burns,
            speed_factor,
            pitch_shift,
            xfade_sec,
            crop_remove_hardsub,
            crop_bottom_pct,
            crop_top_pct,
            blur_hardsub,
            delogo_rect,
            intro_card,
            outro_card,
            outro_cta_text,
            enable_vision,
            enable_web_search,
            llm_provider,
            llm_model,
            llm_api_key,
            llm_base_url,
            primary_lang,
            extra_langs,
            burn_in,
            bilingual,
            ov_mode,
            edge_voice_choice,
            ov_api_url,
            ref_audio,
            ref_text,
            ref_audio_2,
            ref_text_2,
            multi_voice,
            instruct,
            voice_speed,
            clone_steps,
            pause_ms,
            preprocess_ref,
            bgm_file,
            orig_vol,
            bgm_vol,
            elastic_av_sync,
            ad_skip_mode,
            ad_skip_ranges,
            use_char_roster,
            char_roster_df,
            review_style,
            story_adherence,
            ad_skip_action,
            auto_h264_proxy,
            color_brightness,
            color_contrast,
            color_saturation,
            color_sharpness,
            color_vignette,
            thumb_black_bars,
            thumb_bar_top_text,
            thumb_bar_bottom_text,
            color_preset,
            audio_enhance_preset,
            smart_face_reframe,
            title_badge_overlay,
            gemini_tts_voice,
            piper_model_box,
            cloud_model,
            cloud_voice,
            cloud_key,
        ) = args

        check_cancelled(CANCEL_EVENT)
        video_path = _resolve_video_path(uploaded_video, local_path)
        cfg = _build_config(
            video_path,
            source_srt_file,
            whisper_model,
            movie_title,
            content_type,
            duration_mode,
            coverage_pct,
            duration_min,
            aspect_ratio,
            max_clip_sec,
            min_gap_sec,
            anti_cid,
            mirror_flip,
            color_grade_anti_cid,
            ken_burns,
            speed_factor,
            pitch_shift,
            xfade_sec,
            crop_remove_hardsub,
            crop_bottom_pct,
            crop_top_pct,
            blur_hardsub,
            delogo_rect,
            intro_card,
            outro_card,
            outro_cta_text,
            enable_vision,
            enable_web_search,
            llm_provider,
            llm_model,
            llm_api_key,
            llm_base_url,
            primary_lang,
            extra_langs,
            burn_in,
            bilingual,
            ov_mode,
            edge_voice_choice,
            ov_api_url,
            ref_audio,
            ref_text,
            ref_audio_2,
            ref_text_2,
            multi_voice,
            instruct,
            voice_speed,
            clone_steps,
            pause_ms,
            preprocess_ref,
            bgm_file,
            orig_vol,
            bgm_vol,
            elastic_av_sync,
            ad_skip_mode,
            ad_skip_ranges,
            use_char_roster,
            char_roster_df,
            review_style,
            story_adherence,
            ad_skip_action,
            auto_h264_proxy,
            color_brightness,
            color_contrast,
            color_saturation,
            color_sharpness,
            color_vignette,
            thumb_black_bars,
            thumb_bar_top_text,
            thumb_bar_bottom_text,
            color_preset,
            audio_enhance_preset,
            smart_face_reframe,
            title_badge_overlay,
            gemini_tts_voice,
            piper_model_box,
            cloud_model,
            cloud_voice,
            cloud_key,
            staging_dir,
        )
        cfg.output_dir.mkdir(parents=True, exist_ok=True)

        clips = []
        new_script_json = script_json_str

        if action_type in ("all", "script"):
            yield _emit(
                _spinner_html("Bước 2/5: Đang phân tích cảnh highlight (≤14s, ≥8s)...", state="busy"),
                proc_title="Bước 2/5: Đang quét cảnh & cắt highlight...",
                main_tab=gr.Tabs(selected="tab_make"),
                step_tab=gr.Tabs(selected="step_2"),
            )
            (cfg.output_dir / "source_manifest.json").write_text(
                json.dumps({"source": _source_signature(cfg.input_video)}),
                encoding="utf-8",
            )
            if not cfg.llm.api_key:
                raise ValueError("Thiếu API key cho model viết kịch bản. Mở Cài đặt để nhập khóa.")
            original_source = cfg.input_video
            if cfg.video.auto_h264_proxy:
                cfg.input_video = ensure_h264_working_copy(
                    cfg.input_video, cfg.output_dir / "proxy", cancel_event=CANCEL_EVENT
                )
            clips = extract_highlights(
                cfg.input_video,
                cfg.target_duration_sec,
                cfg.clips,
                ad_skip_mode=cfg.ad_skip_mode,
                ad_skip_ranges=cfg.ad_skip_ranges,
                ad_skip_action=cfg.ad_skip_action,
                cancel_event=CANCEL_EVENT,
            )
            (cfg.output_dir / "clips.json").write_text(
                json.dumps([c.to_dict() for c in clips], ensure_ascii=False, indent=2), encoding="utf-8"
            )
            clip_rows = [
                [c.index, round(c.start, 2), round(c.end, 2), round(c.duration, 2), round(c.score, 2), c.reason]
                for c in clips
            ]

            yield _emit(
                _spinner_html(
                    f"Bước 3/5: Đã cắt {len(clips)} cảnh! Đang đọc hình và viết lời bình...", state="busy"
                ),
                clips_val=clip_rows,
                proc_title="Bước 3/5: Đang viết lời bình theo hình và lời thoại...",
                step_tab=gr.Tabs(selected="step_3"),
            )
            visual_desc = {}
            if cfg.llm.enable_vision:
                try:
                    visual_desc = analyze_clips_with_vision(
                        cfg.input_video,
                        clips,
                        cfg.llm,
                        cfg.output_dir / "keyframes",
                        cfg.script_language,
                        cancel_event=CANCEL_EVENT,
                    )
                except Exception as vis_exc:
                    print(f"[Vision] Bỏ qua Vision do giới hạn API ({vis_exc}), chuyển sang dùng SRT/Whisper.")
                    visual_desc = {}
            cfg.input_video = original_source
            script = generate_review_script(cfg, clips, visual_descriptions=visual_desc, cancel_event=CANCEL_EVENT)
            new_script_json = json.dumps(script.to_dict(), ensure_ascii=False, indent=2)
            (cfg.output_dir / "script.json").write_text(new_script_json, encoding="utf-8")
            clip_rows = [
                [
                    c.index,
                    round(c.start, 2),
                    round(c.end, 2),
                    round(c.duration, 2),
                    round(c.score, 2),
                    visual_desc.get(c.index, c.reason),
                ]
                for c in clips
            ]

            if action_type == "script":
                yield _emit(
                    _spinner_html(
                        f"Hoàn tất Bước 1–3! Đã tạo {len(clips)} cảnh & {len(script.segments)} đoạn lời bình.",
                        state="done",
                    ),
                    clips_val=clip_rows,
                    script_val=new_script_json,
                    act_vis=True,
                    proc_vis=False,
                    style_val=cur_style,
                    step_tab=gr.Tabs(selected="step_3"),
                )
                return

        if action_type in ("all", "render"):
            if not new_script_json or not new_script_json.strip():
                raise ValueError("Chưa có kịch bản JSON. Hãy chạy Bước 1 trước hoặc bấm Tạo nhanh bản nháp.")
            clips_json_path = cfg.output_dir / "clips.json"
            if not clips and clips_json_path.exists():
                raw_clips = json.loads(clips_json_path.read_text(encoding="utf-8"))
                clips = [
                    HighlightClip(
                        index=c["index"],
                        start=c["start"],
                        end=c["end"],
                        score=c["score"],
                        reason=c.get("reason", "highlight"),
                    )
                    for c in raw_clips
                ]
            validate_clip_rules(clips, max_clip_sec=14.0, min_gap_sec=8.0)
            script = ReviewScript.from_dict(json.loads(new_script_json))

            yield _emit(
                _spinner_html(
                    "Bước 4/5: Đang tổng hợp giọng đọc & đồng bộ mốc thời gian từng câu...", state="busy"
                ),
                script_val=new_script_json,
                proc_title=f"Bước 4/5 · Đang tạo giọng đọc bằng {cfg.omnivoice.mode}",
                step_tab=gr.Tabs(selected="step_4"),
            )
            from review_timeline import prepare_timeline, export_timeline

            manifest = cfg.output_dir / "source_manifest.json"
            if manifest.exists() and json.loads(manifest.read_text(encoding="utf-8")).get(
                "source"
            ) != _source_signature(cfg.input_video):
                raise ValueError("Phim đã thay đổi. Hãy phân tích lại trước khi dựng.")
            evidence = cfg.output_dir / "scene_evidence.json"
            project = prepare_timeline(
                cfg,
                script,
                clips,
                json.loads(evidence.read_text(encoding="utf-8")) if evidence.exists() else {},
                cfg.output_dir / "timeline.json",
                lambda f, m: progress(0.45 + 0.28 * f, desc=m),
                cancel_event=CANCEL_EVENT,
            )
            (cfg.output_dir / "script.json").write_text(new_script_json, encoding="utf-8")
            yield _emit(
                _spinner_html("Đang ghép từng câu, xuất SRT riêng và kiểm tra đồng bộ...", state="busy"),
                script_val=new_script_json,
                proc_title="Bước 5/5 · Ghép hình theo giọng đọc",
                step_tab=gr.Tabs(selected="step_5"),
            )
            final_mp4, sub_paths = export_timeline(
                cfg,
                project,
                lambda f, m: progress(0.73 + 0.25 * f, desc=m),
                allow_draft=True,
                cancel_event=CANCEL_EVENT,
            )
            script = project.script
            pending_count = sum(not c.approved and not c.match.startswith("AI ·") for c in project.cuts)
            qa_json_p = final_mp4.with_suffix(".qa.json")
            qa_note = ""
            if qa_json_p.exists():
                try:
                    qa_d = json.loads(qa_json_p.read_text(encoding="utf-8"))
                    qa_note = f" | Visual QA: {'Đạt' if qa_d.get('passed') else 'Cảnh báo'} ({qa_d.get('resolution', '?')}, {qa_d.get('file_size_mb', 0)} MB)"
                except Exception:
                    pass

            meta_txt, seo_data, thumb_jpg = None, {}, None
            try:
                meta_txt, seo_data = generate_seo_metadata(
                    cfg.model_copy(update={"target_duration_sec": script.target_duration_sec}),
                    script,
                    cfg.output_dir,
                )
                thumb_jpg = generate_thumbnail(
                    cfg.input_video,
                    clips,
                    cfg.movie_title,
                    cfg.output_dir / "thumbnail.jpg",
                    top_line=seo_data.get("thumb_top_line"),
                    main_line=seo_data.get("thumb_main_line"),
                    crop_bottom_pct=cfg.video.crop_bottom_pct if cfg.video.crop_remove_hardsub else 0.14,
                    crop_top_pct=cfg.video.crop_top_pct if cfg.video.crop_remove_hardsub else 0.0,
                    llm_cfg=cfg.llm,
                    black_bars=cfg.thumb_black_bars,
                    bar_top_text=cfg.thumb_bar_top_text,
                    bar_bottom_text=cfg.thumb_bar_bottom_text,
                    timestamp_sec=cfg.thumb_timestamp_sec,
                )
            except Exception:
                qa_note += " · Không tạo được ảnh bìa hoặc mô tả."
            out_files = [str(x) for k, x in sub_paths.items() if not k.startswith("_") and x.exists()] + [
                *existing_documents(final_mp4),
                str(final_mp4),
            ]
            if meta_txt:
                out_files.append(str(meta_txt))

            actual_sec = round(get_video_duration(final_mp4))
            duration_note = f"Video {actual_sec // 60}:{actual_sec % 60:02d} · {len(project.cuts)} câu · SRT riêng"
            if cfg.duration_mode == "auto" and abs(actual_sec - cfg.target_duration_sec) > max(
                5, 0.22 * cfg.target_duration_sec
            ):
                duration_note += " · Lời đọc lệch đáng kể so với dự trù. Kiểm tra độ đầy đủ của kịch bản."
            if pending_count:
                duration_note += f" · Bản nháp còn {pending_count} cảnh cần duyệt trong Timeline."
            yield _emit(
                _spinner_html(
                    f"Hoàn tất! {duration_note}{qa_note} Đã tự chuyển sang tab KẾT QUẢ — Hãy xem trước rồi bấm Lưu vào máy.",
                    state="done",
                ),
                script_val=new_script_json,
                video_val=str(final_mp4),
                thumb_val=str(thumb_jpg) if thumb_jpg else None,
                files_val=out_files,
                seo_val=gr.update(value=_format_seo_html(seo_data) if seo_data else "", visible=bool(seo_data)),
                act_vis=True,
                proc_vis=False,
                save_vis=True,
                style_val=cur_style,
                main_tab=gr.Tabs(selected="tab_results"),
            )

    except RenderCancelledError as exc:
        yield _emit(_spinner_html(str(exc), state="warn"), act_vis=True, proc_vis=False, save_vis=False)
    except Exception as exc:
        yield _emit(_spinner_html(f"Lỗi: {exc}", state="err"), act_vis=True, proc_vis=False, save_vis=False)


def _auto_detect_sub_ui(uploaded_video, local_path: str):
    try:
        vp = _resolve_video_path(uploaded_video, local_path)
        bot, top = detect_hardsub_region(vp)
        return (
            int(round(bot * 100)),
            int(round(top * 100)),
            _spinner_html(
                f"Đã dò xong vùng phụ đề cứng: Đáy {int(round(bot * 100))}%, Trên {int(round(top * 100))}%.",
                state="done",
            ),
        )
    except Exception as exc:
        return gr.update(), gr.update(), _spinner_html(f"Không dò được vùng sub: {exc}", state="warn")


def _ad_skip_pill_html(mode: str, ranges: str) -> str:
    if mode == "auto":
        return "<span style='display:inline-block;padding:4px 10px;border-radius:999px;background:#064e3b;color:#6ee7b7;font-size:12px;font-weight:700;'>BẬT · Dò theo nội dung đầu và cuối phim</span>"
    if mode == "manual":
        cnt = len([x for x in (ranges or "").split(",") if "-" in x])
        return f"<span style='display:inline-block;padding:4px 10px;border-radius:999px;background:#78350f;color:#fcd34d;font-size:12px;font-weight:700;'>BẬT · Thủ công ({cnt} mốc)</span>"
    return "<span style='display:inline-block;padding:4px 10px;border-radius:999px;background:#1e293b;color:#94a3b8;font-size:12px;font-weight:700;'>TẮT</span>"


def _render_live_preview_frame(
    staging_dir_str: str,
    uploaded_video,
    local_path: str,
    aspect_ratio: str,
    crop_remove_hardsub: bool,
    crop_bottom_pct: int,
    crop_top_pct: int,
    blur_hardsub: bool,
    delogo_rect: str,
    mirror_flip: bool,
    color_grade_anti_cid: bool,
    color_preset: str,
    color_brightness: float,
    color_contrast: float,
    color_saturation: float,
    color_sharpness: float,
    color_vignette: bool,
    thumb_black_bars: bool,
    smart_face_reframe=False,
):
    try:
        vp = _resolve_video_path(uploaded_video, local_path)
    except Exception:
        return gr.update(visible=False), _spinner_html(
            "Hãy chọn video nguồn trước khi xem thử hiệu ứng.", state="warn"
        )
    stage_dir = _ensure_staging_dir(staging_dir_str)
    out_png = stage_dir / "live_effect_preview.jpg"
    dur = max(2.0, get_video_duration(vp))
    ts = min(dur * 0.25, 20.0)
    w, h = (540, 960) if str(aspect_ratio).startswith("9:16") else (960, 540)
    if crop_remove_hardsub and not (crop_bottom_pct or crop_top_pct):
        bot, top = detect_hardsub_region(vp)
        crop_bottom_pct, crop_top_pct = 100 * bot, 100 * top
    filters = []
    if (delogo_rect or "").strip():
        filters.append(f"delogo={delogo_rect.strip()}")
    if crop_remove_hardsub and (crop_bottom_pct > 0 or crop_top_pct > 0):
        tf = max(0.0, min(0.25, float(crop_top_pct or 0) / 100.0))
        bf = max(0.0, min(0.35, float(crop_bottom_pct or 0) / 100.0))
        kh = max(0.45, 1.0 - tf - bf)
        filters.append(f"crop=iw:ih*{kh:.3f}:0:ih*{tf:.3f}")
    if mirror_flip:
        filters.append("hflip")
    if color_grade_anti_cid:
        filters.extend(
            build_color_filter_chain(
                color_preset=color_preset or "custom",
                brightness=float(color_brightness or 0.0),
                contrast=float(color_contrast or 1.04),
                saturation=float(color_saturation or 1.08),
                sharpness=float(color_sharpness or 0.35),
                vignette=bool(color_vignette),
            )
        )
    if h > w and not smart_face_reframe:
        from video_assembler import portrait_fill

        filters.append(portrait_fill(w, h))
    elif crop_remove_hardsub or h > w:
        filters.append(f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
    else:
        filters.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black")
    if thumb_black_bars:
        filters.append(
            "drawbox=x=0:y=0:w=iw:h=54:color=black@0.92:t=fill,drawbox=x=0:y=ih-54:w=iw:h=54:color=black@0.92:t=fill"
        )
    chain = ",".join(filters)
    if blur_hardsub:
        fc = f"[0:v]{chain},split=2[m][s];[s]crop=iw:ih*0.16:0:ih*0.84,boxblur=14:2[b];[m][b]overlay=0:H-h[v]"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.2f}",
            "-i",
            str(vp),
            "-frames:v",
            "1",
            "-filter_complex",
            fc,
            "-map",
            "[v]",
            str(out_png),
        ]
    else:
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.2f}",
            "-i",
            str(vp),
            "-frames:v",
            "1",
            "-vf",
            chain,
            str(out_png),
        ]
    subprocess.run(cmd, check=True, capture_output=True)
    return gr.update(value=str(out_png), visible=True), _spinner_html(
        "Đã cập nhật khung hình xem trước hiệu ứng thực tế!", state="done"
    )


def _repick_thumbnail_frame(
    staging_dir_str: str,
    uploaded_video,
    local_path: str,
    movie_title: str,
    crop_remove_hardsub: bool,
    crop_bottom_pct: int,
    crop_top_pct: int,
    thumb_black_bars: bool,
    thumb_bar_top_text: str,
    thumb_bar_bottom_text: str,
    ts_sec: float,
):
    try:
        stage_dir = _ensure_staging_dir(staging_dir_str)
        vp = _resolve_video_path(uploaded_video, local_path)
        title = (movie_title or "").strip() or vp.stem.replace("_", " ")
        out_jpg = stage_dir / "thumbnail.jpg"
        generate_thumbnail(
            vp,
            [],
            title,
            out_jpg,
            crop_bottom_pct=(float(crop_bottom_pct or 0) / 100.0) if crop_remove_hardsub else 0.14,
            crop_top_pct=(float(crop_top_pct or 0) / 100.0) if crop_remove_hardsub else 0.0,
            black_bars=bool(thumb_black_bars),
            bar_top_text=thumb_bar_top_text,
            bar_bottom_text=thumb_bar_bottom_text,
            timestamp_sec=float(ts_sec or 10.0),
        )
        return str(out_jpg), _spinner_html(f"Đã cập nhật Thumbnail tại giây {float(ts_sec):.1f}s!", state="done")
    except Exception as exc:
        return gr.update(), _spinner_html(f"Lỗi đổi khung hình Thumbnail: {exc}", state="warn")


def _pick_save_path_native(default_filename: str) -> Optional[str]:
    """Open native OS Save File dialog (Windows Explorer) so user chooses where to save."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.asksaveasfilename(
            title="Chọn thư mục & tên file để lưu Video Review",
            initialfile=default_filename,
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4"), ("All files", "*.*")],
        )
        root.destroy()
        return chosen or None
    except Exception:
        return None


def confirm_and_save_video(video_path_str: Optional[str], staging_dir_str: str, movie_title: str):
    if not video_path_str or not Path(video_path_str).exists():
        return _spinner_html("Không tìm thấy file video xem trước để lưu.", state="err"), gr.update()

    src_mp4 = Path(video_path_str)
    chosen = _pick_save_path_native(src_mp4.name)
    if not chosen:
        return _spinner_html(
            "Bạn đã đóng hộp thoại chọn thư mục — video vẫn đang giữ ở bản xem trước.", state="warn"
        ), gr.update(visible=True)

    dest_mp4 = Path(chosen)
    dest_mp4.parent.mkdir(parents=True, exist_ok=True)
    if dest_mp4.resolve() != src_mp4.resolve():
        shutil.copy2(src_mp4, dest_mp4)

    # Copy accompanying metadata, thumbnail, and subtitles into the same chosen folder
    base_stem = dest_mp4.stem
    stage_dir = Path(staging_dir_str) if staging_dir_str else src_mp4.parent
    if (stage_dir / "thumbnail.jpg").exists():
        shutil.copy2(stage_dir / "thumbnail.jpg", dest_mp4.parent / f"{base_stem}_thumbnail.jpg")
    if (stage_dir / "metadata.txt").exists():
        shutil.copy2(stage_dir / "metadata.txt", dest_mp4.parent / f"{base_stem}_metadata.txt")
    for item in [*stage_dir.glob(f"{src_mp4.stem}.*"), *document_paths(stage_dir / src_mp4.name)[1:]]:
        if item.is_file() and item.suffix.lower() in {".srt", ".txt", ".csv"}:
            dest = dest_mp4.parent / (base_stem + item.name[len(src_mp4.stem) :])
            if dest.resolve() != item.resolve():
                shutil.copy2(item, dest)

    # Open Windows Explorer highlighting the newly saved video
    if sys.platform.startswith("win"):
        try:
            subprocess.Popen(["explorer", "/select,", str(dest_mp4)])
        except Exception:
            pass

    return (
        _spinner_html(f"Đã lưu video & phụ đề/metadata tại: {dest_mp4}", state="done"),
        gr.update(visible=False),
    )


def discard_preview_video(staging_dir_str: str):
    if staging_dir_str:
        path = Path(staging_dir_str).resolve()
        if path.parent == Path(tempfile.gettempdir()).resolve() and path.name.startswith("autoreview_stage_"):
            shutil.rmtree(path, ignore_errors=True)
    return (
        "",
        None,
        None,
        None,
        gr.update(value="", visible=False),
        gr.update(visible=False),
        _spinner_html("Đã hủy bỏ video tạm (không lưu vào máy).", state="warn"),
    )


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
@keyframes eqBounce {
  0%, 100% { height: 8px; opacity: 0.5; }
  50% { height: 26px; opacity: 1; }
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

/* Confirmation & Warning Box */
.confirm-card {
  background: linear-gradient(135deg, rgba(30, 41, 59, 0.96), rgba(15, 23, 42, 0.98));
  border: 1px solid rgba(245, 158, 11, 0.55);
  border-radius: 12px;
  padding: 14px 16px;
}
.confirm-title {
  font-size: 15px;
  font-weight: 700;
  color: #fbbf24;
  margin-bottom: 8px;
}
.confirm-meta {
  font-size: 13px;
  color: #cbd5e1;
  line-height: 1.6;
  margin-bottom: 10px;
}
.warn-item {
  background: rgba(245, 158, 11, 0.1);
  border-left: 3px solid #f59e0b;
  padding: 8px 10px;
  border-radius: 6px;
  font-size: 13px;
  color: #fde68a;
  margin-top: 6px;
}

/* Beautiful Processing Loader Card */
.processing-card {
  background: linear-gradient(135deg, rgba(15, 23, 42, 0.96), rgba(22, 33, 56, 0.96));
  border: 1px solid rgba(56, 189, 248, 0.45);
  border-radius: 14px;
  padding: 16px 18px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  box-shadow: 0 8px 28px rgba(56, 189, 248, 0.14);
}
.processing-left {
  display: flex;
  align-items: center;
  gap: 14px;
}
.big-loader {
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  border: 3.5px solid rgba(56, 189, 248, 0.2);
  border-top-color: #38bdf8;
  border-right-color: #f59e0b;
  border-radius: 50%;
  animation: spin 0.85s linear infinite;
}
.processing-title {
  font-size: 15.5px;
  font-weight: 700;
  color: #f8fafc;
}
.processing-sub {
  font-size: 12.5px;
  color: #94a3b8;
  margin-top: 3px;
}
.eq-bars {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 28px;
}
.eq-bars span {
  display: block;
  width: 4px;
  background: linear-gradient(180deg, #38bdf8, #f59e0b);
  border-radius: 3px;
  animation: eqBounce 0.9s ease-in-out infinite;
}
.eq-bars span:nth-child(2) { animation-delay: 0.15s; }
.eq-bars span:nth-child(3) { animation-delay: 0.3s; }
.eq-bars span:nth-child(4) { animation-delay: 0.45s; }
.eq-bars span:nth-child(5) { animation-delay: 0.6s; }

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
.status-warn {
  background: rgba(245, 158, 11, 0.14);
  border: 1px solid rgba(245, 158, 11, 0.45);
  color: #fcd34d;
}
.status-err {
  background: rgba(239, 68, 68, 0.14);
  border: 1px solid rgba(239, 68, 68, 0.45);
  color: #fca5a5;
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
button.stop {
  background: linear-gradient(135deg, #ef4444, #b91c1c) !important;
  border: none !important;
  color: #ffffff !important;
  min-height: 46px !important;
  border-radius: 10px !important;
  font-weight: 700 !important;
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


.seo-card {
  background: linear-gradient(135deg, rgba(18, 25, 40, 0.96), rgba(12, 18, 32, 0.98));
  border: 1px solid #2b3b55;
  border-left: 4px solid #ec4899;
  border-radius: 12px;
  padding: 14px 16px;
  margin-top: 6px;
}
.seo-header { font-size: 14.5px; font-weight: 700; color: #f472b6; margin-bottom: 10px; }
.seo-section { margin-bottom: 10px; }
.seo-label { font-size: 12.5px; font-weight: 600; color: #94a3b8; margin-bottom: 4px; }
.seo-list { margin: 0 0 0 18px; padding: 0; color: #f8fafc; font-size: 13px; line-height: 1.55; }
.seo-text { font-size: 13px; color: #e2e8f0; line-height: 1.5; }
.seo-code {
  background: #090d16;
  border: 1px solid #223047;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 12.5px;
  color: #38bdf8;
  word-break: break-word;
  user-select: all;
}

.hidden-ctrl { display: none !important; }

/* Mobile Responsive Adjustments */
@media (max-width: 768px) {
  .gradio-container { padding: 8px !important; }
  .hero-header { padding: 12px 14px; }
  .hero-title { font-size: 18px; }
  .gr-row { flex-direction: column !important; gap: 10px !important; }
  button.primary, button.secondary, button.stop { width: 100% !important; font-size: 14px !important; }
  .eta-card { font-size: 12px; padding: 9px 12px; }
}

/* Subi v4.5 Studio Teal & Quick Toolbar Styling */
.studio-card {
  background: #101726;
  border: 1px solid #223047;
  border-radius: 12px;
  padding: 12px 14px;
}
.quick-tool-grid {
  display: grid !important;
  grid-template-columns: repeat(5, minmax(0, 1fr)) !important;
  gap: 6px !important;
}
.quick-tool-grid > * {
  min-width: 0 !important;
  width: 100% !important;
}
.quick-tool-grid button {
  min-height: 38px !important;
  font-size: 12px !important;
  padding: 5px 4px !important;
  border-radius: 8px !important;
  background: #141e30 !important;
  border: 1px solid #263650 !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
.quick-tool-grid button:hover {
  border-color: #14b8a6 !important;
  color: #5eead4 !important;
}
.teal-btn button.primary, button.teal-auto {
  background: linear-gradient(135deg, #14b8a6, #0284c7) !important;
  color: #04131c !important;
  font-weight: 800 !important;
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

CUSTOM_CSS += """
.timeline-toolbar { align-items: center; }
.timeline-inspector { border: 1px solid var(--border-color-primary); border-radius: 12px; padding: .85rem; }
.sentence-table { overflow-x: auto; }
.mobile-review-nav { display: none !important; }
.timeline-workspace video { width: 100%; max-height: 55vh; object-fit: contain; background: #0b1222; }
@media (max-width: 690px) {
  .mobile-review-nav { display: flex !important; }
  .timeline-workspace, .timeline-toolbar { flex-direction: column; }
  .timeline-workspace > *, .timeline-toolbar > * { width: 100%; min-width: 0 !important; }
  .timeline-workspace video { max-height: 45vh; }
  .sentence-table { max-width: 100%; }
}
"""

CUSTOM_CSS += """
.hero-header {display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px}
.hero-badges {margin:0 !important}
.status-area:not(:has(.status-pill)) {padding:0!important; min-height:0!important;border:0!important}
.main-actions button {min-height:46px !important}
.quick-tool-grid button {white-space:normal!important;line-height:1.35!important}
@media(max-width:690px) {
.gradio-container {padding:9px!important}
.hero-header {padding:6px 10px!important}
.hero-badges {display:none !important}
.main-actions,.mobile-review-nav {display:grid!important;grid-template-columns:1fr 1fr!important;gap:7px!important}
.main-actions button,.mobile-review-nav button {min-width:0!important; font-size:13px!important;padding:5px 4px!important;line-height:1.3!important}
.estimate-zone {padding:0 !important}
.eta-card {padding:9px!important;line-height:1.45!important}
.eta-card > span:not(:first-child) {display:none!important}
}
"""
with gr.Blocks(title="Auto Review Studio 3") as demo:
    pending_action_state = gr.State("")
    staging_dir_state = gr.State("")
    last_script_style_state = gr.State("")

    gr.HTML(
        """
        <div class="hero-header">
          <div class="hero-title">Auto Review Studio 3</div>
          <div class="hero-badges"><span class="hero-badge">Theo từng câu</span><span class="hero-badge">SRT riêng</span><span class="hero-badge amber">1–20 video</span></div>
        </div>
        """
    )

    # Top Global Action Bar + ETA
    eta_banner = gr.HTML(
        elem_classes="estimate-zone",
        value=estimate_eta_html(
            None,
            "",
            "🤖 Theo mạch truyện và lời đọc",
            60,
            6.0,
            False,
            0.20,
            True,
            os.getenv("OMNIVOICE_MODE", "gemini_tts"),
            "base",
            None,
        ),
    )

    with gr.Row(visible=True, elem_classes="main-actions") as action_row:
        btn_all = gr.Button("Tạo nhanh bản nháp", variant="primary", scale=2)
        btn_script = gr.Button("Viết kịch bản", variant="secondary", scale=1)
        btn_render = gr.Button("Dựng từ kịch bản", variant="secondary", scale=1)
        btn_top_clean = gr.Button("Dọn tệp tạm", variant="secondary", scale=0)

    with gr.Group(visible=False) as confirm_box:
        confirm_summary_html = gr.HTML()
        with gr.Row():
            btn_confirm_run = gr.Button("✅ Xác nhận & Bắt đầu chạy", variant="primary")
            btn_back_edit = gr.Button("↩️ Quay lại chỉnh sửa", variant="secondary")

    with gr.Group(visible=False) as processing_box:
        processing_card_html = gr.HTML(value=_processing_card_html())
        btn_cancel_run = gr.Button("🛑 Hủy tạo video ngay lập tức", variant="stop")

    status_box = gr.HTML(value="", elem_classes="status-area")

    # =========================================================
    # 4 TOP-LEVEL STUDIO TABS: LÀM VIDEO | KẾT QUẢ | CÔNG CỤ | CÀI ĐẶT
    # =========================================================
    with gr.Row(elem_classes="mobile-review-nav"):
        btn_mobile_timeline = gr.Button("Mở Timeline", variant="secondary", size="sm")
        btn_mobile_batch = gr.Button("Mở Hàng đợi", variant="secondary", size="sm")

    with gr.Tabs() as main_tabs:
        # -----------------------------------------------------
        # TAB 1: LÀM VIDEO (5 BƯỚC + PREVIEW & 10 NÚT NHANH)
        # -----------------------------------------------------
        with gr.Tab("🎬 LÀM VIDEO", id="tab_make"):
            with gr.Tabs() as step_tabs:
                # BƯỚC 1: PHIM & THIẾT LẬP
                with gr.Tab("1. Phim & Thiết lập", id="step_1"):
                    with gr.Row():
                        # CỘT TRÁI: PHIM & LÀM VIDEO
                        with gr.Column(scale=1):
                            with gr.Group(elem_classes=["studio-card"]):
                                gr.Markdown("### 🎞️ PHIM & PHỤ ĐỀ GỐC")
                                local_path = gr.Textbox(
                                    label="Đường dẫn video trên máy", placeholder=r"D:\Movies\Phim.mp4"
                                )
                                uploaded_video = gr.File(
                                    label="Hoặc kéo & thả video vào đây (.mp4, .mkv, .avi, .mov)",
                                    file_types=["video"],
                                )
                                with gr.Row():
                                    movie_title = gr.Textbox(
                                        label="Tên phim / Chủ đề", value="Phim Review", scale=3
                                    )
                                    btn_use_filename = gr.Button("📄 Dùng tên file", size="sm", scale=1)
                                with gr.Row():
                                    source_srt_file = gr.File(
                                        label="File .srt gốc (nếu có sẵn)", file_types=[".srt"], scale=2
                                    )
                                    whisper_model = gr.Dropdown(
                                        [
                                            ("Whisper base (Nhanh ~140MB)", "base"),
                                            ("Whisper large-v3-turbo (Chuẩn ~1.62GB)", "large-v3-turbo"),
                                        ],
                                        value="base",
                                        label="Nhận dạng thoại (khi không có SRT)",
                                        visible=True,
                                        scale=2,
                                    )

                            with gr.Group(elem_classes=["studio-card"]):
                                gr.Markdown("### ⚙️ LÀM VIDEO & MẪU CÀI ĐẶT")
                                with gr.Row():
                                    preset_dropdown = gr.Dropdown(
                                        choices=list_presets(), label="Mẫu cài đặt", value=None, scale=2
                                    )
                                    preset_name_box = gr.Textbox(
                                        label="Tên mẫu mới", placeholder="Tiên hiệp 1080p", scale=2
                                    )
                                    btn_save_preset = gr.Button("💾 Lưu", size="sm", scale=1)
                                    btn_load_preset = gr.Button("📂 Nạp", size="sm", scale=1)
                                    btn_del_preset = gr.Button("🗑️", size="sm", scale=0)

                                duration_mode = gr.Radio(
                                    ["🤖 Theo mạch truyện và lời đọc", "🎚️ Tùy chỉnh phút"],
                                    value="🤖 Theo mạch truyện và lời đọc",
                                    label="Độ dài video cắt",
                                )
                                with gr.Row():
                                    with gr.Column(visible=True, scale=1, elem_classes=[]) as auto_dur_col:
                                        # Preserve V2 preset positions. No retention percentage is sent to the writer.
                                        coverage_pct = gr.Number(value=60, visible=False)
                                        gr.Markdown(
                                            "**Nhịp kể linh hoạt**  \nChọn ý theo diễn biến, căn hình theo lời đọc."
                                        )
                                    with gr.Column(
                                        visible=True, scale=1, elem_classes=["hidden-ctrl"]
                                    ) as manual_dur_col:
                                        duration_min = gr.Slider(
                                            1, 90, value=6, step=0.5, label="Thời lượng thủ công (phút)"
                                        )
                                    primary_lang = gr.Dropdown(
                                        ["vi", "en", "zh", "ja", "ko"], value="vi", label="Ngôn ngữ chính"
                                    )

                                with gr.Row():
                                    content_type = gr.Dropdown(
                                        choices=CONTENT_TYPE_CHOICES,
                                        value="movie_review",
                                        label="Thể loại nội dung",
                                        info="Chọn tự nhận diện để điều chỉnh cách kể theo từng đoạn phim.",
                                    )
                                    review_style = gr.Dropdown(
                                        [
                                            ("Kể chuyện cuốn hút (Storyteller)", "storyteller"),
                                            ("Ngắn gọn, súc tích (Concise)", "concise"),
                                            ("Hài hước, châm biếm (Witty)", "witty"),
                                            ("Phân tích chiều sâu (Deep Analysis)", "deep_analysis"),
                                        ],
                                        value="storyteller",
                                        label="Kiểu kể chuyện",
                                    )
                                story_adherence = gr.Slider(
                                    1,
                                    10,
                                    value=10,
                                    step=1,
                                    label="🎯 Độ bám phim (8–10: kể sát diễn biến; 1–4: bình luận nhiều)",
                                )

                                with gr.Row():
                                    ov_mode = gr.Radio(
                                        [
                                            ("Edge · dự phòng", "edge_tts"),
                                            ("Gemini TTS", "gemini_tts"),
                                            ("OpenAI Voice", "openai_tts"),
                                            ("ElevenLabs", "elevenlabs_tts"),
                                            ("Piper TTS (Offline)", "piper_tts"),
                                            ("OmniVoice Clone", "local"),
                                            ("API Server", "api"),
                                        ],
                                        value=os.getenv("OMNIVOICE_MODE", "gemini_tts"),
                                        label="Giọng đọc",
                                    )
                                    voice_speed = gr.Slider(0.7, 1.6, value=1.12, step=0.02, label="Tốc độ đọc")
                                edge_voice_choice = gr.Dropdown(
                                    [("Nam Minh · Edge", "vi-VN-NamMinhNeural")],
                                    value="vi-VN-NamMinhNeural",
                                    label="Chọn giọng Edge-TTS",
                                    visible=(os.getenv("OMNIVOICE_MODE", "gemini_tts") == "edge_tts"),
                                )
                                gemini_tts_voice = gr.Dropdown(
                                    [
                                        ("Kore (Trầm, rõ ràng)", "Kore"),
                                        ("Puck (Nhanh, trẻ trung)", "Puck"),
                                        ("Charon (Nam trầm sâu)", "Charon"),
                                        ("Fenrir (Mạnh mẽ, kịch tính)", "Fenrir"),
                                        ("Aoede (Nữ truyền cảm)", "Aoede"),
                                        ("Leda (Nữ nhẹ nhàng)", "Leda"),
                                        ("Orus (Nam chững chạc)", "Orus"),
                                        ("Zephyr (Tự nhiên, sáng)", "Zephyr"),
                                    ],
                                    value=os.getenv("GEMINI_TTS_VOICE", "Charon"),
                                    label="Chọn giọng Gemini TTS (dùng chung Gemini API Key)",
                                    visible=(os.getenv("OMNIVOICE_MODE", "gemini_tts") == "gemini_tts"),
                                )
                                piper_model_box = gr.Textbox(
                                    value=os.getenv("PIPER_MODEL", "vi_VN-vais1000-medium"),
                                    label="Model Piper TTS (Offline CPU — tên model hoặc đường dẫn .onnx)",
                                    placeholder="vi_VN-vais1000-medium",
                                    visible=(os.getenv("OMNIVOICE_MODE", "gemini_tts") == "piper_tts"),
                                )
                                with gr.Group(
                                    visible=os.getenv("OMNIVOICE_MODE")
                                    in ("gemini_tts", "openai_tts", "elevenlabs_tts")
                                ) as cloud_settings:
                                    cloud_model = gr.Textbox(
                                        label="Model giọng đọc (tùy chọn)",
                                        placeholder="Mặc định theo dịch vụ hoặc .env",
                                    )
                                    cloud_voice = gr.Textbox(
                                        label="Tên giọng OpenAI / Voice ID ElevenLabs",
                                        visible=os.getenv("OMNIVOICE_MODE") != "gemini_tts",
                                        placeholder="OpenAI: marin · ElevenLabs: nhập Voice ID",
                                    )
                                    cloud_key = gr.Textbox(
                                        label="API key cho giọng đọc (tùy chọn nếu đã cấu hình .env)",
                                        type="password",
                                    )
                                with gr.Row():
                                    orig_vol = gr.Slider(0.0, 0.5, value=0.0, step=0.02, label="Âm lượng gốc")
                                    bgm_vol = gr.Slider(0.0, 0.5, value=0.10, step=0.02, label="Âm lượng nhạc nền")
                                    audio_enhance_preset = gr.Dropdown(
                                        choices=[
                                            ("Lọc giọng sạch (Clean Speech)", "clean_speech"),
                                            ("Tăng độ rõ giọng (Voice Clarity)", "voice_clarity"),
                                            ("Kiểu Podcast", "podcast"),
                                            ("Khử nhiễu mạnh", "noise_reduce"),
                                            ("Chỉ chuẩn hóa âm lượng", "normalize_only"),
                                        ],
                                        value="clean_speech",
                                        label="Xử lý giọng đọc",
                                    )

                        # CỘT PHẢI: XEM TRƯỚC & 10 NÚT CÔNG CỤ NHANH
                        with gr.Column(scale=1):
                            with gr.Group(elem_classes=["studio-card"]):
                                gr.Markdown("### 🖥️ XEM TRƯỚC VÀ CÔNG CỤ NHANH")
                                source_preview_video = gr.Video(label="Xem trước phim nguồn", interactive=False)
                                live_effect_preview = gr.Image(
                                    label="👁️ Khung hình xem trước hiệu ứng (Crop / Phủ mờ / Màu / Dải đen)",
                                    visible=False,
                                )
                                btn_preview_effect = gr.Button(
                                    "👁️ Áp dụng & Xem thử hiệu ứng lên khung hình ngay", size="sm"
                                )
                                with gr.Row(elem_classes=["quick-tool-grid"]):
                                    qt_ratio = gr.Button("📐 Tỷ lệ")
                                    qt_crop = gr.Button("✂️ Crop Sub")
                                    qt_blur = gr.Button("💧 Phủ mờ")
                                    qt_logo = gr.Button("🚫 Logo/Chữ")
                                    qt_bars = gr.Button("⬛ Dải đen")
                                with gr.Row(elem_classes=["quick-tool-grid"]):
                                    qt_color = gr.Button("🎨 Màu")
                                    qt_text = gr.Button("📝 Chữ Intro/Outro")
                                    qt_qc = gr.Button("🧹 Xóa QC")
                                    qt_chars = gr.Button("👥 Nhân vật")
                                    qt_frame = gr.Button("🖼️ Khung hình")

                            # Panels mở nhanh khi bấm 10 nút trên
                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_ratio:
                                aspect_ratio = gr.Dropdown(
                                    [
                                        "16:9 Ngang (YouTube 1080p)",
                                        "9:16 Dọc (TikTok / Shorts)",
                                        "16:9 Ngang · 720p nhanh",
                                        "9:16 Dọc · 720p nhanh",
                                    ],
                                    value="16:9 Ngang (YouTube 1080p)",
                                    label="📐 Tỷ lệ khung hình",
                                )
                                smart_face_reframe = gr.Checkbox(
                                    label="Cắt dọc theo khuôn mặt · tắt để giữ toàn cảnh trên nền mờ", value=False
                                )

                            with gr.Group(visible=True, elem_classes=["studio-card"]) as panel_crop:
                                crop_remove_hardsub = gr.Checkbox(
                                    label="Dò và cắt vùng phụ đề gốc · để cả hai thanh ở 0 để tự dò", value=True
                                )
                                with gr.Row() as crop_pct_row:
                                    crop_bottom_pct = gr.Slider(0, 30, value=0, step=1, label="Cắt đáy (%)")
                                    crop_top_pct = gr.Slider(0, 20, value=0, step=1, label="Cắt trên (%)")
                                    btn_detect_sub = gr.Button("🔍 Tự dò vùng Sub", size="sm")

                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_blur:
                                blur_hardsub = gr.Checkbox(label="💧 Làm mờ thêm dải đáy (boxblur)", value=False)

                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_logo:
                                delogo_rect = gr.Textbox(
                                    label="🚫 Xóa logo góc (x=..:y=..:w=..:h=..)",
                                    placeholder="x=20:y=20:w=160:h=60",
                                )

                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_bars:
                                thumb_black_bars = gr.Checkbox(
                                    label="⬛ Thêm Dải đen trên/dưới + Chữ trên dải cho Thumbnail", value=False
                                )
                                with gr.Row():
                                    thumb_bar_top_text = gr.Textbox(
                                        label="Chữ dải trên ({movie_title} tự đổi tên phim)",
                                        value="Review Phim: {movie_title}",
                                    )
                                    thumb_bar_bottom_text = gr.Textbox(
                                        label="Chữ dải dưới", placeholder="TÓM TẮT TRỌN BỘ"
                                    )
                                with gr.Row():
                                    btn_save_thumb_preset = gr.Button("💾 Lưu mẫu ảnh bìa", size="sm")
                                    btn_load_thumb_preset = gr.Button("📂 Nạp mẫu ảnh bìa", size="sm")

                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_color:
                                with gr.Row():
                                    color_grade_anti_cid = gr.Checkbox(
                                        label="🎨 Bật chỉnh màu & độ nét nhẹ", value=True
                                    )
                                    color_preset = gr.Dropdown(
                                        choices=[
                                            ("Tùy chỉnh theo thanh trượt", "custom"),
                                            ("Cinematic Warm (Ấm điện ảnh)", "cinematic_warm"),
                                            ("Cinematic Cool (Lạnh công nghệ)", "cinematic_cool"),
                                            ("Moody Dark (Kịch tính tối)", "moody_dark"),
                                            ("Bright Clean (Sáng rõ)", "bright_clean"),
                                            ("Vintage Film (Hoài cổ)", "vintage_film"),
                                            ("High Contrast (Tương phản cao)", "high_contrast"),
                                        ],
                                        value="custom",
                                        label="Preset màu (OpenMontage)",
                                    )
                                with gr.Row():
                                    color_brightness = gr.Slider(-0.20, 0.20, value=0.0, step=0.01, label="Độ sáng")
                                    color_contrast = gr.Slider(
                                        0.80, 1.30, value=1.04, step=0.01, label="Tương phản"
                                    )
                                    color_saturation = gr.Slider(
                                        0.70, 1.50, value=1.08, step=0.02, label="Độ rực màu"
                                    )
                                with gr.Row():
                                    color_sharpness = gr.Slider(0.0, 1.2, value=0.35, step=0.05, label="Độ nét")
                                    color_vignette = gr.Checkbox(label="Tối góc nhẹ", value=False)
                                    btn_reset_color = gr.Button("🔄 Mặc định", size="sm")

                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_text:
                                with gr.Row():
                                    intro_card = gr.Checkbox(label="Chèn Intro Title Card (3s)", value=False)
                                    outro_card = gr.Checkbox(label="Chèn Outro CTA (4s)", value=False)
                                    title_badge_overlay = gr.Checkbox(
                                        label="🏷️ Hiện tên phim góc trên (4s đầu)", value=False
                                    )
                                outro_cta_text = gr.Textbox(
                                    label="Nội dung Outro CTA",
                                    value="Đừng quên LIKE, SHARE & SUBSCRIBE để đón xem video mới nhất!",
                                    visible=True,
                                )

                            with gr.Group(visible=True, elem_classes=["studio-card"]) as panel_qc:
                                with gr.Row():
                                    ad_skip_mode = gr.Radio(
                                        [
                                            ("Tắt", "off"),
                                            ("Dò theo nội dung đầu và cuối phim", "auto"),
                                            ("Thủ công (mốc giây)", "manual"),
                                        ],
                                        value="auto",
                                        label="Trailer, nhạc mở đầu và giới thiệu tập sau",
                                    )
                                    ad_skip_pill = gr.HTML(value=_ad_skip_pill_html("auto", ""))
                                with gr.Row():
                                    ad_skip_ranges = gr.Textbox(
                                        label="Mốc giây cần bỏ/che (vd: 0-15, 1140-1200)",
                                        placeholder="0-15, 1140-1200",
                                        visible=False,
                                    )
                                    ad_skip_action = gr.Radio(
                                        [("Cắt bỏ đoạn", "cut"), ("Che chữ dải đáy", "blur")],
                                        value="cut",
                                        label="Cách xử lý mốc QC",
                                        visible=False,
                                    )

                            with gr.Group(visible=True, elem_classes=["studio-card"]) as panel_chars:
                                use_char_roster = gr.Checkbox(
                                    label="👥 Bật Bảng Nhân Vật & Xưng Hô (ưu tiên tên đã xác nhận)", value=False
                                )
                                char_roster_df = gr.Dataframe(
                                    headers=["Tên nhân vật", "Vai trò / Mối quan hệ"],
                                    datatype=["str", "str"],
                                    row_count=4,
                                    column_count=(2, "fixed"),
                                    interactive=True,
                                    visible=False,
                                    value=[["", ""], ["", ""], ["", ""], ["", ""]],
                                )

                            with gr.Group(visible=False, elem_classes=["studio-card"]) as panel_frame:
                                with gr.Row():
                                    anti_cid = gr.Checkbox(label="Cắt thêm 5% viền", value=False)
                                    mirror_flip = gr.Checkbox(label="🪞 Lật gương ngang (hflip)", value=False)
                                    ken_burns = gr.Checkbox(label="🎥 Ken Burns (Zoom/Pan)", value=False)
                                with gr.Row():
                                    elastic_av_sync = gr.Checkbox(
                                        label="⏱️ Co giãn tốc độ hình (±15%) khớp giọng đọc", value=True
                                    )
                                    auto_h264_proxy = gr.Checkbox(
                                        label="⚡ Tự tạo bản H.264 nếu phim AV1/VP9", value=True
                                    )
                                with gr.Row():
                                    speed_factor = gr.Slider(0.95, 1.15, value=1.0, step=0.01, label="Tốc độ hình")
                                    pitch_shift = gr.Slider(0.92, 1.08, value=1.02, step=0.01, label="Pitch nền")
                                    xfade_sec = gr.Slider(
                                        0.0, 0.8, value=0, step=0.05, label="Xfade (s)", visible=False
                                    )

                # BƯỚC 2: CẮT VIDEO
                with gr.Tab("2. Cắt video", id="step_2"):
                    gr.Markdown("#### ✂️ Quản lý & Xem các cảnh Highlight tuân thủ ≤14s & cách nhau ≥8s")
                    with gr.Row():
                        max_clip_sec = gr.Slider(4, 14, value=14, step=0.5, label="Tối đa/cảnh (≤14s)")
                        min_gap_sec = gr.Slider(8, 20, value=8, step=0.5, label="Cách nhau (≥8s)")
                    clips_table = gr.Dataframe(
                        headers=["#", "Start", "End", "Dur", "Score", "Vision / Lý do"], interactive=False
                    )

                # BƯỚC 3: LỜI BÌNH
                with gr.Tab("3. Lời bình", id="step_3"):
                    gr.Markdown(
                        "#### Duyệt kịch bản\nChỉ nội dung trong **Lời đọc sạch** được gửi tới giọng đọc. Mở Timeline để sửa từng câu và đổi cảnh."
                    )
                    clean_textbox = gr.Textbox(label="A · Lời đọc sạch", interactive=False, lines=10, max_lines=25)
                    script_documents = gr.File(
                        label="Tải lời đọc, bảng dựng CSV và phiếu kiểm tra",
                        file_count="multiple",
                        interactive=False,
                    )
                    with gr.Accordion("C · Tên nhân vật và các chi tiết cần đối chiếu", open=False):
                        review_checks = gr.Textbox(
                            label="Kiểm tra bản thảo", lines=7, max_lines=20, interactive=False
                        )
                    gr.Markdown(
                        "Bảng dựng ở đây là bản dự kiến. Khi xuất video, ứng dụng sẽ tính lại mốc theo giọng đã đo và xuất SRT rời."
                    )
                    with gr.Accordion("Sửa kịch bản JSON nâng cao", open=False):
                        gr.Markdown(
                            "Sửa nội dung trong **narration_text**. Giữ nguyên mã đoạn và mã cảnh. Cập nhật lại Timeline khi sửa xong."
                        )
                        script_editor = gr.Code(label="script.json", language="json", lines=18, interactive=True)
                    script_editor.change(
                        preview_script_docs,
                        inputs=[staging_dir_state, script_editor],
                        outputs=[clean_textbox, script_documents, review_checks],
                        trigger_mode="always_last",
                        show_progress="hidden",
                    )

                # BƯỚC 4: TẠO GIỌNG
                with gr.Tab("4. Tạo giọng", id="step_4"):
                    gr.Markdown("#### 🎙️ Cấu hình Giọng đọc chi tiết, Clone giọng mẫu & Nhạc nền")
                    pause_ms = gr.Slider(
                        0, 400, value=20, step=10, label="Ngắt nhịp giữa câu (ms — 10-30ms đọc liên tục như mẫu)"
                    )
                    with gr.Group(
                        visible=os.getenv("OMNIVOICE_MODE", "gemini_tts") in ("local", "api")
                    ) as clone_group:
                        with gr.Row():
                            clone_steps = gr.Slider(16, 56, value=32, step=4, label="Độ chi tiết Clone (num_step)")
                            preprocess_ref = gr.Checkbox(label="Làm sạch bản thu và giữ nguyên câu mẫu", value=True)
                        ov_api_url = gr.Textbox(
                            label="API URL",
                            value=os.getenv("OMNIVOICE_API_URL", "http://localhost:8000"),
                            visible=(os.getenv("OMNIVOICE_MODE", "gemini_tts") == "api"),
                        )
                        ref_audio = gr.Audio(
                            label="Thu hoặc tải giọng của bạn · 5–12 giây, một người nói",
                            sources=["upload", "microphone"],
                            type="filepath",
                        )
                        sample_quality = gr.Markdown()
                        ref_audio.change(voice_report, [ref_audio], [sample_quality])
                        ref_text = gr.Textbox(
                            label="Transcript giọng chính", value=os.getenv("OMNIVOICE_REF_TEXT") or ""
                        )
                        instruct = gr.Textbox(
                            label="Mô tả giọng cho API",
                            value=os.getenv("OMNIVOICE_INSTRUCT", "male, low pitch, young adult"),
                        )
                    test_line = gr.Textbox(
                        label="Câu thử giọng",
                        value="Minh vừa bước qua cửa thì khựng lại. Chiếc chìa khóa vẫn nằm nguyên trên bàn.",
                    )
                    test_voice_button = gr.Button("Nghe thử cấu hình hiện tại")
                    test_voice_status = gr.Markdown()
                    test_voice_audio = gr.Audio(label="Bản đọc thử", interactive=False)
                    multi_voice = gr.Checkbox(
                        label="Bật Đa Giọng (2 MC tung hứng / chuyển giọng theo đoạn)", value=False
                    )
                    with gr.Group(visible=False) as mc2_group:
                        ref_audio_2 = gr.Audio(label="Giọng Clone phụ #2 (mc_2)", type="filepath")
                        ref_text_2 = gr.Textbox(label="Transcript giọng phụ #2", value="")
                    bgm_file = gr.Audio(label="Nhạc nền BGM", type="filepath")

                # BƯỚC 5: DỰNG VIDEO
                with gr.Tab("5. Dựng video", id="step_5"):
                    gr.Markdown(
                        "#### 🎬 Sẵn sàng dựng video! Bấm nút **Tạo nhanh bản nháp** hoặc **Dựng từ kịch bản** ở thanh trên cùng, sau đó xem kết quả tại tab **📁 KẾT QUẢ**."
                    )

        # -----------------------------------------------------
        # TAB 2: KẾT QUẢ (VIDEO + THUMBNAIL PICKER + SEO YOUTUBE)
        # -----------------------------------------------------
        timeline_panel = TimelinePanel()

        with gr.Tab("📁 KẾT QUẢ", id="tab_results"):
            with gr.Tabs():
                with gr.Tab("🎬 Video Hoàn Chỉnh"):
                    video_out = gr.Video(label="Xem trước Video Hoàn Chỉnh (.mp4)")
                    with gr.Row(visible=False) as save_confirm_row:
                        btn_confirm_save = gr.Button("💾 Xác nhận & Lưu video vào máy", variant="primary")
                        btn_discard_video = gr.Button("🗑️ Hủy bỏ video này", variant="secondary")
                with gr.Tab("🖼️ Ảnh bìa gợi ý"):
                    thumb_out = gr.Image(label="Thumbnail Viral (.jpg — Chỉ lưu khi bạn xác nhận lưu video)")
                    with gr.Row():
                        thumb_ts_picker = gr.Number(
                            value=15.0, minimum=0.0, label="Giây lấy khung hình khác trên video gốc"
                        )
                        btn_repick_thumb = gr.Button("🖼️ Đổi khung hình Thumbnail", size="sm")
                with gr.Tab("📈 SEO YouTube & File phụ đề"):
                    seo_preview_html = gr.HTML(visible=False)
                    files_out = gr.File(
                        label="Tải MP4, SRT, lời đọc, bảng dựng và phiếu kiểm tra", file_count="multiple"
                    )

        # -----------------------------------------------------
        # TAB 3: CÔNG CỤ (GHÉP VIDEO | GIỌNG NÓI | CẮT VIDEO | DỌN DẸP)
        # -----------------------------------------------------
        with gr.Tab("🧰 CÔNG CỤ", id="tab_tools"):
            with gr.Tabs():
                with gr.Tab("🎬 Ghép video"):
                    tool_merge_files = gr.File(
                        label="Chọn các video cần ghép (theo thứ tự)", file_count="multiple", file_types=["video"]
                    )
                    with gr.Row():
                        tool_merge_res = gr.Dropdown(
                            ["16:9 FullHD (1920x1080)", "9:16 Dọc (1080x1920)"],
                            value="16:9 FullHD (1920x1080)",
                            label="Độ phân giải chuẩn",
                        )
                        tool_merge_fps = gr.Slider(24, 60, value=30, step=6, label="FPS")
                    btn_tool_merge = gr.Button("🎬 GHÉP VIDEO NGAY", variant="primary")
                    tool_merge_status = gr.Markdown()
                    tool_merge_out = gr.Video(label="Video sau khi ghép")

                with gr.Tab("🎙️ Giọng nói & Clone"):
                    tool_tts_text = gr.Textbox(
                        label="Văn bản cần đọc", lines=6, placeholder="Dán kịch bản hoặc đoạn văn cần đọc..."
                    )
                    with gr.Row():
                        tool_tts_mode = gr.Dropdown(
                            [
                                ("Edge-TTS", "edge_tts"),
                                ("Gemini", "gemini_tts"),
                                ("OpenAI", "openai_tts"),
                                ("ElevenLabs", "elevenlabs_tts"),
                                ("Piper", "piper_tts"),
                                ("OmniVoice Clone", "local"),
                                ("OmniVoice API", "api"),
                            ],
                            value="edge_tts",
                            label="Mô hình (đọc cấu hình .env)",
                        )
                        tool_tts_voice = gr.Dropdown(
                            [("Nam Miền Bắc (NamMinh)", "vi-VN-NamMinhNeural")],
                            value="vi-VN-NamMinhNeural",
                            label="Giọng Edge",
                        )
                        tool_tts_speed = gr.Slider(0.7, 1.6, value=1.12, step=0.02, label="Tốc độ")
                    with gr.Row():
                        tool_tts_ref = gr.Audio(label="Giọng mẫu Clone (tùy chọn 3-10s)", type="filepath")
                        tool_tts_reftext = gr.Textbox(label="Transcript giọng mẫu (tùy chọn)")
                    btn_tool_tts = gr.Button("🎙️ TẠO FILE GIỌNG ĐỌC", variant="primary")
                    tool_tts_status = gr.Markdown()
                    tool_tts_out = gr.Audio(label="File giọng đọc (.wav)")

                with gr.Tab("✂️ Cắt video"):
                    tool_split_file = gr.File(label="Chọn video cần cắt / chia nhỏ", file_types=["video"])
                    with gr.Row():
                        tool_split_mode = gr.Radio(
                            [("Chia nhỏ mỗi phần X phút", "split_parts"), ("Cắt đầu và cuối video", "trim_ends")],
                            value="split_parts",
                            label="Kiểu cắt",
                        )
                        tool_split_mins = gr.Slider(1, 30, value=5, step=1, label="Số phút mỗi phần")
                    btn_tool_split = gr.Button("✂️ CẮT VIDEO NGAY", variant="primary")
                    tool_split_status = gr.Markdown()
                    tool_split_out = gr.File(label="Các file video đã cắt", file_count="multiple")

                with gr.Tab("🧹 Dọn dẹp"):
                    gr.Markdown(
                        "Giải phóng dung lượng các thư mục tạm (`tmp_ffmpeg`, `proxy`, `keyframes`) của phiên làm việc hiện tại."
                    )
                    btn_tool_clean = gr.Button("🧹 DỌN FILE TẠM NGAY", variant="primary")
                    tool_clean_status = gr.Markdown()

        # -----------------------------------------------------
        # TAB 4: CÀI ĐẶT (GIỮ NGUYÊN GEMINI API + PHỤ ĐỀ)
        # -----------------------------------------------------
        with gr.Tab("⚙️ CÀI ĐẶT", id="tab_settings"):
            with gr.Tabs():
                with gr.Tab("AI viết kịch bản"):
                    with gr.Row():
                        enable_vision = gr.Checkbox(label="Bật Vision AI đọc hình ảnh từng cảnh", value=True)
                        enable_web_search = gr.Checkbox(
                            label="🔍 Tự động Search Web tra tên nhân vật & xưng hô chuẩn theo Tiêu đề", value=False
                        )
                    with gr.Row():
                        llm_provider = gr.Dropdown(
                            ["gemini", "openai", "openai_compatible"],
                            value=os.getenv("LLM_PROVIDER", "gemini"),
                            label="AI Provider",
                        )
                        llm_model = gr.Dropdown(
                            ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gpt-4.1-mini", "gpt-4.1", "gpt-5.4-mini"],
                            value=os.getenv("LLM_MODEL") or "gemini-3.5-flash-lite",
                            allow_custom_value=True,
                            label="Model viết kịch bản",
                        )
                    llm_api_key = gr.Textbox(
                        label="API key của dịch vụ viết kịch bản (hoặc lấy từ .env)", type="password"
                    )
                    llm_base_url = gr.Textbox(
                        label="Base URL (tuỳ chọn)",
                        value=(os.getenv("LLM_BASE_URL") or "")
                        if os.getenv("LLM_PROVIDER") == "openai_compatible"
                        else "",
                    )

                with gr.Tab("🌐 Phụ đề đa ngôn ngữ"):
                    extra_langs = gr.CheckboxGroup(
                        ["vi", "en", "zh", "ja", "ko"],
                        value=[],
                        label="Dịch thêm SRT · luôn xuất riêng bản lời đọc gốc",
                    )
                    with gr.Row():
                        burn_in = gr.Checkbox(label="Gắn cứng phụ đề lên video", value=False)
                        bilingual = gr.Checkbox(label="Phụ đề song ngữ", value=False)

                with gr.Tab("📦 Gói & Model Hệ thống"):
                    gr.Markdown(
                        "Kiểm tra các thư viện và model AI đã cài trên máy. Nếu thiếu hoặc có bản mới, chọn rồi bấm **Cài đặt / Cập nhật ngay**."
                    )
                    _init_dep_rows, _init_dep_msg = check_dependencies_status(False)
                    dep_table = gr.Dataframe(
                        headers=["Thành phần", "Mã", "Phiên bản", "Trạng thái", "Chức năng"],
                        column_count=(5, "fixed"),
                        value=_init_dep_rows,
                        interactive=False,
                    )
                    with gr.Row():
                        dep_target = gr.Dropdown(
                            choices=[
                                ("Tất cả gói còn thiếu / cần update", "all_missing"),
                                ("Piper TTS + Giọng Việt (.onnx)", "piper_tts"),
                                ("Google GenAI SDK (>= 2.25.0)", "google_genai"),
                                ("Edge-TTS", "edge_tts"),
                                ("OpenCV (Face Tracker 9:16)", "opencv"),
                                ("Faster-Whisper", "faster_whisper"),
                                ("OmniVoice Clone", "omnivoice"),
                                ("FFmpeg & FFprobe", "ffmpeg"),
                            ],
                            value="all_missing",
                            label="Chọn gói cần cài / cập nhật",
                        )
                        btn_dep_refresh = gr.Button("🔄 Làm mới")
                        btn_dep_check_pypi = gr.Button("🌐 Kiểm tra bản mới (PyPI)")
                        btn_dep_install = gr.Button("⬇️ Cài đặt / Cập nhật ngay", variant="primary")
                    dep_log = gr.Textbox(
                        label="Trạng thái & Nhật ký cài đặt", lines=6, interactive=False, value=_init_dep_msg
                    )

    # =========================================================
    # INTERACTIVE WIRING
    # =========================================================
    # Preview uploaded / local video in source player
    uploaded_video.change(lambda f: f, inputs=[uploaded_video], outputs=[source_preview_video])
    local_path.submit(
        lambda p: p if p and Path(p).exists() else None, inputs=[local_path], outputs=[source_preview_video]
    )
    btn_use_filename.click(
        lambda up, lp: Path(up if up else lp).stem.replace("_", " ").strip() if (up or lp) else gr.update(),
        inputs=[uploaded_video, local_path],
        outputs=[movie_title],
    )

    # Quick Toolbar 10 buttons -> toggle matching parameter panel cleanly
    def _toggle_quick_panel(target: str):
        return (
            gr.update(visible=(target == "ratio")),
            gr.update(visible=(target == "crop")),
            gr.update(visible=(target == "blur")),
            gr.update(visible=(target == "logo")),
            gr.update(visible=(target == "bars")),
            gr.update(visible=(target == "color")),
            gr.update(visible=(target == "text")),
            gr.update(visible=(target == "qc")),
            gr.update(visible=(target == "chars")),
            gr.update(visible=(target == "frame")),
        )

    quick_panels = [
        panel_ratio,
        panel_crop,
        panel_blur,
        panel_logo,
        panel_bars,
        panel_color,
        panel_text,
        panel_qc,
        panel_chars,
        panel_frame,
    ]
    for qbtn, qkey in [
        (qt_ratio, "ratio"),
        (qt_crop, "crop"),
        (qt_blur, "blur"),
        (qt_logo, "logo"),
        (qt_bars, "bars"),
        (qt_color, "color"),
        (qt_text, "text"),
        (qt_qc, "qc"),
        (qt_chars, "chars"),
        (qt_frame, "frame"),
    ]:
        qbtn.click(lambda k=qkey: _toggle_quick_panel(k), outputs=quick_panels)

    # Presets Save / Load / Delete
    btn_save_preset.click(
        lambda pname, dmode, cov, dmin, ar, rstyle, adh, lang, ovm, ev, spd: (
            gr.update(
                choices=save_named_preset(
                    pname,
                    {
                        "duration_mode": dmode,
                        "coverage_pct": cov,
                        "duration_min": dmin,
                        "aspect_ratio": ar,
                        "review_style": rstyle,
                        "story_adherence": adh,
                        "primary_lang": lang,
                        "ov_mode": ovm,
                        "edge_voice_choice": ev,
                        "voice_speed": spd,
                    },
                ),
                value=pname.strip() if pname else None,
            ),
            _spinner_html(f"Đã lưu mẫu cài đặt '{pname}'!", state="done"),
        ),
        inputs=[
            preset_name_box,
            duration_mode,
            coverage_pct,
            duration_min,
            aspect_ratio,
            review_style,
            story_adherence,
            primary_lang,
            ov_mode,
            edge_voice_choice,
            voice_speed,
        ],
        outputs=[preset_dropdown, status_box],
    )
    btn_load_preset.click(
        lambda pname: (
            lambda d: (
                (
                    "🤖 Theo mạch truyện và lời đọc"
                    if str(d.get("duration_mode", "")).startswith("🤖")
                    else d.get("duration_mode", gr.update())
                ),
                d.get("coverage_pct", gr.update()),
                d.get("duration_min", gr.update()),
                d.get("aspect_ratio", gr.update()),
                d.get("review_style", gr.update()),
                d.get("story_adherence", gr.update()),
                d.get("primary_lang", gr.update()),
                d.get("ov_mode", gr.update()),
                "vi-VN-NamMinhNeural",
                d.get("voice_speed", gr.update()),
                _spinner_html(f"Đã nạp mẫu '{pname}'!", state="done"),
            )
        )(load_named_preset(pname)),
        inputs=[preset_dropdown],
        outputs=[
            duration_mode,
            coverage_pct,
            duration_min,
            aspect_ratio,
            review_style,
            story_adherence,
            primary_lang,
            ov_mode,
            edge_voice_choice,
            voice_speed,
            status_box,
        ],
    )
    btn_del_preset.click(
        lambda pname: (
            gr.update(choices=delete_named_preset(pname), value=None),
            _spinner_html("Đã xóa mẫu cài đặt.", state="warn"),
        ),
        inputs=[preset_dropdown],
        outputs=[preset_dropdown, status_box],
    )

    # Dynamic Show / Hide Controls
    ad_skip_mode.change(
        lambda m, r: (
            gr.update(visible=(m == "manual")),
            gr.update(visible=(m == "manual")),
            _ad_skip_pill_html(m, r),
        ),
        inputs=[ad_skip_mode, ad_skip_ranges],
        outputs=[ad_skip_ranges, ad_skip_action, ad_skip_pill],
    )
    ad_skip_ranges.change(
        lambda m, r: _ad_skip_pill_html(m, r),
        inputs=[ad_skip_mode, ad_skip_ranges],
        outputs=[ad_skip_pill],
    )

    preview_inputs = [
        staging_dir_state,
        uploaded_video,
        local_path,
        aspect_ratio,
        crop_remove_hardsub,
        crop_bottom_pct,
        crop_top_pct,
        blur_hardsub,
        delogo_rect,
        mirror_flip,
        color_grade_anti_cid,
        color_preset,
        color_brightness,
        color_contrast,
        color_saturation,
        color_sharpness,
        color_vignette,
        thumb_black_bars,
        smart_face_reframe,
    ]
    btn_preview_effect.click(
        _render_live_preview_frame,
        inputs=preview_inputs,
        outputs=[live_effect_preview, status_box],
    )

    btn_detect_sub.click(
        _auto_detect_sub_ui,
        inputs=[uploaded_video, local_path],
        outputs=[crop_bottom_pct, crop_top_pct, status_box],
    )
    btn_reset_color.click(
        lambda: ("custom", 0.0, 1.04, 1.08, 0.35, False),
        outputs=[color_preset, color_brightness, color_contrast, color_saturation, color_sharpness, color_vignette],
    )
    btn_save_thumb_preset.click(
        lambda b, t, bt: (
            save_thumbnail_preset(Path("thumbnail_preset.json"), b, t, bt, "ALL IN ONE", "{movie_title}"),
            _spinner_html("Đã lưu mẫu ảnh bìa!", state="done"),
        )[1],
        inputs=[thumb_black_bars, thumb_bar_top_text, thumb_bar_bottom_text],
        outputs=[status_box],
    )
    btn_load_thumb_preset.click(
        lambda: (
            lambda d: (
                bool(d.get("black_bars", False)),
                d.get("bar_top_text", "Review Phim: {movie_title}"),
                d.get("bar_bottom_text", ""),
            )
        )(load_thumbnail_preset(Path("thumbnail_preset.json"))),
        outputs=[thumb_black_bars, thumb_bar_top_text, thumb_bar_bottom_text],
    )
    btn_repick_thumb.click(
        _repick_thumbnail_frame,
        inputs=[
            staging_dir_state,
            uploaded_video,
            local_path,
            movie_title,
            crop_remove_hardsub,
            crop_bottom_pct,
            crop_top_pct,
            thumb_black_bars,
            thumb_bar_top_text,
            thumb_bar_bottom_text,
            thumb_ts_picker,
        ],
        outputs=[thumb_out, status_box],
    )
    use_char_roster.change(
        lambda on: gr.update(visible=bool(on)), inputs=[use_char_roster], outputs=[char_roster_df]
    )
    source_srt_file.change(
        lambda f: gr.update(visible=(f is None)), inputs=[source_srt_file], outputs=[whisper_model]
    )
    duration_mode.change(
        lambda m: (
            gr.update(elem_classes=([] if str(m).startswith("🤖") else ["hidden-ctrl"])),
            gr.update(elem_classes=(["hidden-ctrl"] if str(m).startswith("🤖") else [])),
        ),
        inputs=[duration_mode],
        outputs=[auto_dur_col, manual_dur_col],
    )
    crop_remove_hardsub.change(
        lambda on: gr.update(visible=bool(on)), inputs=[crop_remove_hardsub], outputs=[crop_pct_row]
    )
    outro_card.change(lambda on: gr.update(visible=bool(on)), inputs=[outro_card], outputs=[outro_cta_text])
    ov_mode.change(
        lambda m: (
            gr.update(visible=(m == "edge_tts")),
            gr.update(visible=(m == "gemini_tts")),
            gr.update(visible=(m == "piper_tts")),
            gr.update(visible=m in ("local", "api")),
            gr.update(visible=(m == "api")),
            gr.update(visible=m in ("gemini_tts", "openai_tts", "elevenlabs_tts")),
            gr.update(value=""),
            gr.update(value="", visible=m != "gemini_tts"),
            gr.update(value=""),
        ),
        inputs=[ov_mode],
        outputs=[
            edge_voice_choice,
            gemini_tts_voice,
            piper_model_box,
            clone_group,
            ov_api_url,
            cloud_settings,
            cloud_model,
            cloud_voice,
            cloud_key,
        ],
    )

    def switch_writer(provider):
        choices = {
            "gemini": ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
            "openai": ["gpt-4.1-mini", "gpt-4.1", "gpt-5.4-mini"],
        }.get(provider, [])
        return gr.update(choices=choices, value=choices[0] if choices else None), gr.update(value="")

    llm_provider.input(switch_writer, [llm_provider], [llm_model, llm_api_key])
    multi_voice.change(lambda on: gr.update(visible=bool(on)), inputs=[multi_voice], outputs=[mc2_group])

    # Dependency & Model Manager Wiring
    btn_dep_refresh.click(lambda: check_dependencies_status(False), outputs=[dep_table, dep_log])
    btn_dep_check_pypi.click(lambda: check_dependencies_status(True), outputs=[dep_table, dep_log])
    btn_dep_install.click(install_or_update_dependency, inputs=[dep_target], outputs=[dep_table, dep_log])

    # Standalone Tools Wiring
    btn_tool_merge.click(
        lambda files, res, fps, stg: merge_videos_tool(
            files, res, int(fps), _ensure_staging_dir(stg) / "tool_merge"
        ),
        inputs=[tool_merge_files, tool_merge_res, tool_merge_fps, staging_dir_state],
        outputs=[tool_merge_out, tool_merge_status],
    )
    btn_tool_tts.click(
        lambda txt, m, v, sp, ra, rt, stg: standalone_tts_tool(
            txt, m, v, sp, ra, rt, _ensure_staging_dir(stg) / "tool_tts"
        ),
        inputs=[
            tool_tts_text,
            tool_tts_mode,
            tool_tts_voice,
            tool_tts_speed,
            tool_tts_ref,
            tool_tts_reftext,
            staging_dir_state,
        ],
        outputs=[tool_tts_out, tool_tts_status],
    )
    btn_tool_split.click(
        lambda vf, sm, pm, stg: batch_split_video_tool(vf, sm, pm, _ensure_staging_dir(stg) / "tool_split"),
        inputs=[tool_split_file, tool_split_mode, tool_split_mins, staging_dir_state],
        outputs=[tool_split_out, tool_split_status],
    )
    btn_tool_clean.click(cleanup_temp_workspace, inputs=[staging_dir_state], outputs=[tool_clean_status])
    btn_top_clean.click(
        lambda s: _spinner_html(cleanup_temp_workspace(s), state="done"),
        inputs=[staging_dir_state],
        outputs=[status_box],
    )

    # Dynamic ETA updates
    for ctrl in [
        uploaded_video,
        local_path,
        duration_mode,
        coverage_pct,
        duration_min,
        ken_burns,
        xfade_sec,
        enable_vision,
        ov_mode,
        whisper_model,
        source_srt_file,
    ]:
        ctrl.change(
            estimate_eta_html,
            inputs=[
                uploaded_video,
                local_path,
                duration_mode,
                coverage_pct,
                duration_min,
                ken_burns,
                xfade_sec,
                enable_vision,
                ov_mode,
                whisper_model,
                source_srt_file,
            ],
            outputs=[eta_banner],
        )

    common_inputs = [
        uploaded_video,
        local_path,
        source_srt_file,
        whisper_model,
        movie_title,
        content_type,
        duration_mode,
        coverage_pct,
        duration_min,
        aspect_ratio,
        max_clip_sec,
        min_gap_sec,
        anti_cid,
        mirror_flip,
        color_grade_anti_cid,
        ken_burns,
        speed_factor,
        pitch_shift,
        xfade_sec,
        crop_remove_hardsub,
        crop_bottom_pct,
        crop_top_pct,
        blur_hardsub,
        delogo_rect,
        intro_card,
        outro_card,
        outro_cta_text,
        enable_vision,
        enable_web_search,
        llm_provider,
        llm_model,
        llm_api_key,
        llm_base_url,
        primary_lang,
        extra_langs,
        burn_in,
        bilingual,
        ov_mode,
        edge_voice_choice,
        ov_api_url,
        ref_audio,
        ref_text,
        ref_audio_2,
        ref_text_2,
        multi_voice,
        instruct,
        voice_speed,
        clone_steps,
        pause_ms,
        preprocess_ref,
        bgm_file,
        orig_vol,
        bgm_vol,
        elastic_av_sync,
        ad_skip_mode,
        ad_skip_ranges,
        use_char_roster,
        char_roster_df,
        review_style,
        story_adherence,
        ad_skip_action,
        auto_h264_proxy,
        color_brightness,
        color_contrast,
        color_saturation,
        color_sharpness,
        color_vignette,
        thumb_black_bars,
        thumb_bar_top_text,
        thumb_bar_bottom_text,
        color_preset,
        audio_enhance_preset,
        smart_face_reframe,
        title_badge_overlay,
        gemini_tts_voice,
        piper_model_box,
        cloud_model,
        cloud_voice,
        cloud_key,
    ]

    uploaded_video.upload(lambda: "", outputs=local_path, queue=False)

    def test_narrator(text, *args):
        import time
        from tts_omnivoice import OmniVoiceSynthesizer

        options = list(args)
        options[6] = "manual"
        options[8] = 1
        path = Path(tempfile.mkdtemp(prefix="voice_preview_"))
        config = _build_config(path / "preview.mp4", *options[2:], staging_dir=path)
        started = time.monotonic()
        output = path / "nghe_thu.wav"
        try:
            audio = OmniVoiceSynthesizer(config.omnivoice, cache_dir=path / "cache")
            duration, _ = audio.synthesize_segment_with_timings(
                text, "default", "neutral", 0, output, language=config.script_language
            )
            return str(
                output
            ), f"{config.omnivoice.mode} · đọc {duration:.2f} giây trong {time.monotonic() - started:.1f} giây."
        except Exception as exc:
            return None, f"Chưa tạo được mẫu · {exc}"

    test_voice_button.click(
        test_narrator,
        [test_line] + common_inputs,
        [test_voice_audio, test_voice_status],
        concurrency_id="review-jobs",
    )

    def timeline_config(folder: Path, *args):
        return _build_config(_resolve_video_path(args[0], args[1]), *args[2:], staging_dir=folder)

    timeline_panel.bind(
        staging_dir_state,
        script_editor,
        common_inputs,
        timeline_config,
        main_tabs,
        local_path,
        source_srt_file,
        movie_title,
    )
    btn_mobile_timeline.click(lambda: gr.update(selected="tab_timeline"), outputs=main_tabs, queue=False)
    btn_mobile_batch.click(lambda: gr.update(selected="tab_batch"), outputs=main_tabs, queue=False)

    for btn, act in [(btn_all, "all"), (btn_script, "script"), (btn_render, "render")]:
        btn.click(
            lambda lstyle, sjson, *a, _act=act: prepare_confirmation(_act, lstyle, sjson, *a),
            inputs=[last_script_style_state, script_editor] + common_inputs,
            outputs=[pending_action_state, action_row, confirm_box, confirm_summary_html, status_box],
        )

    btn_back_edit.click(
        cancel_confirmation,
        outputs=[pending_action_state, action_row, confirm_box, status_box],
    )

    run_evt = btn_confirm_run.click(
        start_processing_ui,
        inputs=[pending_action_state],
        outputs=[action_row, confirm_box, processing_box, processing_card_html, save_confirm_row, status_box],
    ).then(
        execute_confirmed_action,
        concurrency_id="review-jobs",
        inputs=[pending_action_state, staging_dir_state, script_editor] + common_inputs,
        outputs=[
            staging_dir_state,
            status_box,
            clips_table,
            script_editor,
            video_out,
            thumb_out,
            files_out,
            seo_preview_html,
            action_row,
            processing_box,
            save_confirm_row,
            last_script_style_state,
            processing_card_html,
            main_tabs,
            step_tabs,
        ],
    )

    btn_cancel_run.click(
        request_cancel_generation,
        outputs=[status_box, action_row, processing_box],
        cancels=[run_evt],
        queue=False,
    )

    btn_confirm_save.click(
        confirm_and_save_video,
        inputs=[video_out, staging_dir_state, movie_title],
        outputs=[status_box, save_confirm_row],
    )
    btn_discard_video.click(
        discard_preview_video,
        inputs=[staging_dir_state],
        outputs=[
            staging_dir_state,
            video_out,
            thumb_out,
            files_out,
            seo_preview_html,
            save_confirm_row,
            status_box,
        ],
    )


if __name__ == "__main__":
    import argparse
    import secrets

    parser = argparse.ArgumentParser()
    parser.add_argument("--lan", action="store_true", help="Cho điện thoại cùng Wi-Fi truy cập, có mật khẩu")
    parser.add_argument("--port", type=int, default=7860)
    options = parser.parse_args()
    auth = None
    if options.lan:
        password = os.getenv("REVIEW_LAN_PASSWORD") or secrets.token_urlsafe(12)
        auth = (os.getenv("REVIEW_LAN_USER", "studio"), password)
        print(f"Cùng Wi-Fi: http://<IPv4-cua-PC>:{options.port} | Tài khoản: {auth[0]} | Mật khẩu: {auth[1]}")
    demo.launch(
        server_name="0.0.0.0" if options.lan else "127.0.0.1",
        server_port=options.port,
        inbrowser=not options.lan,
        auth=auth,
        share=False,
        show_error=True,
        theme=STUDIO_THEME,
        css=CUSTOM_CSS,
    )
