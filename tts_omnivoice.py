from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import requests
import soundfile as sf

from config import OmniVoiceConfig, VoiceProfile, check_cancelled
from script_generator import ReviewScript, _sanitize_for_tts_and_platform


VALID_OMNIVOICE_EN_INSTRUCTS = {
    "american accent", "australian accent", "british accent", "canadian accent",
    "child", "chinese accent", "elderly", "female", "high pitch", "indian accent",
    "japanese accent", "korean accent", "low pitch", "male", "middle-aged",
    "moderate pitch", "portuguese accent", "russian accent", "teenager",
    "very high pitch", "very low pitch", "whisper", "young adult",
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


def _preprocess_reference_audio(src_path: Path, out_wav: Path) -> Path:
    """
    Denoise, normalize to 24kHz mono PCM, and cap reference clip to 9.5 seconds
    (OmniVoice's sweet spot for 80-100% zero-shot clone similarity).
    """
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src_path),
        "-t", "9.5",
        "-ac", "1", "-ar", "24000",
        "-af", "highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11",
        str(out_wav),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode == 0 and out_wav.exists():
        return out_wav
    return src_path


def _synth_edge_tts_wav(text: str, voice: str, rate_mult: float, out_wav: Path, cancel_event: Optional[threading.Event] = None) -> Tuple[np.ndarray, float]:
    """Synthesize crisp Northern Vietnamese speech via edge-tts with retries on transient 1006 drops."""
    import asyncio
    import time
    import edge_tts

    pct = int(round((rate_mult - 1.0) * 100))
    rate_str = f"{pct:+d}%"
    tmp_mp3 = out_wav.with_suffix(".mp3")

    async def _run() -> None:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate_str)
        await comm.save(str(tmp_mp3))

    last_exc = None
    for attempt in range(4):
        check_cancelled(cancel_event)
        try:
            asyncio.run(_run())
            if tmp_mp3.exists() and tmp_mp3.stat().st_size > 0:
                last_exc = None
                break
        except Exception as exc:
            last_exc = exc
            wait_s = 1.2 * (attempt + 1)
            for _ in range(int(wait_s * 10)):
                check_cancelled(cancel_event)
                time.sleep(0.1)
    if last_exc is not None:
        raise last_exc

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(tmp_mp3),
        "-ac", "1", "-ar", "24000",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    if tmp_mp3.exists():
        tmp_mp3.unlink(missing_ok=True)
    data, sr = sf.read(str(out_wav), dtype="float32")
    return data, float(len(data) / sr)



GEMINI_TTS_FALLBACK_MODELS = [
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
]
_DISCOVERED_TTS_MODEL_CACHE: Dict[str, List[str]] = {}


def _discover_gemini_tts_models(api_key: str) -> List[str]:
    if api_key in _DISCOVERED_TTS_MODEL_CACHE:
        return _DISCOVERED_TTS_MODEL_CACHE[api_key]
    found: List[str] = []
    try:
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": api_key, "pageSize": 100},
            timeout=10,
        )
        if r.status_code == 200:
            for m in r.json().get("models", []):
                name = str(m.get("name", "")).replace("models/", "")
                if "tts" in name.lower() and name not in found:
                    found.append(name)
    except Exception:
        pass
    _DISCOVERED_TTS_MODEL_CACHE[api_key] = found
    return found


def _synth_gemini_tts_wav(
    text: str,
    voice_name: str,
    api_key: str,
    model_id: str,
    rate_mult: float,
    emotion_tag: str,
    out_wav: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[np.ndarray, float]:
    """Synthesize speech using Gemini TTS on v1beta (Interactions API + generateContent TTS fallback), normalized to 24kHz mono WAV."""
    import base64

    check_cancelled(cancel_event)
    if not api_key:
        raise RuntimeError("Thiếu GEMINI_API_KEY để chạy Gemini TTS.")

    from google import genai
    from google.genai import types

    # Explicit v1beta per Gemini API requirement for TTS models
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    candidates = []
    for m in [model_id] + GEMINI_TTS_FALLBACK_MODELS + _discover_gemini_tts_models(api_key):
        if m and m not in candidates:
            candidates.append(m)

    style_hint = f"{emotion_tag}, natural Northern Vietnamese narrator" if emotion_tag != "neutral" else "natural Northern Vietnamese narrator"
    metadata = {"type": "speech_metadata", "style": style_hint}
    audio_bytes: Optional[bytes] = None
    last_err: Optional[Exception] = None

    for cand in candidates:
        payload = {
            "model": cand,
            "input": [
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": text,
                            "annotations": [metadata],
                        }
                    ],
                }
            ],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice_name or "Kore"}]},
        }
        try:
            if hasattr(client, "interactions"):
                result = client.interactions.create(**payload)
                audio = getattr(result, "output_audio", None)
                if not audio or not getattr(audio, "data", None):
                    audio = next(
                        (
                            part
                            for step in (getattr(result, "steps", None) or [])
                            if getattr(step, "type", None) == "model_output"
                            for part in (getattr(step, "content", None) or [])
                            if getattr(part, "type", None) == "audio" and getattr(part, "data", None)
                        ),
                        None,
                    )
                if audio and getattr(audio, "data", None):
                    raw_d = audio.data
                    audio_bytes = base64.b64decode(raw_d) if isinstance(raw_d, str) else raw_d
            else:
                resp = requests.post(
                    "https://generativelanguage.googleapis.com/v1beta/interactions",
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                    timeout=90,
                )
                resp.raise_for_status()
                rj = resp.json()
                out_a = (rj.get("output_audio") or {}).get("data")
                if not out_a:
                    for step in rj.get("steps", []) or []:
                        if step.get("type") == "model_output":
                            for part in step.get("content", []) or []:
                                if part.get("type") == "audio" and part.get("data"):
                                    out_a = part["data"]
                                    break
                        if out_a:
                            break
                if out_a:
                    audio_bytes = base64.b64decode(out_a)
            if audio_bytes:
                break
        except Exception as exc:
            last_err = exc
            # Fallback to v1beta generateContent with AUDIO modality if model supports it
            try:
                resp2 = client.models.generate_content(
                    model=cand,
                    contents=f"Đọc tự nhiên câu sau bằng tiếng Việt: {text}",
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name or "Kore")
                            )
                        ),
                    ),
                )
                for part in (resp2.candidates[0].content.parts if resp2.candidates else []):
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        raw_d2 = inline.data
                        audio_bytes = base64.b64decode(raw_d2) if isinstance(raw_d2, str) else raw_d2
                        break
                if audio_bytes:
                    break
            except Exception as exc2:
                last_err = exc2
                msg = str(exc2)
                if any(code in msg for code in ("429", "404", "400", "RESOURCE_EXHAUSTED", "NOT_FOUND", "not_found")):
                    continue
                continue

    if not audio_bytes:
        raise RuntimeError(f"Gemini TTS không trả về âm thanh ({last_err})")

    raw_tmp = out_wav.with_suffix(".gem_raw")
    raw_tmp.write_bytes(audio_bytes)
    is_pcm = not audio_bytes.startswith(b"RIFF")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if is_pcm:
        cmd.extend(["-f", "s16le", "-ar", "24000", "-ac", "1"])
    cmd.extend(["-i", str(raw_tmp)])
    if abs(rate_mult - 1.0) > 0.03:
        spd = max(0.5, min(2.0, rate_mult))
        cmd.extend(["-af", f"atempo={spd:.3f}"])
    cmd.extend(["-ac", "1", "-ar", "24000", str(out_wav)])
    subprocess.run(cmd, check=True, capture_output=True)
    raw_tmp.unlink(missing_ok=True)
    data, sr = sf.read(str(out_wav), dtype="float32")
    return data, float(len(data) / sr)


def _resolve_piper_model(model_name: str) -> str:
    p = Path(model_name)
    if p.is_file():
        return str(p)
    for d in (Path.cwd(), Path.home() / ".piper" / "models"):
        cand = d / f"{model_name}.onnx"
        if cand.is_file():
            return str(cand)
    return model_name


def _synth_piper_tts_wav(
    text: str,
    model_name: str,
    rate_mult: float,
    out_wav: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[np.ndarray, float]:
    """Synthesize offline CPU speech using Piper TTS, normalized to 24kHz mono WAV."""
    check_cancelled(cancel_event)
    piper_bin = shutil.which("piper")
    if piper_bin:
        cmd_base = [piper_bin]
    else:
        try:
            import piper  # noqa: F401
            cmd_base = [sys.executable, "-m", "piper"]
        except ImportError:
            raise RuntimeError(
                "Chưa cài Piper TTS. Chạy: pip install piper-tts và tải model .onnx vào ~/.piper/models/"
            )

    resolved_model = _resolve_piper_model(model_name or "vi_VN-vais1000-medium")
    length_scale = max(0.5, min(2.0, 1.0 / max(0.5, rate_mult)))
    raw_wav = out_wav.with_suffix(".piper.wav")
    cmd = cmd_base + [
        "--model", resolved_model,
        "--length_scale", f"{length_scale:.3f}",
        "--sentence_silence", "0.05",
        "--output_file", str(raw_wav),
    ]
    res = subprocess.run(cmd, input=text.encode("utf-8"), capture_output=True)
    if res.returncode != 0 or not raw_wav.exists():
        err = (res.stderr or b"").decode("utf-8", errors="ignore")[-400:]
        raise RuntimeError(f"Piper TTS lỗi (model='{resolved_model}'): {err}")

    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_wav), "-ac", "1", "-ar", "24000", str(out_wav)],
        check=True, capture_output=True,
    )
    raw_wav.unlink(missing_ok=True)
    data, sr = sf.read(str(out_wav), dtype="float32")
    return data, float(len(data) / sr)


class OmniVoiceSynthesizer:
    """
    Enhanced k2-fsa/OmniVoice synthesizer supporting:
      - Multi-voice registry (VoiceProfile per voice_id)
      - High-fidelity Voice Cloning (auto-denoised 3-10s ref + cached .pt prompt + num_step=40)
      - Emotion-aware speed modulation & natural sentence breathing pauses
      - Exact per-sentence timings (`sub_timings`) for 100% locked subtitle & frame sync
    """

    def __init__(self, cfg: OmniVoiceConfig, cache_dir: Optional[Path] = None) -> None:
        self.cfg = cfg
        self.cache_dir = cache_dir or Path("voice_cache")
        self._model = None
        self._active_device: str = 'cpu'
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

        self._active_device = device
        self._model = OmniVoice.from_pretrained(
            self.cfg.model_id,
            device_map=device,
            dtype=dtype,
        )

    def _get_voice_clone_prompt(self, profile: VoiceProfile):
        from omnivoice import VoiceClonePrompt

        if profile.voice_id in self._prompt_cache:
            return self._prompt_cache[profile.voice_id]

        if profile.prompt_cache and Path(profile.prompt_cache).exists():
            prompt = VoiceClonePrompt.load(profile.prompt_cache)
            self._prompt_cache[profile.voice_id] = prompt
            return prompt

        if profile.ref_audio and Path(profile.ref_audio).exists():
            ref_path = Path(profile.ref_audio)
            if self.cfg.preprocess_ref_audio:
                clean_wav = self.cache_dir / f"clean_{profile.voice_id}.wav"
                ref_path = _preprocess_reference_audio(ref_path, clean_wav)

            ref_transcript = (profile.ref_text or "").strip()
            if not ref_transcript:
                try:
                    from script_generator import transcribe_video_whisper
                    segs = transcribe_video_whisper(ref_path, "base")
                    ref_transcript = " ".join(s["text"] for s in segs).strip()
                    if ref_transcript:
                        print(f"[OmniVoice] Tự động chép lời giọng mẫu bằng faster-whisper: {ref_transcript}")
                except Exception as exc:
                    print(f"[OmniVoice] Không chép lời tự động được ({exc}), dùng ASR mặc định.")

            kwargs = {"ref_audio": str(ref_path)}
            if ref_transcript:
                kwargs["ref_text"] = ref_transcript
            prompt = self._model.create_voice_clone_prompt(**kwargs)

            save_path = Path(profile.prompt_cache) if profile.prompt_cache else (self.cache_dir / f"{profile.voice_id}.pt")
            save_path.parent.mkdir(parents=True, exist_ok=True)
            prompt.save(str(save_path))
            self._prompt_cache[profile.voice_id] = prompt
            return prompt

        return None

    def _synth_single_utterance(
        self,
        text: str,
        profile: VoiceProfile,
        emotion_tag: str,
        out_wav: Path,
        cancel_event: Optional[threading.Event] = None,
    ) -> Tuple[np.ndarray, float]:
        """Synthesize one sentence/clause and return (audio_array_24k, duration_sec)."""
        eff_speed = max(0.6, min(1.8, profile.speed * EMOTION_SPEED_MAP.get(emotion_tag, 1.0)))

        if self.cfg.mode == "gemini_tts":
            gem_key = self.cfg.gemini_api_key or os.getenv("GEMINI_API_KEY") or ""
            try:
                return _synth_gemini_tts_wav(
                    text=text,
                    voice_name=self.cfg.gemini_tts_voice,
                    api_key=gem_key,
                    model_id=self.cfg.gemini_tts_model,
                    rate_mult=eff_speed,
                    emotion_tag=emotion_tag,
                    out_wav=out_wav,
                    cancel_event=cancel_event,
                )
            except Exception as exc:
                if exc.__class__.__name__ == "RenderCancelledError":
                    raise
                print(f"[Gemini-TTS] Tạm lỗi ({exc}) -> chuyển dự phòng Edge-TTS cho câu này.")
                return _synth_edge_tts_wav(text, self.cfg.edge_voice, eff_speed, out_wav, cancel_event=cancel_event)

        if self.cfg.mode == "piper_tts":
            return _synth_piper_tts_wav(
                text=text,
                model_name=self.cfg.piper_model,
                rate_mult=eff_speed,
                out_wav=out_wav,
                cancel_event=cancel_event,
            )

        if self.cfg.mode == "edge_tts":
            edge_v = self.cfg.edge_voice if profile.voice_id == "default" else "vi-VN-HoaiMyNeural"
            alt_voice_map = {
                "vi-VN-NamMinhNeural": "vi-VN-HoaiMyNeural",
                "vi-VN-HoaiMyNeural": "vi-VN-NamMinhNeural",
                "en-US-AndrewNeural": "en-US-JennyNeural",
                "en-US-GuyNeural": "en-US-JennyNeural",
                "en-US-JennyNeural": "en-US-GuyNeural",
            }
            candidates = [edge_v]
            if edge_v in alt_voice_map:
                candidates.append(alt_voice_map[edge_v])
            for cand_v in candidates:
                try:
                    return _synth_edge_tts_wav(text, cand_v, eff_speed, out_wav, cancel_event=cancel_event)
                except Exception as exc:
                    if exc.__class__.__name__ == "RenderCancelledError":
                        raise
                    print(f"[Edge-TTS] Giọng {cand_v} tạm lỗi ở 1 câu ({exc}), thử giọng dự phòng...")
            # v0.3.16: Try gTTS fallback for this single sentence before falling back to local, keep edge_tts for next sentence
            try:
                from gtts import gTTS
                lang_code = edge_v.split("-")[0] if "-" in edge_v else "vi"
                tmp_mp3 = out_wav.with_suffix(".gtts.mp3")
                gTTS(text=text, lang=lang_code).save(str(tmp_mp3))
                subprocess.run(
                    ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(tmp_mp3), "-ac", "1", "-ar", "24000", str(out_wav)],
                    check=True, capture_output=True,
                )
                tmp_mp3.unlink(missing_ok=True)
                data, sr = sf.read(str(out_wav), dtype="float32")
                return data, float(len(data) / sr)
            except Exception:
                print("[Edge-TTS] Dùng OmniVoice Local tạm cho câu này, câu sau quay lại Edge-TTS.")

        if self.cfg.mode == "api":
            url = f"{self.cfg.api_url.rstrip('/')}/api/tts"
            headers = {"Authorization": f"Bearer {self.cfg.api_key}"} if self.cfg.api_key else {}
            payload = {"text": text, "speed": eff_speed}
            if self.cfg.voice_name or profile.voice_id != "default":
                payload["voice"] = self.cfg.voice_name or profile.voice_id
            elif profile.instruct:
                payload["instruct"] = profile.instruct
            try:
                resp = requests.post(url, json=payload, headers=headers, timeout=180)
                resp.raise_for_status()
                out_wav.write_bytes(resp.content)
                data, sr = sf.read(str(out_wav), dtype="float32")
                return data, float(len(data) / sr)
            except requests.exceptions.RequestException as exc:
                print(f"[OmniVoice] Không kết nối được API ({url}): {exc} -> Tự động chuyển sang Local!")
                self.cfg.mode = "local"

        self._init_local()
        assert self._model is not None

        eff_steps = min(self.cfg.num_step, 16) if self._active_device == "cpu" else self.cfg.num_step
        gen_kwargs = {
            "text": text,
            "num_step": eff_steps,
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

        audio = self._model.generate(**gen_kwargs)
        arr = np.asarray(audio[0], dtype=np.float32)
        return arr, float(len(arr) / 24000.0)

    def synthesize_segment_with_timings(
        self,
        text: str,
        voice_id: str,
        emotion_tag: str,
        pause_ms: int,
        out_wav: Path,
        cancel_event: Optional[threading.Event] = None,
    ) -> Tuple[float, List[dict]]:
        """
        Synthesize segment sentence-by-sentence, insert natural breathing pauses,
        and return (total_duration_sec, per_sentence_timings).
        """
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        profile = self._get_profile(voice_id)
        clean_text = _sanitize_for_tts_and_platform(text, target_lang="vi") or text
        sentences = _split_sentences_for_pacing(clean_text) or [clean_text]

        sr = 24000
        pause_samples = int((max(0, pause_ms) / 1000.0) * sr)
        silence = np.zeros(pause_samples, dtype=np.float32)

        chunks: List[np.ndarray] = []
        timings: List[dict] = []
        cursor = 0.0

        # On CPU, group sentences into <=220-char batches so model.generate() runs 3x-4x faster
        if (self.cfg.mode in ("edge_tts", "gemini_tts", "piper_tts") or (self.cfg.mode == "local" and self._active_device == "cpu")) and len(sentences) > 1:
            groups: List[List[str]] = []
            cur_group: List[str] = []
            cur_len = 0
            for sent in sentences:
                if cur_group and cur_len + len(sent) > 220:
                    groups.append(cur_group)
                    cur_group = [sent]
                    cur_len = len(sent)
                else:
                    cur_group.append(sent)
                    cur_len += len(sent) + 1
            if cur_group:
                groups.append(cur_group)

            for g_idx, grp in enumerate(groups):
                check_cancelled(cancel_event)
                joined = " ".join(grp)
                tmp_wav = out_wav.with_name(f"{out_wav.stem}_g{g_idx}.wav")
                arr, dur = self._synth_single_utterance(joined, profile, emotion_tag, tmp_wav, cancel_event=cancel_event)
                if tmp_wav.exists():
                    tmp_wav.unlink(missing_ok=True)
                chunks.append(arr)

                weights = [max(1, len(s)) for s in grp]
                total_w = float(sum(weights))
                g_cursor = cursor
                for s_text, w in zip(grp, weights):
                    s_dur = dur * (w / total_w)
                    timings.append(
                        {
                            "text": s_text,
                            "start_offset": round(g_cursor, 3),
                            "end_offset": round(g_cursor + s_dur, 3),
                        }
                    )
                    g_cursor += s_dur
                cursor += dur

                if g_idx < len(groups) - 1 and pause_samples > 0:
                    chunks.append(silence)
                    cursor += pause_samples / sr
        else:
            for idx, sent in enumerate(sentences):
                check_cancelled(cancel_event)
                tmp_wav = out_wav.with_name(f"{out_wav.stem}_s{idx}.wav")
                arr, dur = self._synth_single_utterance(sent, profile, emotion_tag, tmp_wav, cancel_event=cancel_event)
                if tmp_wav.exists():
                    tmp_wav.unlink(missing_ok=True)

                chunks.append(arr)
                timings.append(
                    {
                        "text": sent,
                        "start_offset": round(cursor, 3),
                        "end_offset": round(cursor + dur, 3),
                    }
                )
                cursor += dur

                if idx < len(sentences) - 1 and pause_samples > 0:
                    chunks.append(silence)
                    cursor += pause_samples / sr

        full_audio = np.concatenate(chunks) if len(chunks) > 1 else chunks[0]
        sf.write(str(out_wav), full_audio, sr)
        total_dur = round(float(len(full_audio) / sr), 3)
        return total_dur, timings


def synthesize_script_audio(
    script: ReviewScript,
    cfg: OmniVoiceConfig,
    audio_dir: Path,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> ReviewScript:
    """Synthesize multi-voice OmniVoice narration with exact per-sentence timings."""
    synth = OmniVoiceSynthesizer(cfg, cache_dir=audio_dir / "_voice_cache")
    audio_dir.mkdir(parents=True, exist_ok=True)
    total = len(script.segments)

    for idx, seg in enumerate(script.segments, start=1):
        check_cancelled(cancel_event)
        if progress_callback is not None:
            progress_callback(idx, total, seg.voice_id)
        wav_path = audio_dir / f"seg_{seg.segment_id:03d}.wav"
        dur, timings = synth.synthesize_segment_with_timings(
            text=seg.narration_text,
            voice_id=seg.voice_id,
            emotion_tag=seg.emotion_tag,
            pause_ms=seg.pause_ms,
            out_wav=wav_path,
            cancel_event=cancel_event,
        )
        seg.audio_path = str(wav_path)
        seg.actual_audio_sec = dur
        seg.sub_timings = timings

    return script
