from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class RenderCancelledError(Exception):
    """Raised when the user cancels an active generation/render job."""


def check_cancelled(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelledError("Đã hủy tạo video theo yêu cầu của bạn.")


def run_cancellable_subprocess(
    cmd: List[str],
    cancel_event: Optional[threading.Event] = None,
    text: bool = True,
) -> subprocess.CompletedProcess:
    """Run a subprocess and terminate it promptly if cancel_event is set."""
    check_cancelled(cancel_event)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
    )
    if cancel_event is None:
        stdout, stderr = proc.communicate()
        return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)

    while proc.poll() is None:
        if cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=0.35)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise RenderCancelledError("Đã hủy tiến trình FFmpeg theo yêu cầu.")
        time.sleep(0.05)

    stdout, stderr = proc.communicate()
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


ContentType = Literal[
    "movie_review",
    "product_review",
    "sports_highlight",
    "gaming_recap",
    "vlog_documentary",
]


class ClipRuleConfig(BaseModel):
    """Strict highlight cutting rules to avoid copyright / Content ID strikes."""
    max_clip_sec: float = Field(default=14.0, gt=0.0, le=14.0)
    min_clip_sec: float = Field(default=3.5, gt=0.5, le=14.0)
    min_gap_sec: float = Field(default=8.0, ge=8.0)
    scene_threshold: float = Field(default=0.32, ge=0.05, le=0.95)

    @field_validator("max_clip_sec")
    @classmethod
    def enforce_max_14s(cls, v: float) -> float:
        if v > 14.0:
            raise ValueError("max_clip_sec must be <= 14.0 seconds.")
        return v

    @field_validator("min_gap_sec")
    @classmethod
    def enforce_min_8s_gap(cls, v: float) -> float:
        if v < 8.0:
            raise ValueError("min_gap_sec must be >= 8.0 seconds.")
        return v


class VoiceProfile(BaseModel):
    """Named voice profile for multi-voice narration."""
    voice_id: str = "default"
    ref_audio: Optional[str] = None
    ref_text: Optional[str] = None
    prompt_cache: Optional[str] = None
    instruct: Optional[str] = "male, low pitch, young adult"
    speed: float = Field(default=1.12, ge=0.5, le=2.0)


class OmniVoiceConfig(BaseModel):
    mode: Literal["local", "api", "edge_tts"] = Field(
        default=os.getenv("OMNIVOICE_MODE", "local")  # type: ignore[arg-type]
    )
    edge_voice: str = Field(default=os.getenv("EDGE_TTS_VOICE", "vi-VN-NamMinhNeural"))
    model_id: str = Field(default=os.getenv("OMNIVOICE_MODEL", "k2-fsa/OmniVoice"))
    device: str = Field(default=os.getenv("OMNIVOICE_DEVICE", "auto"))
    dtype: Literal["float16", "bfloat16", "float32"] = "float16"
    num_step: int = Field(default=40, ge=8, le=64)  # Higher diffusion steps for closer clone fidelity
    speed: float = Field(default=1.12, ge=0.5, le=2.0)
    normalize_text: bool = True
    preprocess_ref_audio: bool = True  # Clean denoise + trim 3-10s for 80-100% clone similarity
    sentence_pause_ms: int = Field(default=20, ge=0, le=1000)

    # Primary default voice
    ref_audio: Optional[str] = Field(default=os.getenv("OMNIVOICE_REF_AUDIO") or None)
    ref_text: Optional[str] = Field(default=os.getenv("OMNIVOICE_REF_TEXT") or None)
    voice_prompt_cache: Optional[str] = Field(
        default=os.getenv("OMNIVOICE_PROMPT_CACHE") or None
    )
    instruct: Optional[str] = Field(
        default=os.getenv("OMNIVOICE_INSTRUCT") or "male, low pitch, young adult"
    )

    # Multi-voice registry (voice_id -> VoiceProfile)
    voices: Dict[str, VoiceProfile] = Field(default_factory=dict)

    # HTTP API mode
    api_url: str = Field(default=os.getenv("OMNIVOICE_API_URL", "http://localhost:8000"))
    api_key: Optional[str] = Field(default=os.getenv("OMNIVOICE_API_KEY") or None)
    voice_name: Optional[str] = Field(default=os.getenv("OMNIVOICE_VOICE_NAME") or None)


class LLMConfig(BaseModel):
    provider: Literal["openai", "gemini", "openai_compatible"] = Field(
        default=os.getenv("LLM_PROVIDER", "openai")  # type: ignore[arg-type]
    )
    model: str = Field(default=os.getenv("LLM_MODEL", "gpt-4o-mini"))
    vision_model: Optional[str] = Field(default=os.getenv("LLM_VISION_MODEL") or None)
    api_key: Optional[str] = Field(
        default=os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY") or None
    )
    base_url: Optional[str] = Field(default=os.getenv("LLM_BASE_URL") or None)
    temperature: float = 0.7
    enable_vision: bool = True
    enable_web_search: bool = True


class SubtitleConfig(BaseModel):
    primary_lang: str = "vi"
    extra_langs: list[str] = Field(default_factory=lambda: ["en"])
    burn_in: bool = True
    bilingual_burn_in: bool = False
    font_name: str = "Arial"
    font_size: int = 24
    max_chars_per_line: int = 42


class VideoOutputConfig(BaseModel):
    width: int = 1920
    height: int = 1080
    fps: int = 30
    video_bitrate: str = "5M"
    audio_bitrate: str = "192k"
    orig_audio_volume: float = 0.04
    bgm_path: Optional[str] = None
    bgm_volume: float = 0.10

    crop_remove_hardsub: bool = True
    crop_bottom_pct: float = Field(default=0.18, ge=0.0, le=0.35)
    crop_top_pct: float = Field(default=0.10, ge=0.0, le=0.25)
    blur_hardsub: bool = False
    hardsub_region_pct: float = Field(default=0.16, ge=0.05, le=0.35)
    delogo_rect: Optional[str] = None

    anti_cid_slight_crop: bool = True
    mirror_flip: bool = False
    color_grade_anti_cid: bool = True
    ken_burns: bool = False
    speed_factor: float = Field(default=1.03, ge=0.95, le=1.15)
    audio_pitch_shift: float = Field(default=1.02, ge=0.92, le=1.08)
    xfade_sec: float = Field(default=0.20, ge=0.0, le=1.0)

    intro_title_card: bool = True
    intro_duration_sec: float = Field(default=3.0, ge=1.0, le=6.0)
    outro_cta_card: bool = True
    outro_duration_sec: float = Field(default=4.0, ge=1.0, le=8.0)
    outro_cta_text: str = "Đừng quên LIKE, SHARE & SUBSCRIBE để đón xem video mới nhất!"


class ReviewConfig(BaseModel):
    input_video: Path
    output_dir: Path = Path("output_review")
    movie_title: str = "Review Video"
    content_type: ContentType = "movie_review"
    multi_voice_dialogue: bool = False
    duration_mode: Literal["auto", "manual"] = "auto"
    target_coverage_pct: int = Field(default=65, ge=25, le=90)
    target_duration_sec: int = Field(default=360, ge=30, le=1800)
    script_language: str = "vi"
    whisper_model: str = "base"
    source_srt: Optional[Path] = None
    generate_metadata: bool = True
    character_roster: List[Dict[str, str]] = Field(default_factory=list)
    ad_skip_mode: Literal['off', 'auto', 'manual'] = 'off'
    ad_skip_ranges: str = ''
    elastic_av_sync: bool = True

    clips: ClipRuleConfig = Field(default_factory=ClipRuleConfig)
    omnivoice: OmniVoiceConfig = Field(default_factory=OmniVoiceConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    subtitles: SubtitleConfig = Field(default_factory=SubtitleConfig)
    video: VideoOutputConfig = Field(default_factory=VideoOutputConfig)
