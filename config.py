from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path
from typing import BinaryIO, Dict, List, Literal, Optional
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator

load_dotenv()


def private_media_path():
    """Prefer an isolated Windows FFmpeg installation when setup had to add one."""
    if os.name == "nt":
        import sys

        directory = Path(sys.prefix) / "Lib" / "site-packages" / "ffmpeg" / "binaries" / "bin"
        if all((directory / n).is_file() for n in ("ffmpeg.exe", "ffprobe.exe")):
            os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")


private_media_path()


def extract_json_object(raw_text: str) -> dict:
    """Parse JSON from LLM output, stripping optional markdown code fences."""
    import json
    import re

    txt = (raw_text or "").strip()
    if not txt:
        raise ValueError("Model trả về nội dung rỗng.")
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.I)
        txt = re.sub(r"\s*```$", "", txt).strip()
    try:
        parsed = json.loads(txt)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", txt)
        if not m:
            raise
        parsed = json.loads(m.group(0))
    if not isinstance(parsed, dict):
        raise ValueError("Phản hồi JSON không phải đối tượng hợp lệ.")
    return parsed


def _is_permanent_quota_error(msg: str) -> bool:
    low = msg.lower()
    return any(
        k in low
        for k in (
            "limit: 0",
            "limit:0",
            'quota_limit_value: "0"',
            "insufficient_quota",
            "billing",
            "api_key_invalid",
            "api key not valid",
        )
    )


def split_api_keys(raw_key: Optional[str]) -> List[str]:
    """Allow comma/newline-separated API keys for automatic rotation on 429."""
    if not raw_key:
        return []
    import re

    return [k.strip() for k in re.split(r"[,\n;]+", str(raw_key)) if k.strip()]


def _retry_delay_seconds(msg: str, attempt: int) -> float:
    import re

    m = re.search(r"retry(?:\s+in|Delay['\":\s]+)\s*([0-9]+(?:\.[0-9]+)?)s?", msg, re.I)
    if m:
        return min(max(float(m.group(1)) + 0.5, 1.0), 20.0)
    return min(2.0 * (2**attempt), 16.0)


def gemini_generate_with_fallback(
    client,
    primary_model: str,
    contents,
    gen_config,
    allow_model_fallback: bool = False,
    api_keys: Optional[List[str]] = None,
    timeout_ms: int = 180000,
):
    """Retry transient rate limits (429) and outages (5xx), optionally rotating keys and falling back to other Gemini models."""
    chosen = (primary_model or "gemini-3.8-flash").strip()
    candidates = [chosen]
    if allow_model_fallback:
        for fb in ("gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"):
            if fb not in candidates:
                candidates.append(fb)

    clients = [client]
    if api_keys and len(api_keys) > 1:
        from google import genai

        clients = [client] + [
            genai.Client(api_key=k, http_options={"timeout": timeout_ms}) for k in api_keys[1:]
        ]

    last_exc: Optional[Exception] = None
    for idx, model_name in enumerate(candidates):
        max_attempts = 2 if idx == 0 else 1
        for active_client in clients:
            for attempt in range(max_attempts):
                try:
                    return active_client.models.generate_content(
                        model=model_name, contents=contents, config=gen_config
                    )
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc)
                    upper = (msg + " " + type(exc).__name__).upper()
                    if any(
                        k in upper
                        for k in ("API_KEY_INVALID", "API KEY NOT VALID", "UNAUTHENTICATED", "PERMISSION_DENIED")
                    ):
                        if len(clients) == 1:
                            raise
                        break
                    if _is_permanent_quota_error(msg):
                        break
                    transient = any(
                        word in upper
                        for word in (
                            "429",
                            "RESOURCE_EXHAUSTED",
                            "TOO_MANY_REQUESTS",
                            "RATE_LIMIT",
                            "500",
                            "502",
                            "503",
                            "504",
                            "UNAVAILABLE",
                            "DEADLINE_EXCEEDED",
                            "TIMEOUT",
                            "CONNECTION",
                        )
                    )
                    if not transient:
                        raise
                    is_429 = any(w in upper for w in ("429", "RESOURCE_EXHAUSTED", "TOO_MANY_REQUESTS", "RATE_LIMIT"))
                    # If we have backup keys and hit 429, rotate to the next key immediately after 1 quick retry
                    if is_429 and len(clients) > 1 and attempt >= 0:
                        break
                    if attempt + 1 < max_attempts:
                        time.sleep(_retry_delay_seconds(msg, attempt))
        if not allow_model_fallback:
            break
    assert last_exc is not None
    raise last_exc


class RenderCancelledError(Exception):
    """Raised immediately when the user clicks Cancel/Stop."""


def check_cancelled(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise RenderCancelledError("Đã hủy tiến trình theo yêu cầu của bạn.")


def run_cancellable_subprocess(
    cmd: List[str],
    cancel_event: Optional[threading.Event] = None,
    poll_interval: float = 0.02,
    text: bool = False,
    stdin: Optional[BinaryIO] = None,
    timeout: Optional[float] = None,
) -> subprocess.CompletedProcess:
    """Run subprocess while draining stdout/stderr on background threads (prevents Windows pipe deadlock) and polling cancel_event."""
    check_cancelled(cancel_event)
    proc = subprocess.Popen(
        cmd,
        stdin=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    out_chunks: List[bytes] = []
    err_chunks: List[bytes] = []

    def _drain(pipe, sink: List[bytes]) -> None:
        if pipe is None:
            return
        try:
            while True:
                chunk = pipe.read(65536)
                if not chunk:
                    break
                sink.append(chunk)
        except Exception:
            pass

    t_out = threading.Thread(target=_drain, args=(proc.stdout, out_chunks), daemon=True)
    t_err = threading.Thread(target=_drain, args=(proc.stderr, err_chunks), daemon=True)
    t_out.start()
    t_err.start()

    started = time.monotonic()
    try:
        while True:
            ret = proc.poll()
            if ret is not None:
                t_out.join()
                t_err.join()
                stdout_b = b"".join(out_chunks)
                stderr_b = b"".join(err_chunks)
                out_val = stdout_b.decode("utf-8", errors="ignore") if text else stdout_b
                err_val = stderr_b.decode("utf-8", errors="ignore") if text else stderr_b
                if ret != 0:
                    raise subprocess.CalledProcessError(ret, cmd, output=out_val, stderr=err_val)
                return subprocess.CompletedProcess(cmd, ret, out_val, err_val)
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=0.4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise RenderCancelledError("Đã hủy tiến trình FFmpeg ngay lập tức.")
            if timeout is not None and time.monotonic() - started >= timeout:
                raise subprocess.TimeoutExpired(cmd, timeout)
            time.sleep(poll_interval)
    except BaseException:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        raise
    finally:
        t_out.join()
        t_err.join()
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()


ContentType = Literal[
    "movie_review",
    "anime_recap",
    "short_drama",
    "documentary",
    "gaming_story",
    "action",
    "wuxia",
    "mystery",
    "fantasy",
    "romance",
    "horror",
    "comedy",
    "drama",
]

ReviewStyle = Literal[
    "storyteller",
    "concise",
    "witty",
    "deep_analysis",
]

AudioEnhancePreset = Literal[
    "clean_speech",
    "voice_clarity",
    "podcast",
    "noise_reduce",
    "normalize_only",
]

ColorPreset = Literal[
    "custom",
    "cinematic_warm",
    "cinematic_cool",
    "moody_dark",
    "bright_clean",
    "vintage_film",
    "high_contrast",
]


class ClipRuleConfig(BaseModel):
    """Bounds for selecting candidate scenes in the source."""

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
    mode: Literal[
        "local", "api", "edge_tts", "gemini_tts", "piper_tts", "openai_tts", "elevenlabs_tts", "azure_tts"
    ] = Field(
        default=os.getenv("OMNIVOICE_MODE", "local")  # type: ignore[arg-type]
    )
    edge_voice: str = Field(default=os.getenv("EDGE_TTS_VOICE", "vi-VN-NamMinhNeural"))
    gemini_tts_voice: str = Field(default=os.getenv("GEMINI_TTS_VOICE", "Charon"))
    gemini_tts_model: str = Field(default=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"))
    gemini_api_key: Optional[str] = Field(default=os.getenv("GEMINI_API_KEY") or None)
    openai_tts_key: Optional[str] = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY") or None)
    openai_tts_model: str = Field(default_factory=lambda: os.getenv("OPENAI_TTS_MODEL", "gpt-realtime-2.1-mini"))
    openai_tts_voice: str = Field(default_factory=lambda: os.getenv("OPENAI_TTS_VOICE", "marin"))
    elevenlabs_api_key: Optional[str] = Field(default_factory=lambda: os.getenv("ELEVENLABS_API_KEY") or None)
    elevenlabs_model: str = Field(default_factory=lambda: os.getenv("ELEVENLABS_MODEL", "eleven_flash_v2_5"))
    elevenlabs_voice_id: str = Field(default_factory=lambda: os.getenv("ELEVENLABS_VOICE_ID", ""))
    azure_region: str = "southeastasia"
    azure_voice: str = "vi-VN-NamMinhNeural"
    voice_direction: str = ""
    piper_model: str = Field(default=os.getenv("PIPER_MODEL", "vi_VN-vais1000-medium"))
    model_id: str = Field(default=os.getenv("OMNIVOICE_MODEL", "k2-fsa/OmniVoice"))
    device: str = Field(default=os.getenv("OMNIVOICE_DEVICE", "auto"))
    dtype: Literal["float16", "bfloat16", "float32"] = "float16"
    num_step: int = Field(default=20, ge=8, le=64)  # Balanced diffusion steps for fast clone synthesis
    speed: float = Field(default=1.12, ge=0.5, le=2.0)
    normalize_text: bool = True
    preprocess_ref_audio: bool = True  # Normalize a clean reference without cutting its transcript
    sentence_pause_ms: int = Field(default=20, ge=0, le=1000)

    # Primary default voice
    ref_audio: Optional[str] = Field(default=os.getenv("OMNIVOICE_REF_AUDIO") or None)
    ref_text: Optional[str] = Field(default=os.getenv("OMNIVOICE_REF_TEXT") or None)
    voice_prompt_cache: Optional[str] = Field(default=os.getenv("OMNIVOICE_PROMPT_CACHE") or None)
    instruct: Optional[str] = Field(default=os.getenv("OMNIVOICE_INSTRUCT") or "male, low pitch, young adult")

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
    api_key: Optional[str] = Field(default=None)

    @model_validator(mode="after")
    def resolve_provider_key(self):
        if not self.api_key:
            env_key = {
                "openai": "OPENAI_API_KEY",
                "gemini": "GEMINI_API_KEY",
                "openai_compatible": "OPENAI_COMPATIBLE_API_KEY",
            }
            self.api_key = os.getenv(env_key[self.provider]) or None
        return self

    base_url: Optional[str] = Field(default=os.getenv("LLM_BASE_URL") or None)
    temperature: float = 0.7
    enable_vision: bool = True
    enable_web_search: bool = False


class SubtitleConfig(BaseModel):
    primary_lang: str = "vi"
    extra_langs: list[str] = Field(default_factory=list)
    burn_in: bool = False
    bilingual_burn_in: bool = False
    font_name: str = "Arial"
    font_size: int = 24
    max_chars_per_line: int = 42
    title_badge_overlay: bool = False


class VideoOutputConfig(BaseModel):
    width: int = 1920
    height: int = 1080
    fps: int = 30
    video_bitrate: str = "5M"
    audio_bitrate: str = "192k"
    orig_audio_volume: float = 0.04
    bgm_path: Optional[str] = None
    bgm_volume: float = 0.10
    audio_enhance_preset: AudioEnhancePreset = "clean_speech"

    crop_remove_hardsub: bool = True
    crop_bottom_pct: float = Field(default=0.0, ge=0.0, le=0.35)
    crop_top_pct: float = Field(default=0.0, ge=0.0, le=0.25)
    blur_hardsub: bool = False
    hardsub_region_pct: float = Field(default=0.16, ge=0.05, le=0.35)
    auto_detect_sub_region: bool = True
    delogo_rect: Optional[str] = None
    smart_face_reframe: bool = True

    anti_cid_slight_crop: bool = False
    mirror_flip: bool = False
    color_grade_anti_cid: bool = True
    color_preset: ColorPreset = "custom"
    color_brightness: float = Field(default=0.0, ge=-0.25, le=0.25)
    color_contrast: float = Field(default=1.04, ge=0.75, le=1.35)
    color_saturation: float = Field(default=1.08, ge=0.60, le=1.60)
    color_sharpness: float = Field(default=0.35, ge=0.0, le=1.5)
    color_vignette: bool = False

    ken_burns: bool = False
    speed_factor: float = Field(default=1.0, ge=0.95, le=1.15)
    audio_pitch_shift: float = Field(default=1.02, ge=0.92, le=1.08)
    xfade_sec: float = Field(default=0.20, ge=0.0, le=1.0)
    auto_h264_proxy: bool = True
    run_visual_qa: bool = True

    intro_title_card: bool = False
    intro_duration_sec: float = Field(default=3.0, ge=1.0, le=6.0)
    outro_cta_card: bool = False
    outro_duration_sec: float = Field(default=4.0, ge=1.0, le=8.0)
    outro_cta_text: str = "Đừng quên LIKE, SHARE & SUBSCRIBE để đón xem video mới nhất!"


class ReviewConfig(BaseModel):
    input_video: Path
    output_dir: Path = Path("output_review")
    movie_title: str = "Review Video"
    content_type: ContentType = "movie_review"
    review_style: ReviewStyle = "storyteller"
    story_adherence: int = Field(default=8, ge=1, le=10)
    multi_voice_dialogue: bool = False
    duration_mode: Literal["auto", "manual"] = "auto"
    target_coverage_pct: int = Field(default=60, ge=5, le=90)
    target_duration_sec: int = Field(default=360, ge=1, le=86400)
    script_language: str = "vi"
    whisper_model: str = "base"
    source_srt: Optional[Path] = None
    generate_metadata: bool = True
    character_roster: List[Dict[str, str]] = Field(default_factory=list)
    ad_skip_mode: Literal["off", "auto", "manual"] = "auto"
    series_context: str = ""
    ad_skip_ranges: str = ""
    ad_skip_action: Literal["cut", "blur"] = "cut"
    elastic_av_sync: bool = True

    # Thumbnail options (v0.3.23)
    thumb_black_bars: bool = False
    thumb_bar_top_text: str = ""
    thumb_bar_bottom_text: str = ""
    thumb_timestamp_sec: Optional[float] = None

    clips: ClipRuleConfig = Field(default_factory=ClipRuleConfig)
    omnivoice: OmniVoiceConfig = Field(default_factory=OmniVoiceConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    subtitles: SubtitleConfig = Field(default_factory=SubtitleConfig)
    video: VideoOutputConfig = Field(default_factory=VideoOutputConfig)


def review_body_duration(cfg: ReviewConfig) -> float:
    """Length of the narrated body inside the requested final runtime."""
    fps = cfg.video.fps
    intro = review_intro_duration(cfg)
    outro = round(cfg.video.outro_duration_sec * fps) / fps if cfg.video.outro_cta_card else 0.0
    return cfg.target_duration_sec - intro - outro


def review_intro_duration(cfg: ReviewConfig) -> float:
    if not cfg.video.intro_title_card:
        return 0.0
    return round(cfg.video.intro_duration_sec * cfg.video.fps) / cfg.video.fps
