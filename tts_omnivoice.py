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
import clone_cpu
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
    RenderCancelledError,
    VoiceProfile,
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
    parts = re.split(r"(?<=[.!?…])\s+", protected)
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
        raise ValueError("Dùng mẫu 2,5–30 giây. Nên ghi 4–6 giây trọn câu khi chạy CPU, một giọng, không nhạc.")
    if db < -47:
        raise ValueError("Bản thu quá nhỏ hoặc im lặng. Hãy thu gần mic hơn.")
    return seconds, db, clipped


def voice_report(path, stats=None):
    if not path:
        return ""
    try:
        seconds, db, clipped = stats or _reference_stats(Path(path))
        tips = []
        if clipped > 0.001:
            tips.append("Có dấu hiệu vỡ tiếng, nên giảm mức mic.")
        if db < -32:
            tips.append("Giọng hơi nhỏ, nên thu gần hơn.")
        if seconds < 4 or seconds > 12:
            tips.append("Nên dùng 4–6 giây trọn câu khi chạy CPU.")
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
        self._engine = None
        self._threads = 0
        self._retake = False
        self._ref_fingerprints = {}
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

    def _init_local(self, force_fp32=False) -> None:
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
            print("[OmniVoice] PyTorch chưa hỗ trợ CUDA trên máy này -> tự động chuyển sang CPU.")
            device = "cpu"

        dtype = dtype_map.get(self.cfg.dtype, torch.float16)
        if device == "cpu" and dtype in (torch.float16, torch.bfloat16):
            dtype = torch.float32

        engine = None
        if device == "cpu":
            self._threads = clone_cpu.thread_count(self.cfg.cpu_threads)
            torch.set_num_threads(self._threads)
            try:
                torch.set_num_interop_threads(1)
            except RuntimeError:
                pass
            if self.cfg.clone_preset != "standard" and not force_fp32:
                engine = clone_cpu.cpu_engine(torch)
        elif device.startswith("cuda"):
            try:
                torch.backends.cuda.matmul.allow_tf32 = True
                torch.backends.cudnn.allow_tf32 = True
                torch.backends.cudnn.benchmark = True
            except Exception:
                pass

        self._active_device = device
        key = (self.cfg.model_id, device, str(dtype), engine)
        with _MODEL_LOCK:
            if key not in _LOCAL_MODELS:
                _LOCAL_MODELS.clear()
                from studio_log import log_event

                log_event("Giọng đọc", f"Nạp OmniVoice trên {device} · {engine or dtype}")
                model_obj = OmniVoice.from_pretrained(self.cfg.model_id, device_map=device, dtype=dtype).eval()
                if engine:
                    try:
                        clone_cpu.convert(torch, model_obj, engine)
                    except (RuntimeError, ValueError, AttributeError, TypeError, NotImplementedError) as exc:
                        log_event(
                            "Giọng đọc",
                            f"Không bật được chế độ nhanh ({type(exc).__name__}). Đang nạp lại FP32.",
                            level="WARN",
                        )
                        quota.warn("Đã chuyển về FP32 cho OmniVoice do chế độ nhanh không tương thích.")
                        del model_obj
                        return self._init_local(force_fp32=True)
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
            self._engine = engine
            quota.progress(f"OmniVoice · {self.runtime_info()}")

    def runtime_info(self):
        if self._active_device != "cpu":
            return f"{self._active_device} · {self.cfg.num_step} bước"
        kind = self._engine or "FP32"
        return f"CPU · {kind} · {self._threads} luồng · {clone_cpu.steps(self.cfg, 'cpu')} bước"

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
        stat = source.stat()
        stamp = (
            source,
            stat.st_mtime_ns,
            stat.st_size,
            stat.st_ctime_ns,
            profile.ref_text,
            self.cfg.model_id,
            self.cfg.preprocess_ref_audio,
        )
        key = self._ref_fingerprints.get(stamp)
        if not key:
            key = hashlib.sha256(
                source.read_bytes()
                + json.dumps([profile.ref_text, self.cfg.model_id, self.cfg.preprocess_ref_audio, 2]).encode()
            ).hexdigest()
            self._ref_fingerprints[stamp] = key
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
            with TemporaryDirectory(dir=self.cache_dir) as folder:
                pending = Path(folder) / "prompt.pt"
                prompt.save(str(pending))
                pending.replace(cache)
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

        eff_steps = clone_cpu.steps(self.cfg, self._active_device)
        if self._retake and self._active_device == "cpu":
            eff_steps = 12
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
            # Reserve enough frames for Vietnamese when a very fast recording underestimates syllables.
            if self._active_device == "cpu" and self.cfg.clone_preset != "standard" and language == "vi":
                min_time = (len(text.split()) / 4.25 + 0.16) / eff_speed
                if hasattr(self._model, "_estimate_target_tokens") and hasattr(clone_prompt, "ref_audio_tokens"):
                    natural = self._model._estimate_target_tokens(
                        text, clone_prompt.ref_text, clone_prompt.ref_audio_tokens.size(-1), speed=eff_speed
                    )
                    if natural < min_time * self._model.audio_tokenizer.config.frame_rate:
                        gen_kwargs["duration"] = min_time
        elif profile.instruct:
            safe_inst = _sanitize_instruct(profile.instruct)
            if safe_inst:
                gen_kwargs["instruct"] = safe_inst

        def run():
            with (
                torch.inference_mode(),
                clone_cpu.generation(torch, self._model, bool(self._engine), cancel_event),
            ):
                return self._model.generate(**gen_kwargs)

        try:
            audio = run()
        except RenderCancelledError:
            raise
        except (RuntimeError, TypeError, AttributeError, NotImplementedError, ValueError) as exc:
            check_cancelled(cancel_event)
            if not self._engine:
                raise
            from studio_log import log_event

            log_event(
                "Giọng đọc",
                f"OmniVoice chế độ nhanh gặp {type(exc).__name__}. Đọc lại câu bằng FP32.",
                level="WARN",
            )
            quota.warn("Chế độ nhanh không tương thích. Vẫn giữ giọng mẫu và chuyển sang FP32.")
            self._model = None
            self._init_local(force_fp32=True)
            audio = run()
        wave_arr = audio[0]
        if hasattr(wave_arr, "detach"):
            wave_arr = wave_arr.detach().float().cpu().numpy()
        arr = np.asarray(wave_arr, dtype=np.float32).reshape(-1)
        return arr, float(len(arr) / 24000.0)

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
        clean_text = _sanitize_for_tts_and_platform(text, target_lang=language)
        if not clean_text or not any(ch.isalnum() for ch in clean_text):
            raise ValueError("Đoạn lời dẫn trống sau khi chuẩn hóa.")
        sentences = _split_sentences_for_pacing(clean_text) or [clean_text]
        limit = {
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
            if groups[-1] and group_length + len(sentence) + 1 > limit:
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
    refs = [cfg.ref_audio, cfg.voice_prompt_cache]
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
    public_voice = cfg.model_dump_json(exclude=cfg.cache_exclusions())

    def take(seg):
        if cfg.mode != "local":
            return None
        mark = (script.notes.get("clone_takes") or {}).get(str(seg.segment_id))
        if isinstance(mark, dict) and mark.get("text") == seg.narration_text:
            return mark.get("token")
        return None

    settings = json.dumps([public_voice, stamps, script.language, bool(output_name_prefix), 5], ensure_ascii=False)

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
                    *([take(seg)] if take(seg) else []),
                ]
            ).encode("utf-8")
        ).hexdigest()[:24]
        prefix = "clone" if cfg.mode == "local" and output_name_prefix else f"{seg.segment_id:03d}"
        raw = audio_dir / "_raw" / f"{prefix}_{key}.wav"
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
                if cfg.mode == "local":
                    synth._retake = bool(take(seg))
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
                padding = round(sr * min(500, max(0, seg.pause_ms)) / 1000.0)
                sf.write(raw, np.pad(data, (0, padding)), sr)
                duration = (len(data) + padding) / sr
        except RenderCancelledError:
            raise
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
    if cfg.mode == "edge_tts" and (len(missing) >= 3 or (quota.grounded() and len(missing) >= 2)):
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
                    data = np.pad(data, (0, round(24 * min(500, max(0, seg.pause_ms)))))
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
    else:
        remaining = sum(len(text.split()) for _, text in missing)
        elapsed = 0.0
        syllables = 0
        warm = False
        if cfg.mode == "local" and done:
            quota.progress(f"OmniVoice · dùng lại {done}/{len(results)} câu đã đọc.")
        for idx, text in missing:
            start = time.monotonic()
            seg = script.segments[idx]
            hit = cached(seg) if cfg.mode == "local" else None
            progress(idx, hit or render(seg))
            if cfg.mode == "local":
                weight = len(text.split())
                remaining -= weight
                if not hit:
                    if warm:
                        elapsed += time.monotonic() - start
                        syllables += weight
                    warm = True
                if remaining and syllables and (done == 2 or done % 5 == 0):
                    eta = max(1, round(elapsed * remaining / syllables))
                    quota.progress(
                        f"OmniVoice · {done}/{len(results)} câu · ước tính còn {eta // 60} phút {eta % 60:02d} giây cho giọng đọc."
                    )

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
                    f"atempo={tempo:.8f},apad,atrim=end_sample={samples}",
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
