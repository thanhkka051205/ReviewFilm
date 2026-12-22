"""Unified Multi-Provider Free-First AI Router for Auto Review Studio 7.74 R2.

Supported providers (NO Ollama):
- gemini: Google Gemini API (strictly checks model_access.GEMINI_DUAL + user free-tier confirmation)
- openrouter: OpenRouter (strictly requires numeric pricing.prompt == 0 and pricing.completion == 0)
- groq: GroqCloud (requires explicit user free-tier confirmation; no blanket assumption)
- nvidia_nim: NVIDIA NIM hosted endpoints (requires explicit user free-tier confirmation)
- siliconflow: SiliconFlow (strictly whitelist-only + explicit free-tier confirmation)
- deepseek: DeepSeek API (api.deepseek.com; NO verified free tier — always blocked in free_only mode)

Guarantees:
- Never logs API keys (strict redaction).
- Never guesses vision capability from model name strings; relies strictly on API metadata
  (or documented Gemini multimodal models in model_access.GEMINI_DUAL).
- Never sends images to text-only or unknown-modality models.
- Never silently calls an unverified/paid model in free_only mode.
- Per-(provider, model, key) cooldown on 429/503/timeout/404.
- Prefers last successful model for the same capability (text vs vision).
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

import requests

PROVIDER_SPECS: dict[str, dict[str, Any]] = {
    "gemini": {
        "label": "Google Gemini",
        "env_key": "GEMINI_API_KEY",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "protocol": "gemini",
        "free_tier_verified": True,
        "notes": "Chỉ coi là miễn phí khi model nằm trong model_access.GEMINI_DUAL VÀ đã xác nhận dự án Free Tier.",
    },
    "openrouter": {
        "label": "OpenRouter",
        "env_key": "OPENROUTER_API_KEY",
        "base_url": "https://openrouter.ai/api/v1",
        "protocol": "openai",
        "free_tier_verified": True,
        "notes": "Chỉ chấp nhận model có metadata giá pricing.prompt == 0 và pricing.completion == 0.",
    },
    "groq": {
        "label": "GroqCloud",
        "env_key": "GROQ_API_KEY",
        "base_url": "https://api.groq.com/openai/v1",
        "protocol": "openai",
        "free_tier_verified": False,
        "requires_confirmation": True,
        "notes": "Cần xác nhận tài khoản Groq thuộc Free plan (từ 14/12/2026 giới hạn 10 RPM, 100 RPD).",
    },
    "nvidia_nim": {
        "label": "NVIDIA NIM",
        "env_key": "NVIDIA_API_KEY",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "protocol": "openai",
        "free_tier_verified": False,
        "requires_confirmation": True,
        "notes": "Cần xác nhận tài khoản NVIDIA Build đang ở hạn mức miễn phí prototyping.",
    },
    "siliconflow": {
        "label": "SiliconFlow",
        "env_key": "SILICONFLOW_API_KEY",
        "base_url": "https://api.siliconflow.cn/v1",
        "protocol": "openai",
        "free_tier_verified": False,
        "requires_confirmation": True,
        "free_whitelist": {"tencent/Hunyuan-MT-7B", "PaddlePaddle/PaddleOCR-VL-1.5"},
        "notes": "Chỉ cho phép whitelist model miễn phí khi đã xác nhận tài khoản (không dùng model trả phí).",
    },
    "deepseek": {
        "label": "DeepSeek",
        "env_key": "DEEPSEEK_API_KEY",
        "base_url": "https://api.deepseek.com",
        "protocol": "openai",
        "free_tier_verified": False,
        "notes": "API trực tiếp trả phí; luôn bị chặn trong chế độ chỉ dùng miễn phí.",
    },
}

_RETIRED_RE = re.compile(
    r"^(?:"
    r"gemini-1\.5-|gemini-2\.0-|gemini-2\.5-(?:pro|flash)(?!-lite)(?:$|-)|"
    r"deepseek-chat$|deepseek-reasoner$|"
    r"llama-3\.1-8b-instant$|llama-3\.3-70b-versatile$"
    r")",
    re.I,
)
_NON_CHAT_RE = re.compile(
    r"(?:embed|rerank|tts|stt|whisper|transcribe|orpheus|guard|safety|imagen|image-edit|qwen-image|trellis|pose|tabular|relational)",
    re.I,
)
_SECRET_REDACT_RE = re.compile(
    r"(?:AIza[0-9A-Za-z\-_]{16,}|sk-[0-9A-Za-z\-_]{16,}|gsk_[0-9A-Za-z\-_]{16,}|nvapi-[0-9A-Za-z\-_]{16,})"
)

_LOCK = threading.Lock()
_CATALOG_CACHE: dict[tuple[str, str], tuple[float, list[dict[str, Any]]]] = {}
_COOLDOWNS: dict[tuple[str, str, str], float] = {}
_PREFERRED: dict[tuple[bool, bool], tuple[str, str]] = {}
_KEY_RR: dict[str, int] = {}


def redact(text: str) -> str:
    return _SECRET_REDACT_RE.sub("[REDACTED_KEY]", str(text or ""))


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _split_keys(raw: str) -> list[str]:
    if not raw:
        return []
    return [k.strip() for k in re.split(r"[\s,;]+", str(raw)) if len(k.strip()) >= 8]


def get_keys(provider: str, extra_keys: dict[str, str] | None = None) -> list[str]:
    spec = PROVIDER_SPECS.get(provider)
    if not spec:
        return []
    raw = ""
    if extra_keys and extra_keys.get(provider):
        raw = extra_keys[provider]
    elif os.getenv(spec["env_key"]):
        raw = os.getenv(spec["env_key"], "")
    return _split_keys(raw)


def _is_in_cooldown(provider: str, model: str, key: str) -> bool:
    kh = _key_hash(key)
    with _LOCK:
        return _COOLDOWNS.get((provider, model, kh), 0.0) > time.monotonic()


def mark_cooldown(provider: str, model: str, key: str, seconds: float) -> None:
    kh = _key_hash(key)
    with _LOCK:
        deadline = time.monotonic() + max(5.0, float(seconds))
        prev = _COOLDOWNS.get((provider, model, kh), 0.0)
        _COOLDOWNS[(provider, model, kh)] = max(prev, deadline)


def clear_cooldowns() -> None:
    with _LOCK:
        _COOLDOWNS.clear()
        _PREFERRED.clear()



_GEN_ONLY_RE = re.compile(r"(?:^|[-_/])(?:imagen|nano-banana|veo|lyria|tts|stt|whisper|embedding|embed|rerank)(?:$|[-_/.:])|gemini-.*-image", re.I)

def _is_analysis_suitable(model_id: str) -> bool:
    return not _GEN_ONLY_RE.search(str(model_id or ""))

def _infer_vision_from_metadata(provider: str, model_id: str, entry: dict[str, Any]) -> bool | None:
    """Strictly determine vision support from API metadata — never guess from model name regex."""
    arch = entry.get("architecture") or {}
    inputs = arch.get("input_modalities") or entry.get("input_modalities")
    if isinstance(inputs, list):
        return "image" in inputs
    # Explicit documented boolean/list metadata
    caps = entry.get("capabilities")
    if isinstance(caps, dict) and isinstance(caps.get("vision"), bool):
        return caps["vision"]
    if provider == "gemini":
        from model_access import GEMINI_DUAL, GEMINI_PAID
        if model_id in GEMINI_DUAL or model_id in GEMINI_PAID:
            return True
    return None  # Unknown modality — MUST NOT receive images until verified


def _is_verified_free_entry(
    provider: str,
    model_id: str,
    entry: dict[str, Any],
    confirmed_free_providers: set[str] | None = None,
) -> bool:
    """Strict cost guard: never assume a model is free without explicit metadata or confirmation."""
    confirmed = confirmed_free_providers or set()
    spec = PROVIDER_SPECS[provider]
    if provider == "gemini":
        from model_access import GEMINI_DUAL
        return (model_id in GEMINI_DUAL) and ("gemini" in confirmed)
    if provider == "openrouter":
        pricing = entry.get("pricing")
        if not isinstance(pricing, dict) or not {"prompt", "completion"} <= pricing.keys():
            return False  # Missing pricing metadata -> NEVER assume free!
        try:
            p_val = Decimal(str(pricing["prompt"]))
            c_val = Decimal(str(pricing["completion"]))
            return p_val.is_finite() and c_val.is_finite() and p_val == 0 and c_val == 0
        except (InvalidOperation, ValueError, TypeError):
            return False
    if provider == "siliconflow":
        return (model_id in spec.get("free_whitelist", set())) and ("siliconflow" in confirmed)
    if provider == "deepseek":
        return False  # No verified free tier on direct DeepSeek API
    if spec.get("requires_confirmation"):
        return provider in confirmed
    return False


def discover_models(
    provider: str,
    api_key: str,
    *,
    confirmed_free_providers: set[str] | None = None,
    refresh: bool = False,
    timeout: float = 10.0,
) -> list[dict[str, Any]]:
    spec = PROVIDER_SPECS.get(provider)
    if not spec or not api_key:
        return []
    kh = _key_hash(api_key)
    cache_key = (provider, kh)
    now = time.monotonic()
    with _LOCK:
        cached = _CATALOG_CACHE.get(cache_key)
        raw_items = cached[1] if (not refresh and cached and cached[0] > now) else None

    if raw_items is None:
        url = spec["base_url"].rstrip("/") + "/models"
        headers = (
            {"x-goog-api-key": api_key}
            if spec["protocol"] == "gemini"
            else {"Authorization": f"Bearer {api_key}"}
        )
        resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=False)
        resp.raise_for_status()
        data = resp.json()
        raw_items = (data.get("models") if spec["protocol"] == "gemini" else data.get("data")) or []
        with _LOCK:
            _CATALOG_CACHE[cache_key] = (now + 300.0, list(raw_items))

    out: list[dict[str, Any]] = []
    for entry in raw_items:
        if not isinstance(entry, dict) or entry.get("active") is False:
            continue
        mid = str(entry.get("name") or entry.get("id") or "").removeprefix("models/")
        from config import studio_gemini_allowed
        if not studio_gemini_allowed(mid, review=True):
            continue
        if not mid or _RETIRED_RE.search(mid) or _NON_CHAT_RE.search(mid):
            continue
        if spec["protocol"] == "gemini":
            methods = entry.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
        out.append(
            {
                "provider": provider,
                "id": mid,
                "vision": _infer_vision_from_metadata(provider, mid, entry),
                "free": _is_verified_free_entry(provider, mid, entry, confirmed_free_providers),
            }
        )
    return out


def _rotate_keys(provider: str, keys: list[str]) -> list[str]:
    if len(keys) <= 1:
        return list(keys)
    with _LOCK:
        idx = _KEY_RR.get(provider, 0) % len(keys)
        _KEY_RR[provider] = idx + 1
    return keys[idx:] + keys[:idx]


def call_auto(
    prompt: str,
    *,
    images_b64: list[str] | None = None,
    free_only: bool = True,
    confirmed_free_providers: set[str] | None = None,
    preferred_providers: list[str] | None = None,
    extra_keys: dict[str, str] | None = None,
    json_mode: bool = True,
    max_tokens: int = 8192,
    temperature: float = 0.3,
    timeout: float = 120.0,
    on_event: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Call available providers with strict free-tier verification and metadata-only vision checks."""
    require_vision = bool(images_b64)
    confirmed = set(confirmed_free_providers or set())
    providers = [
        p for p in (preferred_providers or ["gemini", "openrouter", "nvidia_nim", "groq", "siliconflow", "deepseek"])
        if p in PROVIDER_SPECS
    ]
    if free_only:
        # Never call deepseek or unconfirmed paid-risk providers in free_only mode.
        providers = [
            p for p in providers
            if p != "deepseek" and (p == "openrouter" or p in confirmed)
        ]

    with _LOCK:
        pref = _PREFERRED.get((require_vision, free_only))
    if pref and pref[0] in providers:
        providers = [pref[0]] + [p for p in providers if p != pref[0]]

    errors: list[str] = []
    for prov in providers:
        keys = _rotate_keys(prov, get_keys(prov, extra_keys))
        if not keys:
            continue
        spec = PROVIDER_SPECS[prov]
        for key in keys:
            try:
                catalog = discover_models(prov, key, confirmed_free_providers=confirmed)
            except Exception as exc:
                errors.append(f"{prov}: discovery failed ({redact(exc)})")
                continue
            eligible = [
                m for m in catalog
                if (not require_vision or m["vision"] is True)
                and (not free_only or m["free"] is True)
            ]
            if pref and pref[0] == prov:
                eligible.sort(key=lambda m: (m["id"] != pref[1]))
            for m in eligible:
                mid = m["id"]
                if _is_in_cooldown(prov, mid, key):
                    continue
                if on_event:
                    on_event(f"[{prov}] Đang thử {mid}")
                try:
                    text = _invoke_once(
                        spec,
                        prov,
                        mid,
                        key,
                        prompt,
                        images_b64=images_b64,
                        json_mode=json_mode,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        timeout=timeout,
                    )
                    with _LOCK:
                        _PREFERRED[(require_vision, free_only)] = (prov, mid)
                    if on_event:
                        on_event(f"[{prov}] OK · {mid}")
                    return {"provider": prov, "model": mid, "text": text, "vision_used": require_vision}
                except _ProviderError as exc:
                    if exc.status in (429, 503, 502, 504, 408):
                        mark_cooldown(prov, mid, key, exc.retry_after or (60 if exc.status == 429 else 30))
                    elif exc.status in (401, 403, 404):
                        mark_cooldown(prov, mid, key, 600)
                    msg = f"{prov}/{mid}: HTTP {exc.status}"
                    errors.append(msg)
                    if on_event:
                        on_event(f"[{prov}] {msg} · chuyển model khác")
                    if exc.status in (401, 403):
                        break
                except requests.Timeout:
                    mark_cooldown(prov, mid, key, 45)
                    errors.append(f"{prov}/{mid}: timeout")
                except requests.RequestException as exc:
                    errors.append(f"{prov}/{mid}: network error ({redact(exc)})")
                    break

    raise RuntimeError(
        "Không có model AI miễn phí đã xác minh phù hợp khả dụng. Chi tiết: "
        + redact("; ".join(errors[-8:]) or "Chưa cấu hình API key hoặc chưa xác nhận quyền Free Tier.")
    )


class _ProviderError(Exception):
    def __init__(self, status: int, retry_after: float = 0.0):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.retry_after = retry_after


def _invoke_once(
    spec: dict[str, Any],
    provider: str,
    model_id: str,
    api_key: str,
    prompt: str,
    *,
    images_b64: list[str] | None,
    json_mode: bool,
    max_tokens: int,
    temperature: float,
    timeout: float,
) -> str:
    if spec["protocol"] == "gemini":
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for im in images_b64 or []:
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": im}})
        gen_cfg: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        url = f"{spec['base_url'].rstrip('/')}/models/{model_id}:generateContent"
        resp = requests.post(
            url,
            headers={"x-goog-api-key": api_key},
            json={"contents": [{"role": "user", "parts": parts}], "generationConfig": gen_cfg},
            timeout=timeout,
            allow_redirects=False,
        )
    else:
        content: Any
        if images_b64:
            content = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{im}"}}
                for im in images_b64
            ]
        else:
            content = prompt
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": [{"role": "user", "content": content}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode and provider in ("openrouter", "groq", "deepseek"):
            payload["response_format"] = {"type": "json_object"}
        url = f"{spec['base_url'].rstrip('/')}/chat/completions"
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
            allow_redirects=False,
        )

    if resp.status_code != 200:
        ra = 0.0
        raw_ra = resp.headers.get("Retry-After", "")
        if raw_ra:
            try:
                ra = float(raw_ra)
            except ValueError:
                ra = 60.0
        raise _ProviderError(resp.status_code, ra)

    body = resp.json()
    if spec["protocol"] == "gemini":
        cands = body.get("candidates") or []
        if not cands:
            raise ValueError("Gemini trả danh sách ứng viên rỗng.")
        parts = (cands[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))
    choices = body.get("choices") or []
    if not choices:
        raise ValueError(f"{provider} trả choices rỗng.")
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "")


def provider_summary(extra_keys: dict[str, str] | None = None) -> list[dict[str, Any]]:
    rows = []
    for pid, spec in PROVIDER_SPECS.items():
        keys = get_keys(pid, extra_keys)
        rows.append(
            {
                "id": pid,
                "label": spec["label"],
                "env_key": spec["env_key"],
                "configured": bool(keys),
                "key_count": len(keys),
                "free_tier_verified": bool(spec.get("free_tier_verified")),
                "requires_confirmation": bool(spec.get("requires_confirmation")),
                "notes": spec["notes"],
            }
        )
    return rows
