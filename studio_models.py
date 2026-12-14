"""One registry and one synthesis path for the studio, diagnostics and final exports."""

from pathlib import Path
import hashlib, os, re, threading, time
from tempfile import TemporaryDirectory
import requests
from config import GEMINI_EXCLUDE_RE, GEMINI_MODEL_CASCADE, LLMConfig, OmniVoiceConfig, gemini_model_sort_key
from script_generator import _call_llm_json
from vision_analyzer import _describe_batch_openai, _describe_batch_gemini
from tts_omnivoice import OmniVoiceSynthesizer, _MODEL_LOCK, voice_report
from PIL import Image
import numpy as np
import soundfile as sf
from uuid import uuid4

WRITERS = {
    "gemini": (
        "Google Gemini",
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta",
        ["auto", *GEMINI_MODEL_CASCADE],
    ),
    "openai": (
        "OpenAI",
        "OPENAI_API_KEY",
        "https://api.openai.com/v1",
        [
            "gpt-5.4-mini",
            "gpt-6.3-astra",
            "gpt-6.2-sol",
            "gpt-6.2-astra",
            "gpt-6.1-sol",
            "gpt-5.5",
            "gpt-4.1-mini",
            "gpt-4.1",
        ],
    ),
    "openrouter": (
        "OpenRouter",
        "OPENROUTER_API_KEY",
        "https://openrouter.ai/api/v1",
        ["openai/gpt-5.4-mini", "google/gemini-3.8-flash"],
    ),
    "mistral": (
        "Mistral",
        "MISTRAL_API_KEY",
        "https://api.mistral.ai/v1",
        ["mistral-small-latest", "mistral-large-latest"],
    ),
    "groq": (
        "Groq",
        "GROQ_API_KEY",
        "https://api.groq.com/openai/v1",
        ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
    ),
    "ollama": (
        "Ollama · trên PC",
        "OLLAMA_API_KEY",
        os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"),
        ["qwen3:8b", "gemma3:4b"],
    ),
    "custom": (
        "Tương thích OpenAI",
        "OPENAI_COMPATIBLE_API_KEY",
        os.getenv("LLM_BASE_URL", ""),
        [os.getenv("LOCAL_MODEL", "local-model")],
    ),
}
GENVOICES = "Charon Kore Orus Sulafat Fenrir Aoede Iapetus Algenib Gacrux Puck Leda Zephyr Despina Enceladus Algieba Achernar Callirrhoe Autonoe Umbriel Erinome Rasalgethi Laomedeia Alnilam Schedar Pulcherrima Achird Zubenelgenubi Vindemiatrix Sadachbia Sadaltager".split()
REALTIME = "marin cedar alloy ash ballad coral echo sage shimmer verse".split()
PIPER = "vi_VN-vais1000-medium"
PIPER_SHA = [
    "0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471",
    "19240ab1eb13e5eb9c7dd00f9d1de5db08ff88d591c5008cbd24f1a25f51e13a",
]
PIPER_DIR = Path.home() / ".piper" / "models"
PIPER_LOCK = threading.Lock()
VOICES = {
    "edge_tts": (
        "Microsoft Edge",
        "",
        {
            "Edge Neural": [
                "vi-VN-NamMinhNeural",
                "en-US-GuyNeural",
                "en-US-JennyNeural",
                "ja-JP-KeitaNeural",
                "ko-KR-InJoonNeural",
                "zh-CN-YunxiNeural",
            ]
        },
    ),
    "gemini_tts": (
        "Google Gemini",
        "GEMINI_API_KEY",
        {m: GENVOICES for m in ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]},
    ),
    "openai_tts": (
        "OpenAI",
        "OPENAI_API_KEY",
        {
            "gpt-realtime-2.1-mini": REALTIME,
            "gpt-realtime-2.1": REALTIME,
            "gpt-4o-mini-tts": REALTIME + ["nova", "onyx", "fable"],
        },
    ),
    "elevenlabs_tts": (
        "ElevenLabs",
        "ELEVENLABS_API_KEY",
        {m: [] for m in ["eleven_v4", "eleven_v4_turbo", "eleven_v3", "eleven_flash_v2_5"]},
    ),
    "azure_tts": (
        "Azure Speech",
        "AZURE_SPEECH_KEY",
        {
            "Azure Neural": [
                "vi-VN-NamMinhNeural",
                "vi-VN-Grant:MAI-Voice-2.1-Flash",
                "vi-VN-Harper:MAI-Voice-2.1",
                "vi-VN-Harper:MAI-Voice-2.1-Flash",
            ]
        },
    ),
    "piper_tts": ("Piper · ngoại tuyến", "", {"Piper CPU": [PIPER]}),
    "local": ("OmniVoice · nhân bản", "", {"OmniVoice": ["Bản thu cá nhân"]}),
    "api": ("OmniVoice · máy chủ", "OMNIVOICE_API_KEY", {"OmniVoice API": []}),
}


def catalog():
    return {
        "writers": {
            k: dict(name=n, models=m, configured=bool(os.getenv(e)) or k == "ollama")
            for k, (n, e, u, m) in WRITERS.items()
        },
        "voices": {
            k: dict(name=n, models=m, configured=bool(e and os.getenv(e)), key=bool(e))
            for k, (n, e, m) in VOICES.items()
        },
        "piper": all((PIPER_DIR / (PIPER + x)).is_file() for x in [".onnx", ".onnx.json"]),
        "region": os.getenv("AZURE_SPEECH_REGION", "southeastasia"),
    }


def piper_install():
    with PIPER_LOCK:
        PIPER_DIR.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=PIPER_DIR) as d:
            for ext, sha in zip([".onnx", ".onnx.json"], PIPER_SHA):
                dest = Path(d) / (PIPER + ext)
                url = (
                    "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/"
                    + dest.name
                )
                digest = hashlib.sha256()
                with requests.get(url, timeout=(15, 90), stream=True) as r, dest.open("wb") as f:
                    r.raise_for_status()
                    for block in r.iter_content(256 * 1024):
                        f.write(block)
                        digest.update(block)
                if digest.hexdigest() != sha:
                    raise ValueError("Tệp Piper thay đổi hoặc chưa tải đủ. Vẫn giữ bản cũ.")
            for p in Path(d).iterdir():
                p.replace(PIPER_DIR / p.name)
    return {"message": "Đã tải và xác minh hai tệp Piper VAIS."}


def writer(s):
    kind = s.get("writer", "gemini")
    if kind == "manual":
        return LLMConfig(
            provider="openai_compatible", model="manual", enable_vision=False, base_url=None
        ).model_copy(update={"api_key": None})
    if kind not in WRITERS:
        raise ValueError("Chọn dịch vụ viết.")
    name, env, url, choices = WRITERS[kind]
    if not url:
        raise ValueError("Đặt LLM_BASE_URL trong .env trên máy chạy ứng dụng rồi mở lại.")
    key = str(s.get("writer_key", "")).strip() or os.getenv(env) or ("ollama" if kind == "ollama" else "")
    url = url.rstrip("/")
    if kind == "ollama" and not url.endswith("/v1"):
        url += "/v1"
    cfg = LLMConfig(
        provider=kind if kind in ("openai", "gemini") else "openai_compatible",
        model=(s.get("model") or choices[0]).strip().removeprefix("models/"),
        vision_model=(s.get("vision_model") or "").strip().removeprefix("models/") or None,
        base_url=url,
        enable_vision=bool(s.get("vision", True)),
        temperature=0.25,
        enable_web_search=bool(s.get("search_names")),
    )
    cfg.api_key = key or None
    return cfg


def voice_key(s, mode):
    name, e, _ = VOICES[mode]
    k = str(s.get("voice_key", "")).strip() or os.getenv(e, "")
    if not k and e and s.get("writer") in WRITERS and WRITERS[s["writer"]][1] == e:
        k = str(s.get("writer_key", "")).strip()
    return k or None


def voice(s, ref=None):
    mode = s.get("voice_provider", "edge_tts")
    if mode not in VOICES:
        raise ValueError("Chọn dịch vụ giọng đọc.")
    models = VOICES[mode][2]
    mod = s.get("voice_model") or next(iter(models))
    if mod not in models:
        raise ValueError("Model giọng đọc không thuộc dịch vụ đang chọn.")
    v = str(s.get("voice") or next(iter(models[mod]), "")).strip()
    k = voice_key(s, mode)
    if not v and mode == "elevenlabs_tts":
        v = os.getenv("ELEVENLABS_VOICE_ID", "")
    if mode == "piper_tts" and v != PIPER:
        raise ValueError("Chọn giọng VAIS.")
    if mode == "openai_tts" and v not in models[mod]:
        raise ValueError("Tên giọng chưa khớp model OpenAI.")
    if mode == "local" and (not s.get("consent") or not ref or not str(s.get("reference_text", "")).strip()):
        raise ValueError("Hãy tải giọng mẫu, nhập đúng lời trong bản thu và xác nhận quyền dùng giọng.")
    fields = dict(
        mode=mode,
        speed=float(s.get("speed", 1.08)),
        sentence_pause_ms=int(s.get("pause", 80)),
        voice_direction=str(s.get("direction", ""))[:300],
        api_key=k if mode in ("api", "azure_tts") else None,
        gemini_api_key=None,
        openai_tts_key=None,
        elevenlabs_api_key=None,
        ref_audio=str(ref) if ref and mode == "local" else None,
        ref_text=s.get("reference_text") if mode == "local" else None,
        voice_prompt_cache=None,
    )
    if mode == "local":
        preset = s.get("clone_preset") or "fast"
        if preset not in ("turbo", "fast", "standard"):
            raise ValueError("Chọn chế độ tốc độ hợp lệ cho OmniVoice.")
        device = s.get("clone_device") or "default"
        if device not in ("default", "auto", "cpu"):
            raise ValueError("Chọn thiết bị tự động hoặc CPU.")
        if device != "default":
            fields["device"] = device
        threads = str(s.get("cpu_threads") or 0)
        if not threads.isdecimal() or not 0 <= int(threads) <= 32:
            raise ValueError("Nhập từ 0 đến 32 luồng CPU. Số 0 để máy tự chọn.")
        fields.update(clone_preset=preset, cpu_threads=int(threads))
    if mode == "gemini_tts":
        fields.update(gemini_tts_model=mod, gemini_tts_voice=v, gemini_api_key=k)
    if mode == "openai_tts":
        fields.update(openai_tts_model=mod, openai_tts_voice=v, openai_tts_key=k)
    if mode == "elevenlabs_tts":
        fields.update(elevenlabs_model=mod, elevenlabs_voice_id=v, elevenlabs_api_key=k)
    if mode == "edge_tts":
        fields.update(edge_voice=v)
    if mode == "azure_tts":
        fields.update(azure_voice=v, azure_region=str(s.get("region", "southeastasia")).strip().lower())
    if mode == "piper_tts":
        fields.update(piper_model=PIPER)
    if mode == "api":
        fields.update(voice_name=v or None)
    return OmniVoiceConfig(**fields)


def require_voice(cfg):
    mode = cfg.mode
    if mode == "piper_tts" and not catalog()["piper"]:
        raise ValueError("Mở Giọng đọc và tải dữ liệu Piper trước.")
    if mode == "local":
        import importlib.util

        if not importlib.util.find_spec("omnivoice"):
            raise ValueError(
                "Máy CPU chạy setup_clone_cpu.bat để cài OmniVoice. Máy dùng GPU chọn setup_clone.bat."
            )
        voice_report(Path(cfg.ref_audio))
    key = {
        "gemini_tts": cfg.gemini_api_key,
        "openai_tts": cfg.openai_tts_key,
        "elevenlabs_tts": cfg.elevenlabs_api_key,
        "azure_tts": cfg.api_key,
    }
    if mode in key and not key[mode]:
        raise ValueError(f"Thiếu khóa {VOICES[mode][0]}. Mở Giọng đọc để nhập.")
    if mode == "elevenlabs_tts" and not cfg.elevenlabs_voice_id:
        raise ValueError("Hãy nạp danh sách giọng ElevenLabs hoặc nhập Voice ID.")


def probe_passed(value):
    color = str(value).strip().lower()
    if re.search(r"\b(not|blue|green|white|black|yellow|không|xanh|trắng|đen|vàng)\b", color):
        return False
    return bool(
        re.search(
            r"\b(red|crimson|scarlet|đỏ|rouge|rojo|f[ef]0[01]0[01])\b|红色|紅色|\b25[0-5]\s*,\s*[01]\s*,\s*[01]\b",
            color,
        )
    )


def check_writer(s):
    cfg = writer(s)
    if not cfg.api_key:
        raise ValueError("Chọn dịch vụ AI và nhập khóa tương ứng.")
    is_auto = cfg.provider == "gemini" and cfg.model.strip().lower() == "auto"
    t = time.monotonic()
    # _call_llm_json already acquires the lane. A second acquisition deadlocks.
    result = _call_llm_json(
        cfg,
        "Chỉ trả JSON. Copy the supplied number into the field studio, as an integer.",
        '{"studio": 482}',
        auto_fallback=is_auto,
    )
    if str(result.get("studio")) != "482":
        raise ValueError("Đã kết nối nhưng phản hồi kiểm tra không đúng JSON mong đợi.")
    used_label = "Gemini tự chọn" if is_auto else cfg.model
    msg = f"{used_label} đã trả đúng JSON trong {time.monotonic() - t:.1f} giây."
    if cfg.enable_vision:
        try:
            with TemporaryDirectory() as d:
                frame = Path(d) / "probe_0.0s.jpg"
                Image.new("RGB", (224, 160), "red").save(frame)
                f = _describe_batch_gemini if cfg.provider == "gemini" else _describe_batch_openai
                from studio_quota import ai_call

                vis_target = cfg.vision_model or cfg.model
                vis_auto = cfg.provider == "gemini" and vis_target.strip().lower() == "auto"
                desc = ai_call(
                    cfg,
                    "Thử đọc ảnh",
                    lambda: f(cfg, [(1, [frame])], "en"),
                    vis_target,
                    auto_fallback=vis_auto,
                )
                if not probe_passed(desc.get(1, "")):
                    raise ValueError("Ảnh thử chưa được xác nhận. Kiểm tra model đọc hình và thử lại.")
                msg += " Đã nhận diện đúng ảnh thử."
        except Exception as e:
            return {"message": msg + " Đọc hình chưa đạt. " + safe_error(e), "partial": True}
    return {"message": msg}


def safe_error(e):
    import asyncio

    if isinstance(e, asyncio.CancelledError):
        return "Kết nối bị ngắt. Hãy thử lại hoặc dùng giọng Piper trên PC."
    from studio_quota import QuotaStop, ScriptPause, inspect_limit

    if isinstance(e, (QuotaStop, ScriptPause)):
        return str(e)
    info = inspect_limit(e)
    if info:
        return str(QuotaStop("Dịch vụ API", "Kiểm tra gói đã chọn", *info))
    from pydantic import ValidationError

    if isinstance(e, ValidationError):
        return (
            "Thông số chưa hợp lệ. Kiểm tra " + ", ".join(str(x["loc"][-1]) for x in e.errors() if x["loc"]) + "."
        )
    if isinstance(e, FileNotFoundError):
        return "Thiếu tệp hoặc công cụ cần thiết. Kiểm tra đầu vào, FFmpeg và ffprobe."
    if isinstance(e, ModuleNotFoundError):
        return "Thiếu thư viện " + str(e.name) + ". Chạy lại chương trình cài đặt."
    status = (
        getattr(e, "status_code", None)
        or getattr(getattr(e, "response", None), "status_code", None)
        or getattr(e, "code", None)
    )
    if not status:
        m = re.search(r"\b(400|401|402|403|404|429|500|502|503|504)\b", str(e))
        if m:
            status = m[1]
    hints = {
        "400": "Kiểm tra model và kiểu đầu vào.",
        "401": "Khóa không hợp lệ hoặc đã hết hạn.",
        "402": "Cần kiểm tra số dư.",
        "403": "Chưa có quyền truy cập. Kiểm tra khóa, vùng và model.",
        "404": "Kiểm tra địa chỉ và mã model.",
        "429": "Vượt hạn mức hoặc tần suất. Thử lại sau.",
    }
    if status and str(status).isdigit():
        return "HTTP " + str(status) + " · " + hints.get(str(status), "Dịch vụ tạm thời không đáp ứng.")
    if isinstance(e, (requests.Timeout, TimeoutError)) or "timeout" in type(e).__name__.lower():
        return "Hết thời gian chờ. Kiểm tra mạng hoặc chọn model khác."
    if isinstance(e, requests.RequestException) or "connection" in type(e).__name__.lower():
        return "Không kết nối được với dịch vụ. Kiểm tra mạng, vùng hoặc máy chủ."
    if type(e) in (RuntimeError, ValueError) and not re.search(
        r"key=|https?://|bearer|\bsk-|AIza|AQ\.", str(e), re.I
    ):
        return str(e)[:360]
    return "Không hoàn thành được tác vụ (" + type(e).__name__ + "). Kiểm tra tệp, model và quyền truy cập."


def discover(s, which):
    if which == "voice":
        kind = s.get("voice_provider")
        if kind not in ("elevenlabs_tts", "azure_tts"):
            raise ValueError("Dịch vụ này đã có danh sách giọng.")
        k = voice_key(s, kind)
        if not k:
            raise ValueError("Hãy nhập khóa dịch vụ giọng đọc.")
        if kind == "elevenlabs_tts":
            r = requests.get(
                "https://api.elevenlabs.io/v2/voices",
                params={"page_size": 100},
                headers={"xi-api-key": k},
                timeout=(8, 20),
            )
            r.raise_for_status()
            items = [[v["voice_id"], v["name"]] for v in r.json()["voices"]]
        else:
            region = str(s.get("region", "")).strip()
            if not re.fullmatch("[a-z0-9]{3,36}", region):
                raise ValueError("Mã vùng Azure chưa đúng.")
            r = requests.get(
                f"https://{region}.tts.speech.microsoft.com/cognitiveservices/voices/list",
                headers={"Ocp-Apim-Subscription-Key": k},
                timeout=(8, 20),
            )
            r.raise_for_status()
            items = [
                [v["ShortName"], v["ShortName"]]
                for v in r.json()
                if v["Locale"] == "vi-VN" and "hoaimy" not in v["ShortName"].lower()
            ]
    else:
        cfg = writer(s)
        if not cfg.api_key and s["writer"] != "openrouter":
            raise ValueError("Hãy nhập khóa trước khi nạp model.")
        google = cfg.provider == "gemini"
        headers = (
            ({"x-goog-api-key": cfg.api_key} if google else {"Authorization": "Bearer " + cfg.api_key})
            if cfg.api_key
            else {}
        )
        r = requests.get(
            cfg.base_url.rstrip("/") + "/models",
            headers=headers,
            params={"pageSize": 1000} if google else None,
            timeout=(8, 18),
        )
        r.raise_for_status()
        data = r.json()
        if google:
            ids = [
                it["name"].removeprefix("models/")
                for it in data["models"]
                if "generateContent" in it.get("supportedGenerationMethods", [])
            ]
        else:
            ids = [it["id"] for it in data["data"]]
        filtered = [
            x
            for x in sorted(set(ids), key=gemini_model_sort_key if google else (lambda x: x))
            if not google or x.startswith(("gemini-", "gemma-"))
            if not re.search(GEMINI_EXCLUDE_RE, x.lower())
        ]
        if google:
            gemini_only = [x for x in filtered if x.startswith("gemini-")]
            if gemini_only:
                filtered = gemini_only
            items = [["auto", "auto (Tự chọn model khả dụng)"]] + [[x, x] for x in filtered]
        else:
            items = [[x, x] for x in filtered]
    if not items:
        raise ValueError("Không tìm thấy mục phù hợp trong tài khoản.")
    return {"items": items, "message": f"Đã nạp {len(items)} lựa chọn. Chạy thử để kiểm tra khả năng sử dụng."}


def sample(s, folder, ref=None):
    cfg = voice(s, ref)
    require_voice(cfg)
    phrase = (s.get("sample") or "").strip()
    if not 1 <= len(phrase) <= 1000:
        raise ValueError("Nhập câu thử dài 1–1000 ký tự.")
    dest = folder / (uuid4().hex + ".wav")
    start = time.monotonic()
    from contextlib import nullcontext

    with _MODEL_LOCK if cfg.mode in ("piper_tts", "local") else nullcontext():
        duration, _ = OmniVoiceSynthesizer(cfg, folder / "voice_cache").synthesize_segment_with_timings(
            phrase,
            "default",
            s.get("emotion", "neutral"),
            cfg.sentence_pause_ms,
            dest,
            language=s.get("language", "vi"),
        )
    audio, sr = sf.read(dest, dtype="float32")
    db = 20 * np.log10(max(1e-9, np.mean(audio**2) ** 0.5))
    if sr != 24000 or not 0.12 <= duration < 400 or not np.all(np.isfinite(audio)) or db < -62:
        dest.unlink(missing_ok=True)
        raise ValueError("Giọng trả về quá nhỏ, quá ngắn hoặc không giải mã được.")
    return {
        "file": dest.name,
        "message": f"Đã tạo {duration:.2f} giây giọng đọc trong {time.monotonic() - start:.1f} giây · 24 kHz · {db:.1f} dBFS.",
    }


def clone_bench(s, folder, ref):
    """Uncached speech, with separately measured provisioning and synthesis times."""
    if s.get("voice_provider") != "local":
        raise ValueError("Chọn OmniVoice nhân bản để đo tốc độ.")
    cfg = voice(s, ref)
    require_voice(cfg)
    lines = [
        "Vừa nghe đến cái tên ấy, mọi người trên khán đài lập tức quay lại.",
        "Thế nhưng Vương Lâm vẫn đứng yên giữa sân, ánh mắt hướng về phía đối thủ.",
    ]
    synth = OmniVoiceSynthesizer(cfg, folder / "voice_cache")
    dest = folder / (uuid4().hex + ".wav")
    chunks = []
    if not _MODEL_LOCK.acquire(blocking=False):
        raise ValueError("Máy đang tạo giọng. Đợi xong lượt này rồi đo để có kết quả chính xác.")
    try:
        start = time.monotonic()
        synth._init_local()
        synth._get_voice_clone_prompt(synth._get_profile("default"))
        ready = time.monotonic()
        with TemporaryDirectory(dir=folder) as temp:
            for i, phrase in enumerate(lines):
                part = Path(temp) / f"line{i}.wav"
                synth.synthesize_segment_with_timings(
                    phrase, "default", s.get("emotion", "neutral"), 0, part, language="vi"
                )
                arr, sr = sf.read(part, dtype="float32")
                if sr != 24000 or len(arr) < 2400 or not np.isfinite(arr).all() or np.max(np.abs(arr)) < 0.001:
                    raise ValueError("Âm thanh thử không hợp lệ. Kiểm tra lại giọng mẫu.")
                chunks.append(arr)
        elapsed = time.monotonic() - ready
    finally:
        _MODEL_LOCK.release()
    seconds = sum(len(x) for x in chunks) / 24000
    sf.write(dest, np.concatenate((chunks[0], np.zeros(4800), chunks[1])), 24000)
    return dict(
        file=dest.name,
        lines=lines,
        runtime=synth.runtime_info(),
        elapsed=elapsed,
        load=ready - start,
        seconds=seconds,
        rtf=elapsed / seconds,
    )
