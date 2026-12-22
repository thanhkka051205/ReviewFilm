from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Tuple, BinaryIO, Dict, List, Literal, Optional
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
    r"research|antigravity|robotic|computer-use|(?:^|-)live(?:-|$)|embedding|"
    r"cyber|permissive|nano-banana|omni-flash|healthcare|"
    r"deep-think|veo-|lyria|aqa|music|imagen|learnlm|gemini-1\.|gemini-2\.0(?:-|$)|exp-"
)


# Release dates from Google Cloud/Firebase model lifecycle documentation (2026-12-15).
# Within a numbered family, use known release dates rather than confusing cost tier with age.
_GEMINI_RELEASES = {
    "gemini-4-neon": 20261118, "gemini-4-hydrogen": 20261112,
    "gemini-4-carbon": 20261110, "gemini-4-argon": 20261013,
    "gemini-3.8-flash": 20260902, "gemini-3.7-flash": 20260813,
    "gemini-3.6-flash": 20260721, "gemini-3.5-flash-lite": 20260721,
    "gemini-3.5-flash": 20260519, "gemini-3.1-flash-lite": 20260507,
    "gemini-3.1-pro-preview": 20260219, "gemini-2.5-flash-lite": 20250722,
    "gemini-2.5-flash": 20250617, "gemini-2.5-pro": 20250617,
}


def studio_gemini_allowed(name: str, *, google_only=False, review=False):
    """Apply the configured generation limit to numbered Gemini review models.

    Unknown moving aliases cannot guarantee the ceiling. Separate TTS and
    non-Google providers are not covered by this review-model policy.
    """
    import re
    low = str(name or "").strip().lower().removeprefix("models/")
    bare = low.rsplit("/", 1)[-1].split(":", 1)[0]
    if bare == "auto":
        return True
    if not bare.startswith("gemini-"):
        return not google_only
    match = re.match(r"gemini-(\d+)(?:\.(\d+))?(?:\.\d+)?(?:-|$)", bare)
    if not match:
        return False
    # The standalone catalog can be opened explicitly. Review jobs must
    # also enforce their ceiling for old settings and cached catalogs.
    cap = os.getenv("REVIEW_GEMINI_MAX_VERSION","4.0").strip().casefold()
    if cap == "auto" and not review:
        return True
    ceiling = re.fullmatch(r"(\d{1,3})(?:\.(\d{1,3}))?",cap)
    limit = (int(ceiling[1]),int(ceiling[2] or 0)) if ceiling else (4,0)
    if review:
        limit = min(limit, (4,0))
    return (int(match[1]), int(match[2] or 0)) <= limit


def gemini_model_sort_key(name: str):
    """Highest numbered family first; use published release dates within that family."""
    import re

    low = (name or "").strip().lower().removeprefix("models/")
    version = re.match(r"(?:gemini|gemma)-(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-|$)", low)
    order = tuple(-int(n or 0) for n in version.groups()) if version else (0, 0, 0)
    base = next((m for m in sorted(_GEMINI_RELEASES, key=len, reverse=True)
                 if low == m or low.startswith(m + "-")), "")
    date = _GEMINI_RELEASES.get(base, 0)
    if stamp := re.search(r"-(20\d{2})-(\d{2})-(\d{2})$", low):
        date = int("".join(stamp.groups()))
    elif stamp := re.search(r"-(\d{2})-(20\d{2})$", low):
        date = int(stamp[2] + stamp[1] + "01")
    tier = next((i for i, word in enumerate(("neon", "hydrogen", "carbon", "argon", "flash-lite", "flash", "pro"))
                 if "-" + word in low), 7)
    if tier in (4, 5):
        tier = 4 if "lite" not in low else 5
    revision = re.search(r"-(\d{3})$", low)
    return (low.startswith("gemma-"), *order, -date, tier, "preview" in low or "exp" in low,
            -int(revision[1]) if revision else 0, low)


# Offline fallback only. A successful API listing is authoritative for the key.
GEMINI_MODEL_CASCADE = sorted([
    "gemini-4-neon", "gemini-4-hydrogen", "gemini-4-carbon", "gemini-4-argon",
    "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash",
    "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.1-pro-preview",
], key=gemini_model_sort_key)

# General-purpose GPT models supporting text/image analysis. Do not auto-select specialized APIs.
OPENAI_MODEL_CASCADE = [
    "gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-6.1-sol",
    "gpt-6-luna", "gpt-6-sol", "gpt-6-astra", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna",
    "gpt-5.5", "gpt-5.4", "gpt-5.4-mini", "gpt-5.2",
]


def openai_model_eligible(name):
    import re
    return bool(re.fullmatch(r"gpt-(?:[4-9]|[1-9]\d)(?:\.\d+){0,2}"
                             r"(?:-(?:astra|sol|terra|luna|mini|nano))?(?:-20\d{2}-\d{2}-\d{2})?", name)
                or re.fullmatch(r"gpt-4o(?:-mini)?(?:-20\d{2}-\d{2}-\d{2})?", name))


def openai_model_sort_key(name):
    import re
    m = re.match(r"gpt-(\d+)(?:\.(\d+))?(?:\.(\d+))?", name)
    order = tuple(-int(n or 0) for n in m.groups()) if m else (0, 0, 0)
    base = re.sub(r"-20\d{2}-\d{2}-\d{2}$", "", name)
    rank = OPENAI_MODEL_CASCADE.index(base) if base in OPENAI_MODEL_CASCADE else len(OPENAI_MODEL_CASCADE)
    return (*order, rank, name != base, name)


_DISCOVER_LOCK = threading.Lock()
_DISCOVER_CACHE = {}


def discover_gemini_models(api_key, base_url="https://generativelanguage.googleapis.com/v1beta", *,
                           refresh=False, strict=False):
    """Load all pages per key. Keep a working catalog if a later refresh times out."""
    import hashlib
    import re
    import requests

    first_key = (split_api_keys(api_key) or [""])[0]
    if not first_key or (not refresh and len(first_key) < 20):
        return list(GEMINI_MODEL_CASCADE)
    endpoint = base_url.rstrip("/") + "/models"
    digest = (endpoint, hashlib.sha256(first_key.encode()).digest())
    now = time.monotonic()
    with _DISCOVER_LOCK:
        cached = _DISCOVER_CACHE.get(digest)
        if not refresh and cached and now < cached[0]:
            return list(cached[1])
    seen, ids = set(), set()
    params = {"pageSize": 1000}
    try:
        for _ in range(20):
            response = requests.get(endpoint, headers={"x-goog-api-key": first_key},
                                    params=dict(params), timeout=(3, 6))
            response.raise_for_status()
            page = response.json()
            for entry in page.get("models", []):
                name = entry.get("name","").removeprefix("models/").lower()
                if ("generateContent" in (entry.get("supportedGenerationMethods") or [])
                    and re.fullmatch(r"(?:gemini|gemma)-[a-z0-9._-]{1,95}", name)
                    and not re.search(GEMINI_EXCLUDE_RE, name)):
                    ids.add(name)
            token = page.get("nextPageToken")
            if not token:
                break
            if token in seen:
                raise ValueError("Google trả trùng trang danh sách model.")
            seen.add(token)
            params["pageToken"] = token
        else:
            raise ValueError("Danh sách model có quá nhiều trang.")
        if not ids:
            raise ValueError("Tài khoản chưa liệt kê model nào dùng được cho kịch bản.")
        pool = sorted([m for m in ids if m.startswith("gemini-")] or ids, key=gemini_model_sort_key)
        ttl = 300
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        if strict:
            raise
        pool, ttl = (cached[1] if cached else list(GEMINI_MODEL_CASCADE)), 30
        import studio_quota as q
        q.progress("Chưa nạp được danh sách Gemini mới. Tạm dùng danh sách dự phòng.")
    with _DISCOVER_LOCK:
        _DISCOVER_CACHE[digest] = (time.monotonic() + ttl, pool)
    return list(pool)


_VERIFIED_CACHE: Dict[str, tuple[float, List[str]]] = {}
_DEAD_MODELS: Dict[tuple[str, str], tuple[float, str]] = {}


def mark_gemini_model_dead(
    api_key: Optional[str], model: str, reason: str = "unavailable", ttl: float = 1800.0
) -> None:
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


def _review_candidates(names):
    # Keep the raw inventory separate from the list eligible for API calls.
    return [n for n in names if studio_gemini_allowed(n,google_only=True,review=True)]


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
        return _review_candidates(candidates or GEMINI_MODEL_CASCADE), []
    digest = hashlib.sha256(first_key.encode("utf-8", errors="ignore")).hexdigest()
    now = time.monotonic()
    with _DISCOVER_LOCK:
        cached = _VERIFIED_CACHE.get(digest)
        if cached and now - cached[0] < 900 and cached[1]:
            return _review_candidates(cached[1]), []

    pool = _review_candidates(candidates or discover_gemini_models(first_key, base_url=base_url))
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
    include_blocked: bool = False,
) -> List[str]:
    primary = (primary_model or "").strip().removeprefix("models/")
    if not studio_gemini_allowed(primary, google_only=True, review=True):
        primary="auto"
    if not include_cascade and primary and primary.lower() != "auto":
        return [primary]
    pool = discover_gemini_models(api_key)
    ordered = sorted(set(_review_candidates(pool)), key=gemini_model_sort_key)
    # Probe results never outrank newly discovered releases.
    live = [m for m in ordered if include_blocked or not is_gemini_model_dead(api_key, m)]
    if primary and primary.lower() != "auto" and (include_blocked or not is_gemini_model_dead(api_key, primary)):
        key = (split_api_keys(api_key) or [""])[0]
        if len(key) < 20 or primary in ordered:
            live = [primary] + [m for m in live if m != primary]
    return live or ordered


def gemini_pairs(primary_model, keys, *, include_blocked=False):
    """Transpose per-key catalogs so Auto exhausts a version before falling back."""
    by_key = {k: build_gemini_model_candidates(primary_model, k, include_blocked=include_blocked) for k in keys}
    ranked = sorted({m for pool in by_key.values() for m in pool}, key=gemini_model_sort_key)
    explicit = str(primary_model or "").strip().removeprefix("models/")
    if explicit in ranked:
        ranked.remove(explicit)
        ranked.insert(0, explicit)
    return [(m, k) for m in ranked for k in by_key if m in by_key[k]]


def discover_openai_models(api_key, base_url="https://api.openai.com/v1", *, refresh=False, strict=False):
    import hashlib
    import requests
    first_key = (split_api_keys(api_key) or [""])[0]
    if not first_key or (not refresh and len(first_key) < 20):
        return list(OPENAI_MODEL_CASCADE)
    endpoint = (base_url or "https://api.openai.com/v1").rstrip("/") + "/models"
    digest = (endpoint, hashlib.sha256(first_key.encode()).digest())
    with _DISCOVER_LOCK:
        cached = _DISCOVER_CACHE.get(digest)
        if not refresh and cached and time.monotonic() < cached[0]:
            return list(cached[1])
    try:
        response = requests.get(endpoint, headers={"Authorization": "Bearer " + first_key}, timeout=(3, 8))
        response.raise_for_status()
        ids = {row["id"] for row in response.json()["data"] if openai_model_eligible(row["id"])}
        if not ids:
            raise ValueError("Khong co model GPT viet/nhin phu hop trong tai khoan.")
        pool, ttl = sorted(ids, key=openai_model_sort_key), 300
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        if strict:
            raise
        pool, ttl = (cached[1] if cached else list(OPENAI_MODEL_CASCADE)), 30
        import studio_quota as q
        q.progress("Chua nap duoc danh sach OpenAI. Tam dung danh sach du phong.")
    with _DISCOVER_LOCK:
        _DISCOVER_CACHE[digest] = (time.monotonic() + ttl, pool)
    return list(pool)


def openai_pairs(primary_model, keys, base_url="https://api.openai.com/v1"):
    explicit = str(primary_model or "auto").strip()
    by_key = {k: discover_openai_models(k, base_url) for k in keys}
    if explicit.lower() != "auto":
        # Manual selections remain supported, including older model IDs.
        for pool in by_key.values():
            if explicit not in pool:
                pool.insert(0, explicit)
    ranked = sorted({m for pool in by_key.values() for m in pool}, key=openai_model_sort_key)
    if explicit in ranked:
        ranked.remove(explicit)
        ranked.insert(0, explicit)
    return [(m, k) for m in ranked for k in by_key if m in by_key[k]]


def gemini_generate_with_fallback(
    client, primary_model, contents, gen_config, allow_model_fallback=False, api_keys=None, timeout_ms=150000
):
    import studio_quota as q

    outer_managed = q.managed()
    raw_model = (primary_model or "auto").strip().removeprefix("models/")
    if not studio_gemini_allowed(raw_model, google_only=True, review=True):
        raw_model = "auto"
    chosen = q.current_model(None) if outer_managed else None
    if not chosen:
        if raw_model.lower()=="auto":
            options=build_gemini_model_candidates("auto",(api_keys or [None])[0])
            if not options:
                raise ValueError("Không còn Gemini đáp ứng giới hạn của Review.")
            chosen=options[0]
        else:
            chosen=raw_model

    if not studio_gemini_allowed(chosen, review=True):
        raise ValueError("Model Gemini vượt giới hạn của Review.")
    if outer_managed:
        return client.models.generate_content(model=chosen,contents=contents,config=gen_config)
    if not allow_model_fallback and raw_model.lower()!="auto":
        # Explicit single-model calls outside the batch router retain their caller's restriction.
        def fixed():
            return client.models.generate_content(model=chosen,contents=contents,config=gen_config)
        return q.controlled(fixed,stage="Tạo nội dung",service="Gemini SDK",model=chosen,key=id(client))
    candidates=[chosen]
    if allow_model_fallback or raw_model.lower()=="auto":
        candidates.extend(m for m in build_gemini_model_candidates("auto",(api_keys or [None])[0])
                          if m!=chosen and studio_gemini_allowed(m,google_only=True))
    last=None
    for candidate in dict.fromkeys(candidates):
        try:
            return q.controlled(lambda:client.models.generate_content(model=candidate,contents=contents,config=gen_config),
                                stage="Tạo nội dung",service="Gemini SDK",model=candidate,
                                key=(api_keys or [id(client)])[0],max_rate_retries=0)
        except q.QuotaStop as exc:
            last=exc
        except Exception as exc:
            if not q.transport_error(exc):raise
            last=exc
    raise last or ValueError("Không có model phù hợp.")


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
    child_env=None
    if cmd and Path(str(cmd[0])).stem.lower()=="ffmpeg" and any(x in cmd for x in ("h264_nvenc","h264_amf","h264_qsv")):
        from studio_quota import option740
        if option740("gpu740"):
            child_env={k:v for k,v in os.environ.items() if not (k in ("CUDA_VISIBLE_DEVICES","HIP_VISIBLE_DEVICES","ROCR_VISIBLE_DEVICES") and v=="-1")}
    proc = subprocess.Popen(
        cmd,
        env=child_env,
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

    max_clip_sec: float = Field(default=8.0, gt=0.0, le=14.0)
    min_clip_sec: float = Field(default=6.0, gt=0.5, le=14.0)
    min_gap_sec: float = Field(default=0.0, ge=0.0)
    scene_threshold: float = Field(default=0.32, ge=0.05, le=0.95)

    @field_validator("max_clip_sec")
    @classmethod
    def enforce_max_14s(cls, v: float) -> float:
        if v > 14.0:
            raise ValueError("max_clip_sec must be <= 14.0 seconds.")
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
        "local",
        "vieneu_clone",
        "external",
        "vibevoice_tts",
        "voicebox_tts",
        "vieneu_tts",
        "api",
        "edge_tts",
        "gemini_tts",
        "piper_tts",
        "openai_tts",
        "elevenlabs_tts",
        "azure_tts",
    ] = Field(
        default=("vieneu_tts" if os.getenv("OMNIVOICE_MODE") == "cit_tts" else os.getenv("OMNIVOICE_MODE", "local"))  # type: ignore[arg-type]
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
    pronunciation: Dict[str, str] = Field(default_factory=dict)
    aliases: Dict[str, str] = Field(default_factory=dict)
    external_srt: Optional[str] = None
    vibevoice_base_url: str = "http://127.0.0.1:8000"
    vibevoice_voice: str = "Carter"
    voicebox_voice: str = "default"
    cit_threads: int = Field(default=0, ge=0, le=32)
    cit_model: str = "VieNeu-TTS v3 Turbo"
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
        "pause_ms": 500,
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
        "pause_ms": 500,
        "max_pause_ms": 850,
        "tone": "Trẻ trung, cuốn hút, vào thẳng xung đột, nối mạch nhanh gọn; ngắt nhịp 0.50-0.85s.",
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
        "pause_ms": 500,
        "max_pause_ms": 800,
        "tone": "Linh hoạt, dí dỏm, bắt đúng nhịp tình huống hài.",
    },
    "fantasy": {
        "cit_voice": "Thái Sơn",
        "speed": 1.06,
        "pause_ms": 560,
        "max_pause_ms": 950,
        "tone": "Rõ quy tắc thế giới ngay khi chi phối hành động.",
    },
    "drama": {
        "cit_voice": "Ngọc Huyền",
        "speed": 1.02,
        "pause_ms": 630,
        "max_pause_ms": 950,
        "tone": "Gần gũi, theo mạch quyết định và hệ quả giữa các nhân vật.",
    },
    "short_drama": {
        "cit_voice": "Ngọc Trân",
        "speed": 1.13,
        "pause_ms": 510,
        "max_pause_ms": 850,
        "tone": "Vào thẳng xung đột, chuyển nhịp theo từng lần đổi thế.",
    },
    "documentary": {
        "cit_voice": "Mai Anh",
        "speed": 1.0,
        "pause_ms": 620,
        "max_pause_ms": 980,
        "tone": "Rõ sự kiện, mốc thời gian, phân biệt lời kể với điều đã xác nhận.",
    },
    "gaming_story": {
        "cit_voice": "Đức Trí",
        "speed": 1.12,
        "pause_ms": 510,
        "max_pause_ms": 900,
        "tone": "Nhanh, rõ mục tiêu và kết quả từng nhiệm vụ.",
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
    model: str = Field(default=os.getenv("LLM_MODEL", "local-model" if os.getenv("LLM_PROVIDER") == "openai_compatible" else "auto"))
    vision_model: Optional[str] = Field(default=os.getenv("LLM_VISION_MODEL") or None)
    billing_mode: Literal["legacy", "free", "paid", "all"] = "legacy"
    free_project_confirmed: bool = False
    offline_pipeline: bool = False
    local_vision_model: str = "qwen2.5vl:3b"
    local_vision_policy: Literal["auto", "full", "dialogue"] = "auto"
    studio_gemini_ceiling: bool = False  # Review Studio writer; classic API compatibility remains separate
    api_key: Optional[str] = Field(default=None)
    fallback_gemini_key: Optional[str] = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY") or None)
    fallback_openai_key: Optional[str] = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY") or None)
    fallback_openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_FALLBACK_MODEL", "auto"))
    fallback_gemini_model: str = Field(default_factory=lambda: os.getenv("GEMINI_FALLBACK_MODEL", "auto"))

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

    # Stable black-border rectangle (width, height, x, y), inferred from source only.
    content_rect: Optional[Tuple[int, int, int, int]] = None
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
    speed_factor: float = Field(default=1.0, ge=1.0, le=1.0)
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
    ai_audit: bool = False
    dialogue_lang: Literal["auto", "zh", "ja", "vi", "en", "ko"] = "auto"
    subtitle_local: bool = False
    source_mode740: Literal["auto","screen","speech","both"] = "auto"
    subtitle_quality: Literal["fast","balanced","accurate"] = "balanced"
    subtitle_ocr: Literal["auto","vse","tesseract","gemini","smart","paddle","raster"] = "auto"
    subtitle_screen_lang: Literal["auto","vi","en","ja","zh","zh-tw","ko"] = "vi"
    subtitle_region: Literal["bottom","full"] = "bottom"
    subtitle_audio_track: int = Field(default=0,ge=0,le=31)
    character_roster: List[Dict[str, str]] = Field(default_factory=list)
    ad_skip_mode: Literal["off", "auto", "manual"] = "auto"
    series_context: str = ""
    perspective: str = "story"
    focus: str = ""
    story_context: str = Field(default="", max_length=12000)
    story_url: str = Field(default="", max_length=2048)
    grounded: bool = False
    edit_profile: Literal["legacy", "lucia_story_v1"] = "legacy"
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

    @model_validator(mode="after")
    def reference_mode(self):
        if self.edit_profile == "lucia_story_v1":
            self.clips.min_gap_sec = 0.0
            self.video.xfade_sec = 0.0
            self.video.intro_title_card = self.video.outro_cta_card = False
            self.video.ken_burns = self.video.mirror_flip = False
            self.video.anti_cid_slight_crop = self.video.color_grade_anti_cid = False
            self.video.crop_remove_hardsub = self.video.auto_detect_sub_region = False
            self.video.blur_hardsub = self.video.smart_face_reframe = False
            self.video.crop_bottom_pct = self.video.crop_top_pct = 0.0
            self.video.delogo_rect = None
            self.video.audio_pitch_shift = 1.0
            self.elastic_av_sync = False
        elif self.clips.min_gap_sec < 0.0:
            self.clips.min_gap_sec = 0.0
        return self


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
