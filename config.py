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


def split_api_keys(raw_key: Optional[str]) -> List[str]:
    """Allow comma/newline-separated API keys for automatic rotation on 429."""
    if not raw_key:
        return []
    import re

    return [k.strip() for k in re.split(r"[,\n;]+", str(raw_key)) if k.strip()]


def chat_json(client, **kwargs):
    # Some compatible endpoints implement chat but not response_format.
    try:
        return client.chat.completions.create(**kwargs)
    except Exception as exc:
        if getattr(exc, "status_code", 0) not in (400, 422) or not any(
            k in str(exc).lower() for k in ("response_format", "json_object")
        ):
            raise
        kwargs.pop("response_format", None)
        return client.chat.completions.create(**kwargs)


GEMINI_EXCLUDE_RE = (
    r"tts|embedd|realtime|whisper|moderation|image|audio|transcribe|dall-e|agent|"
    r"research|antigravity|robotic|computer-use|live-|native-audio|embedding|"
    r"deep-think|veo-|lyria|aqa|music|imagen|learnlm|argon|carbon"
)

GEMINI_MODEL_CASCADE: List[str] = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.1-pro-preview",
    "gemini-4-hydrogen",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
]

_DISCOVER_LOCK = threading.Lock()
_DISCOVER_CACHE: Dict[str, tuple[float, List[str]]] = {}


def gemini_model_sort_key(name: str):
    import re

    low = (name or "").strip().lower().removeprefix("models/")
    is_gemma = 1 if low.startswith("gemma-") else 0
    m = re.search(r"(?:gemini|gemma)-(\d+)(?:\.(\d+))?(?:\.(\d+))?", low)
    major = int(m.group(1)) if m else 0
    minor = int(m.group(2) or 0) if m else 0
    patch = int(m.group(3) or 0) if m else 0
    if "flash" in low and "lite" not in low:
        tier = 0
    elif "lite" in low:
        tier = 1
    elif "pro" in low:
        tier = 2
    else:
        tier = 3
    stability = 1 if any(tok in low for tok in ("preview", "exp", "latest")) else 0
    is_experimental = 1 if tier == 3 else 0
    return (is_gemma, is_experimental, -major, -minor, -patch, tier, stability, low)


def discover_gemini_models(
    api_key: Optional[str], base_url: str = "https://generativelanguage.googleapis.com/v1beta"
) -> List[str]:
    import hashlib
    import re
    import requests

    keys = split_api_keys(api_key)
    first_key = keys[0] if keys else ""
    if not first_key or not first_key.startswith(("AIza", "AQ.")) or len(first_key) < 20:
        return list(GEMINI_MODEL_CASCADE)
    digest = hashlib.sha256(first_key.encode("utf-8", errors="ignore")).hexdigest()
    now = time.monotonic()
    with _DISCOVER_LOCK:
        cached = _DISCOVER_CACHE.get(digest)
        if cached and now - cached[0] < 600:
            return list(cached[1])
    discovered: List[str] = []
    try:
        resp = requests.get(
            base_url.rstrip("/") + "/models",
            headers={"x-goog-api-key": first_key},
            params={"pageSize": 1000},
            timeout=(4, 8),
        )
        if resp.ok:
            data = resp.json()
            ids = [
                it["name"].removeprefix("models/")
                for it in data.get("models", [])
                if "generateContent" in it.get("supportedGenerationMethods", [])
            ]
            discovered = [
                x
                for x in sorted(set(ids), key=gemini_model_sort_key)
                if x.startswith(("gemini-", "gemma-"))
                and not re.search(GEMINI_EXCLUDE_RE, x.lower())
            ]
    except Exception:
        discovered = []
    gemini_only = [m for m in discovered if m.startswith("gemini-")]
    pool = gemini_only if gemini_only else discovered
    if not pool:
        pool = list(GEMINI_MODEL_CASCADE)
    pool.sort(key=gemini_model_sort_key)
    with _DISCOVER_LOCK:
        _DISCOVER_CACHE[digest] = (now, pool)
    return list(pool)


_VERIFIED_CACHE: Dict[str, tuple[float, List[str]]] = {}
_DEAD_MODELS: Dict[tuple[str, str], tuple[float, str]] = {}


def mark_gemini_model_dead(api_key: Optional[str], model: str, reason: str = "unavailable", ttl: float = 1800.0) -> None:
    import hashlib
    keys = split_api_keys(api_key) or [str(api_key or "")]
    clean = (model or "").strip().removeprefix("models/")
    if not clean:
        return
    exp = time.monotonic() + max(60.0, ttl)
    with _DISCOVER_LOCK:
        for k in keys:
            digest = hashlib.sha256(k.encode("utf-8", errors="ignore")).hexdigest()
            _DEAD_MODELS[(digest, clean)] = (exp, reason)
            cached = _VERIFIED_CACHE.get(digest)
            if cached:
                _VERIFIED_CACHE[digest] = (cached[0], [m for m in cached[1] if m != clean])


def is_gemini_model_dead(api_key: Optional[str], model: str) -> Optional[str]:
    import hashlib
    keys = split_api_keys(api_key) or [str(api_key or "")]
    clean = (model or "").strip().removeprefix("models/")
    now = time.monotonic()
    reasons = []
    with _DISCOVER_LOCK:
        for k in keys:
            digest = hashlib.sha256(k.encode("utf-8", errors="ignore")).hexdigest()
            entry = _DEAD_MODELS.get((digest, clean))
            if entry:
                if entry[0] > now:
                    reasons.append(entry[1])
                else:
                    _DEAD_MODELS.pop((digest, clean), None)
    return reasons[0] if len(reasons) == len(keys) and reasons else None


def probe_gemini_models(
    api_key: Optional[str],
    candidates: Optional[List[str]] = None,
    *,
    base_url: str = "https://generativelanguage.googleapis.com/v1beta",
    timeout_s: float = 6.0,
    max_probe: int = 5,
) -> tuple[List[str], List[tuple[str, str]]]:
    """Actively test candidate Gemini models with a tiny JSON request and cache working order."""
    import hashlib
    import requests

    keys = split_api_keys(api_key)
    first_key = keys[0] if keys else ""
    if not first_key or not first_key.startswith(("AIza", "AQ.")) or len(first_key) < 20:
        return list(candidates or GEMINI_MODEL_CASCADE), []
    digest = hashlib.sha256(first_key.encode("utf-8", errors="ignore")).hexdigest()
    now = time.monotonic()
    with _DISCOVER_LOCK:
        cached = _VERIFIED_CACHE.get(digest)
        if cached and now - cached[0] < 900 and cached[1]:
            return list(cached[1]), []

    pool = list(candidates or discover_gemini_models(first_key, base_url=base_url))
    working: List[str] = []
    failed: List[tuple[str, str]] = []
    for m in pool[: max(1, max_probe)]:
        if is_gemini_model_dead(first_key, m):
            continue
        try:
            resp = requests.post(
                f"{base_url.rstrip('/')}/models/{m}:generateContent",
                headers={"x-goog-api-key": first_key, "Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": 'Return JSON: {"ok": 1}'}]}],
                    "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 16},
                },
                timeout=(4, timeout_s),
            )
            if resp.ok:
                working.append(m)
            else:
                reason = f"HTTP {resp.status_code}"
                failed.append((m, reason))
                if resp.status_code in (400, 404):
                    mark_gemini_model_dead(first_key, m, reason, ttl=3600.0)
                elif resp.status_code == 429:
                    mark_gemini_model_dead(first_key, m, reason, ttl=300.0)
        except Exception as exc:
            failed.append((m, type(exc).__name__))
    if working:
        with _DISCOVER_LOCK:
            _VERIFIED_CACHE[digest] = (now, list(working))
    return working, failed


def build_gemini_model_candidates(
    primary_model: Optional[str],
    api_key: Optional[str] = None,
    *,
    include_cascade: bool = True,
) -> List[str]:
    import hashlib

    primary = (primary_model or "").strip().removeprefix("models/")
    pool = discover_gemini_models(api_key) if include_cascade else []
    keys = split_api_keys(api_key)
    first_key = keys[0] if keys else ""
    verified: List[str] = []
    if first_key:
        digest = hashlib.sha256(first_key.encode("utf-8", errors="ignore")).hexdigest()
        with _DISCOVER_LOCK:
            cached = _VERIFIED_CACHE.get(digest)
            if cached and time.monotonic() - cached[0] < 900:
                verified = list(cached[1])
    ordered = []
    for m in verified + pool:
        if m not in ordered and not is_gemini_model_dead(api_key, m):
            ordered.append(m)
    if not ordered:
        ordered = list(pool or GEMINI_MODEL_CASCADE)
    if not primary or primary.lower() == "auto":
        return ordered
    if not include_cascade:
        return [primary]
    # If using a real Google AIza key and saved primary isn't in discovered models, prefer verified/discovered models first.
    if first_key.startswith(("AIza", "AQ.")) and len(first_key) >= 20 and pool and primary not in pool:
        return ordered
    return [primary] + [m for m in ordered if m != primary]


def gemini_generate_with_fallback(
    client, primary_model, contents, gen_config, allow_model_fallback=False, api_keys=None, timeout_ms=150000
):
    import studio_quota as q

    raw_model = (primary_model or "auto").strip().removeprefix("models/")
    if q.managed():
        chosen = q.current_model(None) or (GEMINI_MODEL_CASCADE[0] if raw_model.lower() == "auto" else raw_model)
    else:
        chosen = GEMINI_MODEL_CASCADE[0] if raw_model.lower() == "auto" else raw_model

    def run():
        active = client
        for attempt in range(3):
            try:
                return active.models.generate_content(
                    model=chosen if attempt < 2 else "gemini-3.5-flash-lite", contents=contents, config=gen_config
                )
            except Exception as exc:
                info = q.inspect_limit(exc)
                if info:
                    if not attempt and info == ("rate", 0) and api_keys and len(api_keys) > 1:
                        from google import genai

                        active = genai.Client(
                            api_key=api_keys[1],
                            http_options={"timeout": timeout_ms, "retry_options": {"attempts": 1}},
                        )
                        continue
                    raise
                if attempt >= (2 if allow_model_fallback else 1) or not any(
                    word in str(exc).upper() for word in ("503", "UNAVAILABLE", "502 BAD GATEWAY")
                ):
                    raise
                time.sleep(1.5)

    if q.managed():
        return run()
    return q.controlled(run, stage="Tạo nội dung", service="Gemini SDK", model=chosen, key=id(client))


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
    "donghua_3d",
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
    "anime",
    "kiem_hiep",
    "hh3d",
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
        "local", "cit_tts", "vieneu_tts", "api", "edge_tts", "gemini_tts", "piper_tts", "openai_tts", "elevenlabs_tts", "azure_tts"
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
    num_step: int = Field(default=40, ge=8, le=64)  # Higher diffusion steps for closer clone fidelity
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

    # CIT Voice Studio (VieNeu-TTS v3 Turbo 48kHz local API at http://127.0.0.1:8001)
    cit_base_url: str = Field(default=os.getenv("CIT_TTS_BASE_URL", "http://127.0.0.1:8001"))
    cit_api_key: Optional[str] = Field(default=os.getenv("CIT_TTS_API_KEY") or None)
    cit_voice_id: str = Field(default=os.getenv("CIT_TTS_VOICE", "Thiện Minh"))

    # Direct VieNeu-TTS Python SDK (CPU ONNX / CUDA PyTorch 48kHz)
    vieneu_voice_id: str = Field(default=os.getenv("VIENEU_TTS_VOICE", "Thiện Minh"))

    # HTTP API mode
    api_url: str = Field(default=os.getenv("OMNIVOICE_API_URL", "http://localhost:8000"))
    api_key: Optional[str] = Field(default=os.getenv("OMNIVOICE_API_KEY") or None)
    voice_name: Optional[str] = Field(default=os.getenv("OMNIVOICE_VOICE_NAME") or None)


GENRE_VOICE_PROFILES: Dict[str, dict] = {
    "donghua_3d": {
        "cit_voice": "Thiện Minh",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.10,
        "pause_ms": 500,
        "max_pause_ms": 900,
        "tone": "Hào sảng, dứt khoát, nhấn mạnh chiêu thức, cảnh giới và bước ngoặt chiến đấu; ngắt nhịp gọn 0.5-0.9s.",
    },
    "action": {
        "cit_voice": "Hải Đăng",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.14,
        "pause_ms": 450,
        "max_pause_ms": 800,
        "tone": "Căng thẳng, dồn dập, tốc độ nhanh gọn theo từng pha ra đòn và phản kích; ngắt nhịp dưới 0.8s.",
    },
    "wuxia": {
        "cit_voice": "Minh Đức",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.06,
        "pause_ms": 600,
        "max_pause_ms": 950,
        "tone": "Trầm hùng, cổ phong, rõ tên môn phái, bí kíp và ân oán giang hồ; ngắt nhịp 0.6-0.95s.",
    },
    "romance": {
        "cit_voice": "Trúc Ly",
        "edge_voice": "vi-VN-HoaiMyNeural",
        "speed": 1.02,
        "pause_ms": 650,
        "max_pause_ms": 1000,
        "tone": "Truyền cảm, mềm mại, nhấn khoảnh khắc tâm lý và đối đáp tinh tế; ngắt nhịp tối đa 1s.",
    },
    "anime_recap": {
        "cit_voice": "Adam bựa",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.12,
        "pause_ms": 450,
        "max_pause_ms": 850,
        "tone": "Trẻ trung, cuốn hút, vào thẳng xung đột, nối mạch nhanh gọn; ngắt nhịp 0.45-0.85s.",
    },
    "mystery": {
        "cit_voice": "Thiện Minh",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.04,
        "pause_ms": 600,
        "max_pause_ms": 950,
        "tone": "Bí ẩn, sắc sảo, giữ nhịp suy luận rõ ràng giữa manh mối và lời khai.",
    },
    "horror": {
        "cit_voice": "Thùy Dung",
        "edge_voice": "vi-VN-HoaiMyNeural",
        "speed": 1.00,
        "pause_ms": 700,
        "max_pause_ms": 1000,
        "tone": "Rùng rợn, tiết chế, giữ độ căng thẳng nhưng không ngắt quãng quá 1 giây.",
    },
    "comedy": {
        "cit_voice": "Adam bựa",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.12,
        "pause_ms": 450,
        "max_pause_ms": 800,
        "tone": "Linh hoạt, dí dỏm, bắt đúng nhịp tình huống hài.",
    },
    "movie_review": {
        "cit_voice": "Thiện Minh",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.08,
        "pause_ms": 500,
        "max_pause_ms": 950,
        "tone": "Kể chuyện tự nhiên, truyền cảm, bám sát nhân vật và mạch phim; ngắt nhịp 0.5-0.95s.",
    },
}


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
    enable_web_search: bool = True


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
    orig_audio_volume: float = 0.0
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
    whisper_model: str = "large-v3-turbo"
    source_srt: Optional[Path] = None
    generate_metadata: bool = True
    character_roster: List[Dict[str, str]] = Field(default_factory=list)
    ad_skip_mode: Literal["off", "auto", "manual"] = "auto"
    series_context: str = ""
    story_context: str = Field(default="", max_length=12000)
    story_url: str = Field(default="", max_length=2048)
    grounded: bool = False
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
