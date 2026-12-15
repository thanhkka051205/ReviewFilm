from __future__ import annotations

import asyncio
import base64
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
import studio_quota as quota
from functools import lru_cache
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import quote
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import requests
import soundfile as sf

from config import (
    OmniVoiceConfig,
    ReviewConfig,
    VoiceProfile,
    RenderCancelledError,
    check_cancelled,
    review_body_duration,
    run_cancellable_subprocess,
)
from script_generator import ReviewScript, _sanitize_for_tts_and_platform


VALID_OMNIVOICE_EN_INSTRUCTS = {
    "american accent",
    "australian accent",
    "british accent",
    "canadian accent",
    "child",
    "chinese accent",
    "elderly",
    "female",
    "high pitch",
    "indian accent",
    "japanese accent",
    "korean accent",
    "low pitch",
    "male",
    "middle-aged",
    "moderate pitch",
    "portuguese accent",
    "russian accent",
    "teenager",
    "very high pitch",
    "very low pitch",
    "whisper",
    "young adult",
}


def _sanitize_instruct(raw_instruct: Optional[str]) -> Optional[str]:
    """Filter instruct tokens to OmniVoice's supported whitelist so invalid tags never crash."""
    if not raw_instruct or not raw_instruct.strip():
        return None
    # Keep Chinese instructs as-is if they contain CJK characters
    if any("\u4e00" <= ch <= "\u9fff" for ch in raw_instruct):
        return raw_instruct.strip()
    tokens = [t.strip().lower() for t in raw_instruct.split(",") if t.strip()]
    valid = [t for t in tokens if t in VALID_OMNIVOICE_EN_INSTRUCTS]
    return ", ".join(valid) if valid else "male, low pitch, young adult"


EMOTION_SPEED_MAP = {
    "neutral": 1.00,
    "dramatic": 1.00,
    "sad": 0.97,
    "whisper": 0.98,
    "excited": 1.05,
    "humorous": 1.03,
}


_ABBREV_DOT_RE = re.compile(r"\b(Dr|Mr|Mrs|Ms|Prof|TP|St)\.", flags=re.IGNORECASE)


def _split_sentences_for_pacing(text: str) -> List[str]:
    """Split segment into short natural sentences/clauses without breaking after Dr./Mr./TP. (v0.3.1)."""
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    protected = _ABBREV_DOT_RE.sub(lambda m: m.group(1) + "<DOT>", clean)
    parts = re.split(r"(?<=[.!?…])\s+|(?<=[。！？])\s*", protected)
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip() and any(ch.isalnum() for ch in p)]


_MODEL_LOCK = threading.RLock()
_TTS_LIMIT = threading.BoundedSemaphore(5)
_LOCAL_MODELS = {}


def _reference_stats(path: Path):
    if not path.is_file():
        raise ValueError("Không thấy bản thu giọng mẫu.")
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-t",
            "31",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        capture_output=True,
        timeout=24,
    )
    audio = np.frombuffer(result.stdout, dtype="<f4")
    seconds = len(audio) / 16000
    if not len(audio) or not np.isfinite(audio).all():
        raise ValueError("Không giải mã được giọng mẫu.")
    db = float(20 * np.log10(max(1e-8, np.sqrt(np.mean(audio**2)))))
    clipped = float(np.mean(np.abs(audio) >= 0.995))
    if seconds < 2.5 or seconds > 30:
        raise ValueError("Dùng mẫu 2,5–30 giây. Nên ghi 5–12 giây trọn câu, một giọng, không nhạc.")
    if db < -47:
        raise ValueError("Bản thu quá nhỏ hoặc im lặng. Hãy thu gần mic hơn.")
    return seconds, db, clipped


def voice_report(path):
    if not path:
        return ""
    try:
        seconds, db, clipped = _reference_stats(Path(path))
        tips = []
        if clipped > 0.001:
            tips.append("Có dấu hiệu vỡ tiếng, nên giảm mức mic.")
        if db < -32:
            tips.append("Giọng hơi nhỏ, nên thu gần hơn.")
        if seconds < 5 or seconds > 12:
            tips.append("Nên dùng 5–12 giây trọn câu.")
        return f"**{seconds:.1f} giây** · {db:.1f} dBFS · {clipped:.2%} mẫu sát ngưỡng. " + " ".join(tips)
    except Exception as exc:
        return str(exc)


def _preprocess_reference_audio(src_path: Path, out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-af",
            "highpass=f=65,afftdn=nr=5:nf=-40,loudnorm=I=-18:TP=-2:LRA=11",
            str(out_wav),
        ],
        capture_output=True,
        timeout=35,
        check=True,
    )
    return out_wav


def _post_audio(url, cancel_event=None, **kwargs):
    if not quota.managed():
        from urllib.parse import urlsplit

        return quota.controlled(
            lambda: _post_audio(url, cancel_event, **kwargs),
            stage="Giọng đọc",
            service="TTS",
            model=urlsplit(url).hostname or "",
            key=kwargs.get("headers"),
            voice=True,
            cancel=cancel_event,
        )
    for attempt in range(2):
        check_cancelled(cancel_event)
        try:
            response = requests.post(url, **kwargs)
            if not response.ok and response.status_code == 429:
                raise requests.HTTPError("HTTP 429", response=response)
            if response.ok or response.status_code not in (502, 503, 504) or attempt:
                return response
        except requests.ConnectTimeout:
            if attempt:
                raise
        if cancel_event:
            cancel_event.wait(1.25)
        else:
            time.sleep(1.25)


def _read_audio(
    source: Path,
    out_wav: Path,
    cancel_event: Optional[threading.Event],
    input_args: Optional[List[str]] = None,
    tempo: float = 1.0,
) -> Tuple[np.ndarray, float]:
    cmd = [
        "ffmpeg",
        "-y",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        *(input_args or []),
        "-i",
        str(source),
    ]
    if abs(tempo - 1.0) > 0.001:
        cmd.extend(["-af", f"atempo={tempo:.6f}"])
    cmd.extend(["-ac", "1", "-ar", "24000", str(out_wav)])
    run_cancellable_subprocess(cmd, cancel_event=cancel_event)
    data, sr = sf.read(str(out_wav), dtype="float32")
    return data, len(data) / sr


def _synth_edge_tts_wav(
    text: str,
    voice: str,
    rate_mult: float,
    out_wav: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[np.ndarray, float]:
    import edge_tts

    rate = f"{round((rate_mult - 1) * 100):+d}%"
    tmp_mp3 = out_wav.with_suffix(".mp3")

    async def request_audio() -> None:
        communicate = edge_tts.Communicate(
            text,
            voice,
            rate=rate,
            connect_timeout=5,
            receive_timeout=10,
        )
        task = asyncio.create_task(communicate.save(str(tmp_mp3)))
        try:
            for _ in range(60):
                done, _ = await asyncio.wait({task}, timeout=0.25)
                if done:
                    task.result()
                    if tmp_mp3.stat().st_size == 0:
                        raise RuntimeError("Edge-TTS trả về tệp rỗng.")
                    return
                check_cancelled(cancel_event)
            raise TimeoutError("Edge-TTS quá thời gian chờ (15 giây).")
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    for attempt in range(2):
        check_cancelled(cancel_event)
        try:
            asyncio.run(request_audio())
            break
        except asyncio.CancelledError:
            check_cancelled(cancel_event)
            if attempt:
                raise RuntimeError("Kết nối Edge bị ngắt. Thử lại hoặc chuyển sang Piper.") from None
        except (TimeoutError, ValueError, ImportError):
            raise
        except Exception as exc:
            check_cancelled(cancel_event)
            if quota.inspect_limit(exc) or attempt == 1:
                raise
    return _read_audio(tmp_mp3, out_wav, cancel_event)


def _synth_gemini_tts_wav(
    text: str,
    voice_name: str,
    api_key: str,
    model_id: str,
    rate_mult: float,
    emotion_tag: str,
    out_wav: Path,
    cancel_event: Optional[threading.Event] = None,
    language: str = "vi",
    direction: str = "",
) -> Tuple[np.ndarray, float]:
    check_cancelled(cancel_event)
    if not api_key:
        raise RuntimeError("Thiếu GEMINI_API_KEY để chạy Gemini TTS.")
    model = model_id.removeprefix("models/")
    voice = voice_name or "Kore"
    style = (
        "Vietnamese film storyteller, clear consonants, brisk and expressive, pause briefly at punctuation"
        if language == "vi"
        else f"natural narrator in {language}"
    )
    if direction:
        style += ". " + direction
    if emotion_tag != "neutral":
        style = f"{style}, {emotion_tag}"

    from config import split_api_keys

    host = "https://generativelanguage.googleapis.com/v1beta"
    tts_models = [model]
    for fallback_tts in (
        "gemini-3.8-flash-tts",
        "gemini-3.8-flash-lite-tts",
        "gemini-2.5-flash-preview-tts",
        "gemini-2.5-pro-preview-tts",
    ):
        if fallback_tts not in tts_models:
            tts_models.append(fallback_tts)
    keys = split_api_keys(api_key) or [api_key]
    good_tts = globals().get("_GOOD_GEMINI_TTS")
    if isinstance(good_tts, tuple) and len(good_tts) == 2:
        gm, gk = good_tts
        if gm in tts_models:
            tts_models = [gm] + [m for m in tts_models if m != gm]
        if gk in keys:
            keys = [gk] + [k for k in keys if k != gk]

    def _build_tts_req(m_id: str):
        is_legacy = m_id.startswith("gemini-2.")
        if is_legacy:
            if not re.fullmatch(r"[A-Za-z0-9._-]+", m_id):
                raise ValueError("Tên model Gemini TTS không hợp lệ.")
            return (
                True,
                f"{host}/models/{m_id}:generateContent",
                {
                    "contents": [
                        {"parts": [{"text": f"Read the transcript verbatim. Voice style: {style}.\n\n{text}"}]}
                    ],
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
                    },
                },
            )
        return (
            False,
            f"{host}/interactions",
            {
                "model": m_id,
                "input": [
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                                "annotations": [{"type": "speech_metadata", "style": style}],
                            }
                        ],
                    }
                ],
                "response_format": {"type": "audio"},
                "generation_config": {"speech_config": [{"voice": voice}]},
            },
        )

    response = None
    legacy = model.startswith("gemini-2.")
    used_model = model
    last_status = 0
    for cand_m in tts_models:
        cand_legacy, url, payload = _build_tts_req(cand_m)
        for cand_k in keys:
            check_cancelled(cancel_event)
            resp = _post_audio(
                url, cancel_event, headers={"x-goog-api-key": cand_k}, json=payload, timeout=(8, 50)
            )
            check_cancelled(cancel_event)
            if resp.ok:
                response = resp
                legacy = cand_legacy
                used_model = cand_m
                globals()["_GOOD_GEMINI_TTS"] = (cand_m, cand_k)
                break
            last_status = resp.status_code
            try:
                from studio_log import log_event

                tail = f"...{cand_k[-4:]}" if len(cand_k) >= 4 else ""
                log_event(
                    "Giọng đọc",
                    f"Gemini TTS {cand_m} ({tail}) HTTP {resp.status_code}, thử key/model tiếp theo...",
                    level="WARN",
                )
            except Exception:
                pass
            if resp.status_code not in (400, 401, 403, 404, 429, 500, 502, 503, 504):
                break
        if response is not None:
            break

    if response is None:
        hint = " Kiểm tra hạn mức API." if last_status == 429 else ""
        raise RuntimeError(f"Gemini TTS {used_model} trả về HTTP {last_status}.{hint}")
    result = response.json()
    if legacy:
        audio_parts = [
            part.get("inlineData", {})
            for candidate in result.get("candidates", [])
            for part in candidate.get("content", {}).get("parts", [])
        ]
    else:
        audio_parts = [
            part
            for step in result.get("steps", [])
            if step.get("type") == "model_output"
            for part in step.get("content", [])
            if part.get("type") == "audio"
        ] or [result.get("output_audio") or {}]
    audio = [base64.b64decode(part["data"]) for part in audio_parts if part.get("data")]
    if not audio:
        raise RuntimeError(f"Gemini TTS {model} không trả về âm thanh.")
    if len(audio) > 1 and any(part.startswith(b"RIFF") for part in audio):
        decoded = []
        for idx, part in enumerate(audio):
            raw = out_wav.with_suffix(f".gem_{idx}")
            raw.write_bytes(part)
            fmt = None if part.startswith(b"RIFF") else ["-f", "s16le", "-ar", "24000", "-ac", "1"]
            decoded.append(_read_audio(raw, out_wav, cancel_event, fmt, rate_mult)[0])
        arr = np.concatenate(decoded)
        return arr, len(arr) / 24000
    raw = out_wav.with_suffix(".gemini")
    raw.write_bytes(b"".join(audio))
    fmt = None if audio[0].startswith(b"RIFF") else ["-f", "s16le", "-ar", "24000", "-ac", "1"]
    return _read_audio(raw, out_wav, cancel_event, fmt, rate_mult)


def _cloud_voice(
    cfg: OmniVoiceConfig,
    text: str,
    speed: float,
    emotion: str,
    language: str,
    wav: Path,
    cancel_event: Optional[threading.Event],
) -> Tuple[np.ndarray, float]:
    style = (
        "Đọc nguyên văn, giọng kể chuyện tự nhiên, phát âm tiếng Việt rõ ràng, "
        f"ngắt nhịp theo dấu câu. Sắc thái {emotion}. Không thêm từ."
        if language == "vi"
        else f"Read the text verbatim in {language}. Natural narrative delivery, {emotion}."
    )
    if cfg.voice_direction:
        style += " " + cfg.voice_direction
    raw = wav.with_suffix(".speech")
    check_cancelled(cancel_event)
    if cfg.mode == "azure_tts":
        from xml.sax.saxutils import escape

        if not cfg.api_key or not re.fullmatch(r"[a-z0-9]{3,36}", cfg.azure_region):
            raise ValueError("Azure Speech cần khóa và mã vùng hợp lệ, ví dụ southeastasia.")
        if not re.fullmatch(r"[a-zA-Z0-9:._-]{3,96}", cfg.azure_voice):
            raise ValueError("Chọn tên giọng Azure hợp lệ.")
        locale = cfg.azure_voice[:5] if re.match(r"[a-z]{2}-[A-Z]{2}-", cfg.azure_voice) else "vi-VN"
        ssml = f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{locale}"><voice name="{cfg.azure_voice}">{escape(text)}</voice></speak>'
        response = _post_audio(
            f"https://{cfg.azure_region}.tts.speech.microsoft.com/cognitiveservices/v1",
            cancel_event,
            headers={
                "Ocp-Apim-Subscription-Key": cfg.api_key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
                "User-Agent": "ReviewStudio4",
            },
            data=ssml.encode("utf-8"),
            timeout=(8, 45),
        )
        if not response.ok:
            raise RuntimeError(
                f"Azure Speech HTTP {response.status_code}. Kiểm tra khóa, vùng, tên giọng và hạn mức."
            )
        raw.write_bytes(response.content)
        return _read_audio(raw, wav, cancel_event, tempo=speed)
    if cfg.mode == "elevenlabs_tts":
        if not cfg.elevenlabs_api_key or not cfg.elevenlabs_voice_id:
            raise ValueError("ElevenLabs cần API key và Voice ID.")
        voice_id = quote(cfg.elevenlabs_voice_id, safe="")
        response = _post_audio(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            cancel_event,
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": cfg.elevenlabs_api_key},
            json={"text": text, "model_id": cfg.elevenlabs_model, "language_code": language},
            timeout=(8, 45),
        )
        if not response.ok:
            raise RuntimeError(f"ElevenLabs TTS trả về HTTP {response.status_code}. Kiểm tra Voice ID và hạn mức.")
        raw.write_bytes(response.content)
        return _read_audio(raw, wav, cancel_event, tempo=speed)

    if not cfg.openai_tts_key:
        raise ValueError("OpenAI TTS cần OPENAI_API_KEY.")
    if not cfg.openai_tts_model.startswith("gpt-realtime"):
        payload = {
            "model": cfg.openai_tts_model,
            "voice": cfg.openai_tts_voice,
            "input": text,
            "response_format": "wav",
            "speed": speed,
        }
        if cfg.openai_tts_model.startswith("gpt-4o"):
            payload["instructions"] = style
        response = _post_audio(
            "https://api.openai.com/v1/audio/speech",
            cancel_event,
            headers={"Authorization": f"Bearer {cfg.openai_tts_key}"},
            json=payload,
            timeout=(8, 45),
        )
        if not response.ok:
            raise RuntimeError(
                f"OpenAI Speech trả về HTTP {response.status_code}. Kiểm tra model, giọng và hạn mức."
            )
        raw.write_bytes(response.content)
        return _read_audio(raw, wav, cancel_event)

    import websocket

    url = f"wss://api.openai.com/v1/realtime?model={quote(cfg.openai_tts_model, safe='')}"
    request = {
        "type": "response.create",
        "response": {
            "conversation": "none",
            "output_modalities": ["audio"],
            "audio": {"output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": cfg.openai_tts_voice}},
            "instructions": style,
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}],
        },
    }
    conn = websocket.create_connection(url, header=[f"Authorization: Bearer {cfg.openai_tts_key}"], timeout=10)
    try:
        conn.settimeout(1.0)
        conn.send(json.dumps(request, ensure_ascii=False))
        deadline = time.monotonic() + 50
        done = False
        with raw.open("wb") as audio:
            while time.monotonic() < deadline:
                check_cancelled(cancel_event)
                try:
                    event = json.loads(conn.recv())
                except websocket.WebSocketTimeoutException:
                    continue
                if event["type"] == "response.output_audio.delta":
                    audio.write(base64.b64decode(event["delta"]))
                elif event["type"] == "error":
                    code = event.get("error", {}).get("code") or "unknown"
                    raise RuntimeError(f"OpenAI Realtime lỗi ({code}).")
                elif event["type"] == "response.done":
                    reply = event.get("response", {})
                    done = reply.get("status") == "completed"
                    error = (reply.get("status_details") or {}).get("error", {}) or {}
                    if error.get("code") in ("insufficient_quota", "rate_limit_exceeded", "quota_exceeded"):
                        raise RuntimeError(str(error["code"]))
                    break
        if not done or raw.stat().st_size == 0:
            raise RuntimeError("OpenAI Realtime chưa trả xong giọng đọc.")
    finally:
        conn.close(timeout=1)
    return _read_audio(raw, wav, cancel_event, ["-f", "s16le", "-ar", "24000", "-ac", "1"], speed)


def _resolve_piper_model(model_name: str) -> str:
    p = Path(model_name)
    if p.is_file():
        return str(p)
    for d in (Path.cwd(), Path.home() / ".piper" / "models"):
        cand = d / f"{model_name}.onnx"
        if cand.is_file():
            return str(cand)
    return model_name


@lru_cache(maxsize=1)
def _piper_command() -> Tuple[List[str], str]:
    # Prefer the Python executable running the app so pip-installed packages
    # work even when their Scripts directory is missing from PATH.
    for module in ("piper_tts", "piper"):
        if importlib.util.find_spec(module):
            command = [sys.executable, "-m", module]
            result = subprocess.run(command + ["--help"], capture_output=True, text=True, timeout=15)
            if result.returncode == 0:
                return command, result.stdout
    if executable := shutil.which("piper"):
        command = [executable]
        result = subprocess.run(command + ["--help"], capture_output=True, text=True, timeout=15)
        return command, result.stdout + result.stderr
    raise RuntimeError("Chưa cài Piper TTS. Chạy pip install piper-tts.")


def _require_piper_model(model_name: str) -> Path:
    model = Path(_resolve_piper_model(model_name or "vi_VN-vais1000-medium"))
    if not model.is_file() or not model.with_suffix(model.suffix + ".json").is_file():
        raise RuntimeError(f"Thiếu model Piper hoặc tệp .onnx.json đi kèm ({model}).")
    return model.resolve()


def _synth_piper_tts_wav(
    text: str,
    model_name: str,
    rate_mult: float,
    out_wav: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[np.ndarray, float]:
    check_cancelled(cancel_event)
    model = _require_piper_model(model_name)
    command, help_text = _piper_command()
    raw_wav = out_wav.with_suffix(".piper.wav")
    cmd = command + ["-m", str(model.resolve()), "-f", str(raw_wav)]
    tempo = rate_mult
    for flag in ("--length-scale", "--length_scale"):
        if flag in help_text:
            cmd.extend([flag, f"{1.0 / rate_mult:.4f}"])
            tempo = 1.0
            break
    try:
        with out_wav.with_suffix(".txt").open("w+b") as text_file:
            text_file.write(text.encode("utf-8") + b"\n")
            text_file.seek(0)
            run_cancellable_subprocess(cmd, cancel_event=cancel_event, stdin=text_file, timeout=90)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"Piper TTS lỗi: {exc.stderr.decode('utf-8', errors='replace')[-400:]}") from exc
    return _read_audio(raw_wav, out_wav, cancel_event, tempo=tempo)


@lru_cache(maxsize=1)
def _piper_instance(path, stamp):
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice

    return PiperVoice.load(path)


import studio_voice7 as v7

_VIENEU_LOCK = threading.Lock()
_VIENEU_MODELS: Dict[str, object] = {}


def _cit_proxies(url: str) -> Optional[dict]:
    low = (url or "").lower()
    if "127.0.0.1" in low or "localhost" in low or "[::1]" in low:
        return {"http": "", "https": "", "all": ""}
    return None


def list_cit_voices(base_url: str = "http://127.0.0.1:8001", api_key: Optional[str] = None) -> dict:
    """Query a running CIT Voice Studio server for health and all built-in + cloned voices."""
    url = (base_url or "http://127.0.0.1:8001").rstrip("/")
    headers = {"X-API-Key": api_key} if api_key else {}
    proxies = _cit_proxies(url)
    try:
        h = requests.get(f"{url}/health", headers=headers, proxies=proxies, timeout=(2, 4))
        if not h.ok:
            return {"ok": False, "voices": [], "error": f"HTTP {h.status_code}"}
        info = h.json()
        if info.get("status") not in ("ok", None):
            return dict(ok=False, voices=[], error=info.get("message", "CIT đang tải model."))
        v = requests.get(f"{url}/voices", headers=headers, proxies=proxies, timeout=(2, 6))
        v.raise_for_status()
        data = v.json()
        raw_list = data.get("voices", data) if isinstance(data, dict) else data
        voices = []
        for item in raw_list if isinstance(raw_list, list) else []:
            if isinstance(item, str):
                voices.append({"id": item, "label": item, "cloned": False})
            elif isinstance(item, dict):
                vid = str(item.get("voice_id") or item.get("id") or item.get("name") or "").strip()
                if vid:
                    desc = str(item.get("description") or item.get("label") or item.get("name") or vid).strip()
                    is_clone = bool(
                        item.get("isCloned") or item.get("is_cloned") or item.get("cloned") or item.get("custom")
                    )
                    voices.append({"id": vid, "label": desc, "cloned": is_clone})
        return {"ok": True, "voices": voices, "engine": info.get("engine", "")}
    except Exception as exc:
        return {"ok": False, "voices": [], "error": str(exc)}


_CIT_COOLDOWN_UNTIL = 0.0
_CIT_COOLDOWN_LOCK = threading.Lock()


def _fallback_from_cit(
    text: str,
    voice_id: str,
    speed: float,
    base_url: str,
    out_wav: Path,
    cancel_event: Optional[threading.Event],
    last_exc: Optional[Exception],
) -> Tuple[np.ndarray, float]:
    import logging

    try:
        import vieneu  # noqa: F401

        logging.getLogger(__name__).warning(
            "CIT Voice Studio (%s) không khả dụng — tự động chuyển sang VieNeu-TTS cục bộ.", base_url
        )
        return v7.synthesize(text, voice_id, None, out_wav, cancel_event, speed)
    except ImportError:
        try:
            logging.getLogger(__name__).warning(
                "CIT Voice Studio (%s) không khả dụng và chưa cài vieneu — tự động chuyển sang Edge TTS.", base_url
            )
            return _synth_edge_tts_wav(text, "vi-VN-NamMinhNeural", speed, out_wav, cancel_event)
        except Exception:
            status = type(last_exc).__name__ if last_exc is not None else "ConnectionError"
            raise RuntimeError(
                f"Chưa kết nối được CIT Voice Studio tại {base_url} ({status}). Hãy mở app CIT Voice Studio trước hoặc chạy setup_all.bat."
            ) from last_exc



def list_voicebox_profiles(base_url: str = "http://127.0.0.1:17493") -> dict:
    """Discover profiles from a local jamiepine/voicebox FastAPI server."""
    url = (base_url or "http://127.0.0.1:17493").rstrip("/")
    try:
        r = requests.get(f"{url}/profiles", timeout=5, proxies=_cit_proxies(url))
        if r.status_code == 200:
            data = r.json()
            raw = data if isinstance(data, list) else (data.get("profiles") or data.get("items") or [])
            voices = []
            for item in raw:
                if isinstance(item, dict):
                    vid = str(item.get("id") or item.get("profile_id") or item.get("name") or "").strip()
                    name = str(item.get("name") or vid).strip()
                    if vid:
                        voices.append({"id": vid, "name": name})
                elif isinstance(item, str) and item.strip():
                    voices.append({"id": item.strip(), "name": item.strip()})
            return {"ok": True, "voices": voices}
        return {"ok": False, "error": f"HTTP {r.status_code}", "voices": []}
    except Exception as exc:
        return {"ok": False, "error": safe_error(exc), "voices": []}


def _synth_vibevoice_wav(
    text: str,
    voice_id: str,
    speed: float,
    base_url: str,
    out_wav: Path,
    cancel_event: Optional[threading.Event],
) -> Path:
    """Synthesize speech via Microsoft VibeVoice local API or installed package."""
    check_cancelled(cancel_event)
    url = (base_url or "http://127.0.0.1:8000").rstrip("/")
    speaker = (voice_id or "Carter").strip()
    if speaker.lower() in ("default", ""):
        speaker = "Carter"
    payload = {"text": text, "speaker": speaker, "speaker_name": speaker, "voice": speaker, "speed": speed}
    last_exc: Optional[Exception] = None
    for ep in ("/api/tts", "/tts", "/generate"):
        try:
            resp = requests.post(
                f"{url}{ep}",
                json=payload,
                timeout=90,
                proxies=_cit_proxies(url),
            )
            if resp.status_code == 200 and resp.content:
                ct = (resp.headers.get("content-type") or "").lower()
                if "json" in ct:
                    data = resp.json()
                    b64 = data.get("audio_base64") or data.get("audio")
                    if b64:
                        import base64 as _b64
                        return _read_audio(_b64.b64decode(b64), out_wav, cancel_event)
                return _read_audio(resp.content, out_wav, cancel_event)
            if resp.status_code not in (404, 405):
                last_exc = RuntimeError(f"VibeVoice HTTP {resp.status_code}")
        except requests.RequestException as exc:
            last_exc = exc
    raise RuntimeError(
        f"Chưa kết nối được Microsoft VibeVoice tại {url}. Hãy chạy VibeVoice API server (cổng 8000) hoặc chọn Edge-TTS / VieNeu-TTS."
    ) from last_exc


def _synth_voicebox_wav(
    text: str,
    voice_id: str,
    speed: float,
    base_url: str,
    out_wav: Path,
    language: str,
    cancel_event: Optional[threading.Event],
) -> Path:
    """Synthesize speech via jamiepine/voicebox local REST API (/speak or /generate)."""
    check_cancelled(cancel_event)
    url = (base_url or "http://127.0.0.1:17493").rstrip("/")
    pid = (voice_id or "").strip()
    if pid.lower() in ("default", ""):
        prof = list_voicebox_profiles(url)
        if prof.get("ok") and prof.get("voices"):
            pid = prof["voices"][0]["id"]
    payload = {
        "text": text,
        "profile_id": pid or "default",
        "voice": pid or "default",
        "language": language or "vi",
        "speed": speed,
    }
    last_exc: Optional[Exception] = None
    for ep in ("/speak", "/generate", "/api/generate"):
        try:
            resp = requests.post(
                f"{url}{ep}",
                json=payload,
                timeout=90,
                proxies=_cit_proxies(url),
            )
            if resp.status_code == 200 and resp.content:
                ct = (resp.headers.get("content-type") or "").lower()
                if "json" in ct:
                    data = resp.json()
                    gen_id = data.get("id") or data.get("generation_id")
                    audio_url = data.get("audio_url") or (f"/audio/{gen_id}" if gen_id else "")
                    if audio_url:
                        dl = requests.get(
                            audio_url if audio_url.startswith("http") else f"{url}{audio_url}",
                            timeout=60,
                            proxies=_cit_proxies(url),
                        )
                        if dl.status_code == 200 and dl.content:
                            return _read_audio(dl.content, out_wav, cancel_event)
                return _read_audio(resp.content, out_wav, cancel_event)
            if resp.status_code not in (404, 405):
                last_exc = RuntimeError(f"Voicebox HTTP {resp.status_code}")
        except requests.RequestException as exc:
            last_exc = exc
    raise RuntimeError(
        f"Chưa kết nối được Voicebox tại {url}. Hãy mở app Voicebox hoặc chạy backend `python -m backend` (cổng 17493)."
    ) from last_exc


def _synth_cit_tts_wav(
    text: str,
    voice_id: str,
    speed: float,
    base_url: str,
    api_key: Optional[str],
    out_wav: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[np.ndarray, float]:
    global _CIT_COOLDOWN_UNTIL
    with _CIT_COOLDOWN_LOCK:
        in_cooldown = time.monotonic() < _CIT_COOLDOWN_UNTIL
    if in_cooldown:
        return _fallback_from_cit(text, voice_id, speed, base_url, out_wav, cancel_event, None)

    clean_base = (base_url or "http://127.0.0.1:8001").rstrip("/")
    headers = {"X-API-Key": api_key} if api_key else {}
    payload = {
        "text": text,
        "voice_id": voice_id or "Thiện Minh",
        "speed": round(max(0.75, min(1.50, float(speed))), 2),
        "format": "wav",
    }
    candidates = [clean_base]
    if "127.0.0.1" in clean_base:
        candidates.append(clean_base.replace("127.0.0.1", "localhost"))
    elif "localhost" in clean_base:
        candidates.append(clean_base.replace("localhost", "127.0.0.1"))

    resp = None
    last_exc: Optional[Exception] = None
    for attempt in range(2):
        for cand in candidates:
            url = f"{cand}/api/tts/generate"
            proxies = _cit_proxies(url)
            try:
                check_cancelled(cancel_event)
                with requests.Session() as client:
                    client.trust_env = proxies is None
                    resp = client.post(url, json=payload, headers=headers, timeout=(2, 75), allow_redirects=False)
                if resp.status_code in (502, 503, 504):
                    raise requests.exceptions.HTTPError(f"HTTP {resp.status_code}", response=resp)
                resp.raise_for_status()
                last_exc = None
                break
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, requests.exceptions.HTTPError) as exc:
                last_exc = exc
                if isinstance(exc, requests.exceptions.HTTPError) and exc.response is not None and exc.response.status_code not in (429, 502, 503, 504):
                    raise RuntimeError(
                        f"CIT Voice Studio tại {base_url} trả lỗi HTTP {exc.response.status_code}."
                    ) from exc
                continue
            except requests.exceptions.RequestException as exc:
                last_exc = exc
                continue
        if last_exc is None and resp is not None:
            break
        if attempt == 0:
            if cancel_event:
                cancel_event.wait(0.8)
            else:
                time.sleep(0.8)

    if last_exc is not None or resp is None:
        with _CIT_COOLDOWN_LOCK:
            _CIT_COOLDOWN_UNTIL = time.monotonic() + 30.0
        return _fallback_from_cit(text, voice_id, speed, base_url, out_wav, cancel_event, last_exc)
    check_cancelled(cancel_event)
    raw = out_wav.with_suffix(".cit_raw.wav")
    if not resp.content.startswith((b"RIFF", b"RF64")):
        raise ValueError("CIT chưa trả âm thanh WAV hợp lệ.")
    raw.write_bytes(resp.content)
    audio, _ = _read_audio(raw, out_wav, cancel_event)
    audio = v7.pace(audio)
    return audio, len(audio) / 24000


def _synth_vieneu_tts_wav(text, voice_id, ref_audio, ref_text, out_wav, cancel_event=None):
    return v7.synthesize(text, voice_id, ref_audio, out_wav, cancel_event)


class OmniVoiceSynthesizer:
    """
    Multi-provider narration with reusable local models and audio-derived segment timing.
    """

    def __init__(self, cfg: OmniVoiceConfig, cache_dir: Optional[Path] = None) -> None:
        self.cfg = cfg
        self.cache_dir = cache_dir or Path("voice_cache")
        self._model = None
        self._piper_voice = None
        self._active_device: str = "cpu"
        self._prompt_cache: Dict[str, object] = {}

    @staticmethod
    def _can_normalize() -> bool:
        try:
            import tn  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_profile(self, voice_id: str) -> VoiceProfile:
        if voice_id in self.cfg.voices:
            return self.cfg.voices[voice_id]
        return VoiceProfile(
            voice_id="default",
            ref_audio=self.cfg.ref_audio,
            ref_text=self.cfg.ref_text,
            prompt_cache=self.cfg.voice_prompt_cache,
            instruct=self.cfg.instruct,
            speed=self.cfg.speed,
        )

    def _init_local(self) -> None:
        if self._model is not None:
            return
        import torch
        from omnivoice import OmniVoice

        dtype_map = {
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "float32": torch.float32,
        }
        device = (self.cfg.device or "auto").strip()
        has_cuda = torch.cuda.is_available()
        if device == "auto":
            device = "cuda:0" if has_cuda else "cpu"
        elif device.startswith("cuda") and not has_cuda:
            print("[OmniVoice] PyTorch chưa hỗ trợ CUDA trên máy này -> tự động chuyển sang CPU (float32).")
            device = "cpu"

        dtype = dtype_map.get(self.cfg.dtype, torch.float16)
        if device == "cpu" and dtype in (torch.float16, torch.bfloat16):
            dtype = torch.float32

        import os

        if device == "cpu":
            cpu_threads = max(4, min(16, os.cpu_count() or 4))
            try:
                torch.set_num_threads(cpu_threads)
                torch.set_num_interop_threads(min(4, max(2, cpu_threads // 4)))
            except Exception:
                pass
        elif device.startswith("cuda"):
            try:
                torch.backends.cuda.matmul.allow_tf32 = True
                torch.backends.cudnn.allow_tf32 = True
                torch.backends.cudnn.benchmark = True
            except Exception:
                pass

        self._active_device = device
        key = (self.cfg.model_id, device, str(dtype))
        with _MODEL_LOCK:
            if key not in _LOCAL_MODELS:
                _LOCAL_MODELS.clear()
                try:
                    from studio_log import log_event

                    log_event("Giọng đọc", f"Nạp OmniVoice ({self.cfg.model_id}) trên {device} · dtype={dtype}")
                    if device == "cpu" and not has_cuda:
                        log_event(
                            "Giọng đọc",
                            "Đang chạy OmniVoice bằng CPU (nếu máy có card NVIDIA, chạy setup_clone.bat để bật CUDA tăng tốc 5–10x).",
                            level="WARN",
                        )
                except Exception:
                    pass
                model_obj = OmniVoice.from_pretrained(self.cfg.model_id, device_map=device, dtype=dtype)
                if device.startswith("cuda"):
                    try:
                        from omnivoice.models.omnivoice_flashinfer import apply_flashinfer

                        apply_flashinfer(model_obj, enable_cuda_graph=True)
                        try:
                            from studio_log import log_event

                            log_event("Giọng đọc", "Đã bật tăng tốc FlashInfer + CUDA Graph cho OmniVoice GPU.")
                        except Exception:
                            pass
                    except Exception:
                        pass
                _LOCAL_MODELS[key] = model_obj
            self._model = _LOCAL_MODELS[key]

    def _get_voice_clone_prompt(self, profile: VoiceProfile):
        if not profile.ref_audio:
            if profile.prompt_cache and Path(profile.prompt_cache).is_file():
                from omnivoice import VoiceClonePrompt

                if profile.prompt_cache not in self._prompt_cache:
                    self._prompt_cache[profile.prompt_cache] = VoiceClonePrompt.load(profile.prompt_cache)
                return self._prompt_cache[profile.prompt_cache]
            raise ValueError("OmniVoice Clone cần giọng mẫu. Hãy thu âm hoặc tải tệp ở bước Giọng đọc.")
        source = Path(profile.ref_audio)
        if not source.is_file():
            raise ValueError("Không thấy giọng mẫu. Hãy tải lại bản thu.")
        key = hashlib.sha256(
            source.read_bytes()
            + json.dumps([profile.ref_text, self.cfg.model_id, self.cfg.preprocess_ref_audio, 2]).encode()
        ).hexdigest()
        if key in self._prompt_cache:
            return self._prompt_cache[key]
        _reference_stats(source)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache = self.cache_dir / f"clone_{key}.pt"
        if cache.is_file():
            try:
                from omnivoice import VoiceClonePrompt

                self._prompt_cache[key] = VoiceClonePrompt.load(str(cache))
                return self._prompt_cache[key]
            except Exception:
                cache.unlink(missing_ok=True)
        ref = (
            _preprocess_reference_audio(source, self.cache_dir / f"sample_{key}.wav")
            if self.cfg.preprocess_ref_audio
            else source
        )
        args = {"ref_audio": str(ref)}
        if profile.ref_text and profile.ref_text.strip():
            args["ref_text"] = profile.ref_text.strip()
        from contextlib import nullcontext

        try:
            import torch
        except ModuleNotFoundError:
            inference = nullcontext()
        else:
            inference = torch.inference_mode()
        with inference:
            prompt = self._model.create_voice_clone_prompt(**args)
        if hasattr(prompt, "save"):
            prompt.save(str(cache))
        self._prompt_cache[key] = prompt
        return prompt

    def _synth_single_utterance(
        self,
        text: str,
        profile: VoiceProfile,
        emotion_tag: str,
        out_wav: Path,
        cancel_event: Optional[threading.Event] = None,
        language: str = "vi",
    ) -> Tuple[np.ndarray, float]:
        """Synthesize one sentence/clause and return (audio_array_24k, duration_sec)."""
        from script_quality import substitute

        text = substitute(text, self.cfg.pronunciation)
        eff_speed = max(0.6, min(1.8, profile.speed * EMOTION_SPEED_MAP.get(emotion_tag, 1.0)))

        if self.cfg.mode == "gemini_tts":
            return _synth_gemini_tts_wav(
                text,
                self.cfg.gemini_tts_voice,
                self.cfg.gemini_api_key or os.getenv("GEMINI_API_KEY", ""),
                self.cfg.gemini_tts_model,
                eff_speed,
                emotion_tag,
                out_wav,
                cancel_event,
                language,
                self.cfg.voice_direction,
            )
        if self.cfg.mode in ("openai_tts", "elevenlabs_tts", "azure_tts"):
            return _cloud_voice(self.cfg, text, eff_speed, emotion_tag, language, out_wav, cancel_event)
        if self.cfg.mode == "piper_tts":
            try:
                from piper_tts import SynthesisConfig
            except ImportError:
                try:
                    from piper import SynthesisConfig
                except ImportError:
                    return _synth_piper_tts_wav(text, self.cfg.piper_model, eff_speed, out_wav, cancel_event)
            if self._piper_voice is None:
                path = _require_piper_model(self.cfg.piper_model)
                self._piper_voice = _piper_instance(
                    path, (path.stat().st_mtime_ns, Path(str(path) + ".json").stat().st_mtime_ns)
                )
            raw = out_wav.with_suffix(".piper.wav")
            with wave.open(str(raw), "wb") as wav_file:
                self._piper_voice.synthesize_wav(
                    text,
                    wav_file,
                    syn_config=SynthesisConfig(length_scale=1.0 / eff_speed),
                )
            check_cancelled(cancel_event)
            return _read_audio(raw, out_wav, cancel_event)
        if self.cfg.mode == "vibevoice_tts":
            voice = (
                profile.voice_id
                if profile.voice_id and profile.voice_id != "default"
                else (self.cfg.vibevoice_voice or "Carter")
            )
            return _synth_vibevoice_wav(
                text,
                voice,
                eff_speed,
                self.cfg.vibevoice_base_url,
                out_wav,
                cancel_event,
            )
        if self.cfg.mode == "voicebox_tts":
            voice = (
                profile.voice_id
                if profile.voice_id and profile.voice_id != "default"
                else (self.cfg.voicebox_voice or "default")
            )
            return _synth_voicebox_wav(
                text,
                voice,
                eff_speed,
                self.cfg.voicebox_base_url,
                out_wav,
                language,
                cancel_event,
            )
        if self.cfg.mode == "cit_tts":
            voice = (
                profile.voice_id
                if profile.voice_id and profile.voice_id != "default"
                else (self.cfg.cit_voice_id or "Thiện Minh")
            )
            return _synth_cit_tts_wav(
                text,
                voice,
                eff_speed,
                self.cfg.cit_base_url,
                self.cfg.cit_api_key,
                out_wav,
                cancel_event,
            )
        if self.cfg.mode in v7.NATIVE:
            if language != "vi":
                raise ValueError(
                    "VieNeu trực tiếp dành cho lời kể tiếng Việt. Dùng giọng đa ngôn ngữ nếu đổi tiếng."
                )
            return v7.synthesize(
                text,
                self.cfg.vieneu_voice_id,
                profile.ref_audio,
                out_wav,
                cancel_event,
                eff_speed,
                self.cfg.cit_model,
                self.cfg.cit_threads,
                self._prompt_cache,
            )
        if self.cfg.mode == "edge_tts":
            voice = self.cfg.edge_voice
            return _synth_edge_tts_wav(text, voice, eff_speed, out_wav, cancel_event)
        if self.cfg.mode == "api":
            url = f"{self.cfg.api_url.rstrip('/')}/api/tts"
            headers = {"Authorization": f"Bearer {self.cfg.api_key}"} if self.cfg.api_key else {}
            payload = {"text": text, "speed": eff_speed}
            if self.cfg.voice_name or profile.voice_id != "default":
                payload["voice"] = self.cfg.voice_name or profile.voice_id
            elif profile.instruct:
                payload["instruct"] = profile.instruct
            try:
                resp = _post_audio(url, cancel_event, json=payload, headers=headers, timeout=(8, 60))
                resp.raise_for_status()
            except requests.exceptions.RequestException as exc:
                status = f"HTTP {exc.response.status_code}" if exc.response is not None else type(exc).__name__
                raise RuntimeError(f"OmniVoice API lỗi ({status}). Kiểm tra URL và máy chủ TTS.") from exc
            check_cancelled(cancel_event)
            raw = out_wav.with_suffix(".api_audio")
            raw.write_bytes(resp.content)
            return _read_audio(raw, out_wav, cancel_event)

        if not profile.ref_audio and not profile.prompt_cache:
            raise ValueError("Thiếu giọng mẫu ở bước Giọng đọc.")
        try:
            self._init_local()
        except ImportError as exc:
            raise RuntimeError("Thiếu OmniVoice hoặc PyTorch. Chạy setup_clone.bat trước khi clone.") from exc
        assert self._model is not None

        import torch

        eff_steps = min(self.cfg.num_step, 12) if self._active_device == "cpu" else self.cfg.num_step
        gen_kwargs = {
            "text": text,
            "num_step": eff_steps,
            "language": language,
            "speed": eff_speed,
            "normalize_text": self._can_normalize() if self.cfg.normalize_text else False,
        }
        clone_prompt = self._get_voice_clone_prompt(profile)
        if clone_prompt is not None:
            gen_kwargs["voice_clone_prompt"] = clone_prompt
        elif profile.instruct:
            safe_inst = _sanitize_instruct(profile.instruct)
            if safe_inst:
                gen_kwargs["instruct"] = safe_inst

        with torch.inference_mode():
            audio = self._model.generate(**gen_kwargs)
        wave_arr = audio[0]
        if hasattr(wave_arr, "detach"):
            wave_arr = wave_arr.detach().float().cpu().numpy()
        arr = np.asarray(wave_arr, dtype=np.float32).reshape(-1)
        return arr, float(len(arr) / 24000.0)

    def synthesize_batch_local(
        self,
        items: List[Tuple[int, str, object, Path, Path]],
        language: str = "vi",
        cancel_event: Optional[threading.Event] = None,
        add_pause_pad: bool = False,
    ) -> List[Tuple[int, Path, float, List[dict]]]:
        """Batch-synthesize multiple single-group segments in one OmniVoice forward pass."""
        from contextlib import nullcontext

        try:
            import torch

            infer_ctx = torch.inference_mode()
        except ImportError:
            infer_ctx = nullcontext()
        if not items:
            return []
        self._init_local()
        assert self._model is not None
        first_seg = items[0][2]
        profile = self._get_profile(first_seg.voice_id)
        eff_speed = max(0.6, min(1.8, profile.speed * EMOTION_SPEED_MAP.get(first_seg.emotion_tag, 1.0)))
        eff_steps = min(self.cfg.num_step, 12) if self._active_device == "cpu" else self.cfg.num_step
        texts = [clean_t for _, clean_t, _, _, _ in items]
        gen_kwargs = {
            "text": texts,
            "num_step": eff_steps,
            "language": language,
            "speed": eff_speed,
            "normalize_text": self._can_normalize() if self.cfg.normalize_text else False,
        }
        clone_prompt = self._get_voice_clone_prompt(profile)
        if clone_prompt is not None:
            gen_kwargs["voice_clone_prompt"] = clone_prompt
        elif profile.instruct:
            safe_inst = _sanitize_instruct(profile.instruct)
            if safe_inst:
                gen_kwargs["instruct"] = safe_inst

        check_cancelled(cancel_event)
        with infer_ctx:
            audios = self._model.generate(**gen_kwargs)
        check_cancelled(cancel_event)
        if not isinstance(audios, (list, tuple)) or len(audios) != len(items):
            raise RuntimeError("Batch generate returned mismatched count")

        sr = 24000
        out: List[Tuple[int, Path, float, List[dict]]] = []
        for (idx, clean_t, seg, raw, meta), wave_arr in zip(items, audios):
            if hasattr(wave_arr, "detach"):
                wave_arr = wave_arr.detach().float().cpu().numpy()
            arr = np.asarray(wave_arr, dtype=np.float32).reshape(-1)
            if not len(arr) or not np.isfinite(arr).all() or not np.any(np.abs(arr) >= 1 / 32768):
                raise RuntimeError("Batch generate returned empty audio")
            raw.parent.mkdir(parents=True, exist_ok=True)
            lines = _split_sentences_for_pacing(clean_t) or [clean_t]
            weights = [max(1, len(ln.split())) for ln in lines]
            total_w = sum(weights)
            consumed = 0
            cues = []
            for ln, w in zip(lines, weights):
                s_off = round(len(arr) * consumed / total_w) / sr
                consumed += w
                e_off = round(len(arr) * consumed / total_w) / sr
                cues.append({"text": ln, "start_offset": s_off, "end_offset": e_off})
            if add_pause_pad and seg.pause_ms:
                padding = round(sr * min(1000, max(0, seg.pause_ms)) / 1000.0)
                arr_to_write = np.pad(arr, (0, padding))
            else:
                arr_to_write = arr
            sf.write(str(raw), arr_to_write, sr)
            meta.write_text(json.dumps(cues, ensure_ascii=False), encoding="utf-8")
            out.append((idx, raw, len(arr_to_write) / sr, cues))
        return out

    def synthesize_segment_with_timings(
        self,
        text: str,
        voice_id: str,
        emotion_tag: str,
        pause_ms: int,
        out_wav: Path,
        cancel_event: Optional[threading.Event] = None,
        language: str = "vi",
    ) -> Tuple[float, List[dict]]:
        """Synthesize complete phrases in batches and estimate cues within each batch."""
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        profile = self._get_profile(voice_id)
        from script_quality import substitute

        clean_text = _sanitize_for_tts_and_platform(substitute(text, self.cfg.aliases), target_lang=language)
        if not clean_text or not any(ch.isalnum() for ch in clean_text):
            raise ValueError("Đoạn lời dẫn trống sau khi chuẩn hóa.")
        sentences = _split_sentences_for_pacing(clean_text) or [clean_text]
        limit = {
            "cit_tts": 650,
            "vibevoice_tts": 650,
            "voicebox_tts": 650,
            "vieneu_tts": 600,
            "vieneu_clone": 600,
            "edge_tts": 450,
            "gemini_tts": 650,
            "piper_tts": 1400,
            "api": 650,
            "local": 500,
            "openai_tts": 650,
            "elevenlabs_tts": 950,
            "azure_tts": 750,
        }[self.cfg.mode]
        groups: List[List[str]] = [[]]
        group_length = 0
        for sentence in sentences:
            while len(sentence) > limit:
                split_at = sentence.rfind(" ", 0, limit + 1)
                split_at = split_at if split_at > 0 else limit
                if groups[-1]:
                    groups.append([])
                groups[-1].append(sentence[:split_at])
                sentence = sentence[split_at:].lstrip()
                groups.append([])
                group_length = 0
            if groups[-1] and (group_length + len(sentence) + 1 > limit or self.cfg.mode in v7.CIT):
                groups.append([])
                group_length = 0
            if sentence:
                groups[-1].append(sentence)
                group_length += len(sentence) + 1

        sr = 24000
        silence = np.zeros(round(sr * max(0, min(pause_ms, 1000)) / 1000), dtype=np.float32)
        chunks: List[np.ndarray] = []
        timings: List[dict] = []
        cursor = 0
        with TemporaryDirectory(prefix="tts_", dir=out_wav.parent) as scratch:
            for idx, group in enumerate(groups):
                check_cancelled(cancel_event)
                temp = Path(scratch) / f"group_{idx}.wav"

                def speak():
                    return self._synth_single_utterance(
                        " ".join(group), profile, emotion_tag, temp, cancel_event, language
                    )

                arr, _ = quota.voice_call(self.cfg, speak, cancel_event)
                check_cancelled(cancel_event)
                if not len(arr) or not np.isfinite(arr).all() or not np.any(np.abs(arr) >= 1 / 32768):
                    raise RuntimeError("Model trả về âm thanh trống hoặc không hợp lệ.")
                if chunks and len(silence):
                    chunks.append(silence)
                    cursor += len(silence)
                weights = [max(1, len(line.split())) for line in group]
                total_weight = sum(weights)
                consumed = 0
                for line, weight in zip(group, weights):
                    start = cursor + round(len(arr) * consumed / total_weight)
                    consumed += weight
                    end = cursor + round(len(arr) * consumed / total_weight)
                    timings.append({"text": line, "start_offset": start / sr, "end_offset": end / sr})
                chunks.append(arr)
                cursor += len(arr)
            output = Path(scratch) / "voice.wav"
            sf.write(str(output), np.concatenate(chunks), sr)
            output.replace(out_wav)
        return cursor / sr, timings


def _ffmpeg_atempo_chain(tempo: float) -> str:
    """Build an FFmpeg atempo filter chain supporting any positive tempo without clipping."""
    t = max(0.25, min(4.0, float(tempo)))
    parts = []
    while t > 2.0:
        parts.append("atempo=2.0")
        t /= 2.0
    while t < 0.5:
        parts.append("atempo=0.5")
        t /= 0.5
    parts.append(f"atempo={t:.8f}")
    return ",".join(parts)


def retime_segment_audio(
    seg,
    target_duration_sec: float,
    out_wav: Optional[Path] = None,
    cancel_event: Optional[threading.Event] = None,
) -> float:
    """Stretch or compress a segment WAV via FFmpeg atempo so 100% of the sentence plays inside target_duration_sec."""
    src = Path(seg.audio_path)
    if not src.is_file():
        raise FileNotFoundError(f"Thiếu tệp âm thanh: {src}")
    info = sf.info(str(src))
    raw_dur = float(info.duration)
    target = max(0.3, float(target_duration_sec))
    if raw_dur <= 0 or abs(raw_dur - target) <= 0.03:
        return raw_dur
    tempo = raw_dur / target
    tempo = max(0.72, min(1.42, tempo))
    dest = Path(out_wav) if out_wav is not None else src.with_name(f"{src.stem}_fit_{round(target * 1000)}.wav")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.stem}.tmp.{os.getpid()}.wav")
    try:
        run_cancellable_subprocess(
            [
                "ffmpeg",
                "-y",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-af",
                _ffmpeg_atempo_chain(tempo),
                "-ar",
                "24000",
                "-ac",
                "1",
                str(tmp),
            ],
            cancel_event=cancel_event,
        )
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    actual = float(sf.info(str(dest)).duration)
    cues = getattr(seg, "sub_timings", None) or []
    if cues and raw_dur > 0:
        ratio = actual / raw_dur
        seg.sub_timings = [
            {
                **cue,
                "start_offset": cue["start_offset"] * ratio,
                "end_offset": cue["end_offset"] * ratio,
            }
            for cue in cues
        ]
    seg.audio_path = str(dest)
    seg.actual_audio_sec = actual
    return actual


def synthesize_script_audio(
    script: ReviewScript,
    cfg: OmniVoiceConfig,
    audio_dir: Path,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    review_cfg: Optional[ReviewConfig] = None,
    output_name_prefix: str = "",
) -> ReviewScript:
    if not script.segments:
        raise ValueError("Kịch bản chưa có lời dẫn.")
    if len({seg.segment_id for seg in script.segments}) != len(script.segments):
        raise ValueError("Kịch bản có mã đoạn bị trùng.")
    synth = OmniVoiceSynthesizer(cfg, cache_dir=audio_dir / "_voice_cache")
    audio_dir.mkdir(parents=True, exist_ok=True)
    refs = [cfg.ref_audio, cfg.voice_prompt_cache, cfg.external_srt]
    for profile in cfg.voices.values():
        refs.extend([profile.ref_audio, profile.prompt_cache])
    if cfg.mode == "piper_tts":
        model = _resolve_piper_model(cfg.piper_model)
        refs.extend([model, model + ".json"])
    stamps = [
        (
            name,
            Path(name).stat().st_mtime_ns,
            hashlib.sha256(Path(name).read_bytes()).hexdigest() if cfg.mode == "local" else "",
        )
        for name in refs
        if name and Path(name).is_file()
    ]
    public_voice = cfg.model_dump_json(
        exclude={"api_key", "gemini_api_key", "openai_tts_key", "elevenlabs_api_key", "cit_api_key"}
    )
    settings = json.dumps([public_voice, stamps, script.language, bool(output_name_prefix), 5], ensure_ascii=False)

    if cfg.mode == "external":
        settings += json.dumps(
            [[s.narration_text, s.pause_ms] for s in script.segments] + [getattr(review_cfg, "whisper_model", "")],
            ensure_ascii=False,
        )

    def location(seg):
        check_cancelled(cancel_event)
        key = hashlib.sha256(
            json.dumps(
                [
                    settings,
                    seg.narration_text,
                    seg.voice_id,
                    seg.emotion_tag,
                    seg.pause_ms,
                    script.notes.get("takes", {}).get(str(seg.segment_id)),
                ]
            ).encode("utf-8")
        ).hexdigest()[:24]
        raw = audio_dir / "_raw" / f"{seg.segment_id:03d}_{key}.wav"
        return raw, raw.with_suffix(".json")

    def cached(seg):
        raw, meta = location(seg)
        try:
            cues = json.loads(meta.read_text(encoding="utf-8"))
            info = sf.info(str(raw))
            if info.frames > 0 and info.samplerate == 24000 and info.channels == 1 and cues:
                return raw, info.duration, cues
        except (OSError, RuntimeError, ValueError):
            pass

    def render(seg):
        hit = cached(seg)
        if hit:
            return hit
        raw, meta = location(seg)
        try:
            with _MODEL_LOCK if cfg.mode in ("local", "piper_tts") else _TTS_LIMIT:
                check_cancelled(cancel_event)
                duration, cues = synth.synthesize_segment_with_timings(
                    seg.narration_text,
                    seg.voice_id,
                    seg.emotion_tag,
                    seg.pause_ms,
                    raw,
                    cancel_event,
                    script.language,
                )
            if output_name_prefix and seg.pause_ms:
                data, sr = sf.read(raw, dtype="float32")
                padding = round(sr * min(1000, max(0, seg.pause_ms)) / 1000.0)
                sf.write(raw, np.pad(data, (0, padding)), sr)
                duration = (len(data) + padding) / sr
        except quota.QuotaStop as exc:
            raise quota.QuotaStop(
                f"{exc.stage} · câu {seg.segment_id}/{len(script.segments)}", exc.name, exc.reason, exc.wait
            ) from None
        except Exception as exc:
            check_cancelled(cancel_event)
            raise RuntimeError(f"{cfg.mode} · câu {seg.segment_id} · {exc}") from exc
        meta.write_text(json.dumps(cues, ensure_ascii=False), encoding="utf-8")
        return raw, duration, cues

    results = [cached(seg) for seg in script.segments]
    done = sum(r is not None for r in results)
    if done and output_name_prefix:
        quota.units("speech", done, len(results), cached=True)

    def progress(idx, result):
        nonlocal done
        results[idx] = result
        done += 1
        if progress_callback:
            progress_callback(done, len(results), script.segments[idx].voice_id)

    missing = [
        (idx, _sanitize_for_tts_and_platform(seg.narration_text, script.language))
        for idx, seg in enumerate(script.segments)
        if results[idx] is None
    ]
    if cfg.mode == "external" and missing:
        done = 0
        v7.align(script, cfg, review_cfg, audio_dir, cancel_event, progress, location)
        missing = []
    if (
        cfg.mode == "edge_tts"
        and not (cfg.pronunciation or cfg.aliases)
        and (len(missing) >= 3 or (quota.grounded() and len(missing) >= 2))
    ):
        import edge_batch

        folder = audio_dir / "_raw"
        folder.mkdir(exist_ok=True, parents=True)
        from concurrent.futures import ThreadPoolExecutor, as_completed
        from contextvars import copy_context

        guard = threading.Lock()

        def batch_progress(idx, result):
            with guard:
                progress(idx, result)

        def read_group(group):
            check_cancelled(cancel_event)
            if len(group) == 1:
                idx = group[0][0]
                batch_progress(idx, render(script.segments[idx]))
                return
            try:
                with _TTS_LIMIT:
                    parts = edge_batch.synthesize(
                        [line for _, line in group], cfg, folder, cancel_event, _read_audio
                    )
            except edge_batch.AmbiguousBoundary:
                quota.warn("Edge trả mốc từ thiếu hoặc lệch. Đã đọc riêng từng câu trong nhóm đó.")
                for idx, _ in group:
                    batch_progress(idx, render(script.segments[idx]))
                return
            for (idx, _), (data, cues) in zip(group, parts, strict=True):
                seg = script.segments[idx]
                raw, meta = location(seg)
                check_cancelled(cancel_event)
                if output_name_prefix and seg.pause_ms:
                    data = np.pad(data, (0, round(24 * min(1000, max(0, seg.pause_ms)))))
                with TemporaryDirectory(dir=folder) as tmp:
                    wav = Path(tmp) / "line.wav"
                    sf.write(wav, data, 24000)
                    wav.replace(raw)
                meta.write_text(json.dumps(cues, ensure_ascii=False), encoding="utf8")
                batch_progress(idx, (raw, len(data) / 24000, cues))

        # At most two outstanding streams, including across different jobs for the same voice.
        groups = iter(edge_batch.batches(missing))
        with ThreadPoolExecutor(max_workers=2) as pool:

            def submit():
                group = next(groups, None)
                if group:
                    pending.add(pool.submit(copy_context().run, read_group, group))

            pending = set()
            submit()
            submit()
            while pending:
                future = next(as_completed(pending))
                pending.remove(future)
                future.result()
                submit()
    elif (
        cfg.mode in ("cit_tts", "vibevoice_tts", "voicebox_tts", "gemini_tts", "openai_tts", "elevenlabs_tts", "azure_tts", "api")
        and len(missing) > 1
    ):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        from contextvars import copy_context

        key_cnt = (
            len([k for k in (cfg.gemini_api_key or os.getenv("GEMINI_API_KEY", "")).split(",") if k.strip()])
            if cfg.mode == "gemini_tts"
            else 2
        )
        max_workers = 1 if cfg.mode in ("cit_tts", "vibevoice_tts", "voicebox_tts") else min(4, max(2, key_cnt * 2), len(missing))
        guard = threading.Lock()
        pending = set()
        it = iter(missing)

        def run_one(item):
            idx, _ = item
            res = render(script.segments[idx])
            with guard:
                progress(idx, res)

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            for _ in range(max_workers):
                nxt = next(it, None)
                if nxt is not None:
                    pending.add(pool.submit(copy_context().run, run_one, nxt))
            while pending:
                fut = next(as_completed(pending))
                pending.remove(fut)
                try:
                    fut.result()
                except Exception:
                    for p in pending:
                        p.cancel()
                    raise
                nxt = next(it, None)
                if nxt is not None:
                    pending.add(pool.submit(copy_context().run, run_one, nxt))
    elif cfg.mode == "local" and not (cfg.pronunciation or cfg.aliases) and len(missing) > 1:
        # Group consecutive short segments with identical voice & speed for batched OmniVoice inference
        batch_cap = 2
        try:
            with _MODEL_LOCK:
                synth._init_local()
            batch_cap = 4 if synth._active_device.startswith("cuda") else 2
        except Exception:
            batch_cap = 1
        i = 0
        while i < len(missing):
            check_cancelled(cancel_event)
            idx0, clean0 = missing[i]
            seg0 = script.segments[idx0]
            prof0 = synth._get_profile(seg0.voice_id)
            spd0 = round(prof0.speed * EMOTION_SPEED_MAP.get(seg0.emotion_tag, 1.0), 3)
            group = []
            if len(clean0) <= 320:
                j = i
                while j < len(missing) and len(group) < batch_cap:
                    idxj, cleanj = missing[j]
                    segj = script.segments[idxj]
                    profj = synth._get_profile(segj.voice_id)
                    spdj = round(profj.speed * EMOTION_SPEED_MAP.get(segj.emotion_tag, 1.0), 3)
                    if len(cleanj) > 320 or segj.voice_id != seg0.voice_id or spdj != spd0:
                        break
                    rawj, metaj = location(segj)
                    group.append((idxj, cleanj, segj, rawj, metaj))
                    j += 1
            if len(group) >= 2:
                try:
                    with _MODEL_LOCK:
                        batch_out = synth.synthesize_batch_local(
                            group,
                            language=script.language,
                            cancel_event=cancel_event,
                            add_pause_pad=bool(output_name_prefix),
                        )
                    for b_idx, b_raw, b_dur, b_cues in batch_out:
                        progress(b_idx, (b_raw, b_dur, b_cues))
                    i += len(group)
                    continue
                except RenderCancelledError:
                    raise
                except Exception:
                    pass
            progress(idx0, render(seg0))
            i += 1
    else:
        for idx, _ in missing:
            progress(idx, render(script.segments[idx]))

    total = sum(duration for _, duration, _ in results)
    enforce_target = review_cfg is not None and review_cfg.duration_mode == "manual"
    target = review_body_duration(review_cfg) if enforce_target else total
    if target <= 0:
        raise ValueError("Thời lượng lời dẫn phải lớn hơn 0.")
    tempo = total / target
    if enforce_target and not 0.85 <= tempo <= 1.18:
        final = total + review_cfg.target_duration_sec - target
        raise ValueError(
            f"Mục tiêu {review_cfg.target_duration_sec:.0f}s, giọng đọc đo được {total:.1f}s "
            f"(dự kiến cả video {final:.1f}s). Chênh lệch quá lớn để chỉnh nhịp tự nhiên. "
            "Hãy tạo lại hoặc sửa kịch bản, hoặc đặt thời lượng phù hợp với lời dẫn."
        )

    # Retime before generating subtitles so cues and video cuts use the same audio.
    elapsed = 0.0
    previous_sample = 0
    for seg, (raw, duration, cues) in zip(script.segments, results):
        check_cancelled(cancel_event)
        final_path = audio_dir / f"{output_name_prefix}seg_{seg.segment_id:03d}.wav"
        elapsed += duration
        if enforce_target and abs(total - target) > 0.04:
            next_sample = round(elapsed / tempo * 24000)
            samples = next_sample - previous_sample
            previous_sample = next_sample
            run_cancellable_subprocess(
                [
                    "ffmpeg",
                    "-y",
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(raw),
                    "-af",
                    f"{_ffmpeg_atempo_chain(tempo)},apad,atrim=end_sample={samples}",
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    str(final_path),
                ],
                cancel_event=cancel_event,
            )
            actual = samples / 24000
            cues = [
                {
                    **cue,
                    "start_offset": cue["start_offset"] * actual / duration,
                    "end_offset": cue["end_offset"] * actual / duration,
                }
                for cue in cues
            ]
        else:
            shutil.copyfile(raw, final_path)
            actual = duration
        seg.audio_path = str(final_path)
        seg.actual_audio_sec = actual
        seg.sub_timings = cues
    if review_cfg:
        cards = review_cfg.target_duration_sec - review_body_duration(review_cfg)
        script.target_duration_sec = round(sum(seg.actual_audio_sec for seg in script.segments) + cards)
    return script
