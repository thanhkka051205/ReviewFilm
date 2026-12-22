"""One registry and one synthesis path for the studio, diagnostics and final exports."""

from pathlib import Path
import hashlib, os, re, threading, time
from tempfile import TemporaryDirectory
import requests
from config import GEMINI_EXCLUDE_RE, GEMINI_MODEL_CASCADE, OPENAI_MODEL_CASCADE, studio_gemini_allowed, LLMConfig, OmniVoiceConfig, gemini_model_sort_key, openai_model_sort_key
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
        ["auto", *(m for m in GEMINI_MODEL_CASCADE if studio_gemini_allowed(m, google_only=True))],
    ),
    "openai": (
        "OpenAI",
        "OPENAI_API_KEY",
        "https://api.openai.com/v1",
        ["auto", *OPENAI_MODEL_CASCADE],
    ),
    "openrouter": (
        "OpenRouter",
        "OPENROUTER_API_KEY",
        "https://openrouter.ai/api/v1",
        ["auto", "google/gemini-3.6-flash", "google/gemini-3.5-flash-lite", "openai/gpt-6.3-astra", "openai/gpt-5.4-mini"],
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
        ["qwen3:8b", "gemma3:4b","qwen2.5vl:3b","qwen2.5vl:7b"],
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
from config import GENRE_VOICE_PROFILES
import studio_voice7 as v7

CIT_VOICES = ["Thiện Minh"] + [name for name in v7.CATALOG[v7.TURBO] if name != "Thiện Minh"]
VOICES = {
    "vieneu_tts": ("VieNeu · CPU miễn phí", "", {v7.TURBO: CIT_VOICES, v7.NANO: list(v7.CATALOG[v7.NANO])}),
    "vieneu_clone": ("VieNeu · nhân bản CPU", "", {k: ["Giọng mẫu cá nhân"] for k in v7.CATALOG}),
    "vibevoice_tts": (
        "VibeVoice · Microsoft",
        "",
        {
            "VibeVoice-Realtime-0.5B": ["Carter", "Emma", "Davis", "Frank", "Grace", "Mike", "Samuel", "Alice"],
            "VibeVoice-1.5B": ["Alice", "Carter", "Emma"],
        },
    ),
    "voicebox_tts": ("Voicebox Studio · Offline", "", {"Voicebox Offline": [""]}),
    "external": ("Bản thu ngoài · cả bài", "", {"Theo SRT hoặc Whisper": ["Lời đã thu"]}),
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
        "voice_details": v7.CATALOG,
        "genre_samples": v7.SAMPLES,
        "genre_voices": {
            k: {
                **v,
                "cit_voice": {"mystery": "Quang Sơn", "comedy": "Quỳnh Anh", "movie_review": "Minh Triết"}.get(
                    k, v["cit_voice"]
                ),
            }
            for k, v in GENRE_VOICE_PROFILES.items()
        },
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
            provider="openai_compatible", model="manual", enable_vision=False, base_url=None, offline_pipeline=bool(s.get("offline_pipeline")), local_vision_model=s.get("local_vision_model","qwen2.5vl:3b")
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
    backup_key = str(s.get("backup_writer_key", "")).strip()
    backup_model = str(s.get("backup_model", "")).strip().removeprefix("models/")
    billing_mode = s.get("billing_mode", "legacy")
    latest = (kind in ("gemini", "openai") or billing_mode != "legacy") and s.get("model_policy", "latest" if kind in ("gemini", "openai") else "manual") != "manual"
    if latest:
        backup_model = "auto"
    if kind == "gemini":
        fb_openai_key = backup_key or os.getenv("OPENAI_API_KEY", "").strip() or None
        fb_openai_model = backup_model or "auto"
        fb_gemini_key = None
        fb_gemini_model = "auto"
    elif kind == "openai":
        fb_gemini_key = backup_key or os.getenv("GEMINI_API_KEY", "").strip() or None
        fb_gemini_model = backup_model or "auto"
        fb_openai_key = None
        fb_openai_model = "auto"
    else:
        fb_gemini_key = backup_key if backup_key.startswith(("AIza", "AQ.")) else (os.getenv("GEMINI_API_KEY", "").strip() or None)
        fb_openai_key = backup_key if (backup_key and not backup_key.startswith(("AIza", "AQ."))) else (os.getenv("OPENAI_API_KEY", "").strip() or None)
        fb_openai_model = backup_model or "auto"
        fb_gemini_model = backup_model or "auto"
    if kind=="ollama" and s.get("offline_pipeline"):
        from urllib.parse import urlsplit
        target=urlsplit(url)
        if target.hostname not in {"127.0.0.1","localhost","::1"} or target.scheme not in {"http","https"}:
            raise ValueError("Ollama offline cần địa chỉ trên chính máy này.")
        if "cloud" in str(s.get("model","")).casefold():
            raise ValueError("Hãy chọn model Ollama đã tải về máy.")
        latest=False
        billing_mode="legacy"
        fb_gemini_key=fb_openai_key=None
        key="ollama"
        if s.get("model") in ("auto",None,""):s=dict(s,model=choices[0])
    cfg = LLMConfig(
        provider=kind if kind in ("openai", "gemini") else "openai_compatible",
        model="auto" if latest else (s.get("model") or choices[0]).strip().removeprefix("models/"),
        vision_model=None if latest else (s.get("vision_model") or "").strip().removeprefix("models/") or None,
        base_url=url,
        enable_vision=bool(s.get("vision", True)),
        temperature=0.25,
        enable_web_search=bool(s.get("search_names", True)) and billing_mode != "free" and not s.get("offline_pipeline"),
        offline_pipeline=bool(s.get("offline_pipeline")),
        local_vision_model=s.get("local_vision_model","qwen2.5vl:3b"),
        local_vision_policy=__import__("fast_vision737").mode(s.get("local_vision_policy")),
        billing_mode=billing_mode,
        free_project_confirmed=s.get("free_project_confirmed") is True,
        fallback_gemini_key=fb_gemini_key,
        fallback_openai_key=fb_openai_key,
        fallback_openai_model=fb_openai_model,
        fallback_gemini_model=fb_gemini_model,
    )
    cfg.studio_gemini_ceiling = True
    # Old saved manual selections above the ceiling migrate to Auto without changing billing mode.
    for field in ("model", "vision_model", "fallback_gemini_model", "fallback_openai_model"):
        value = getattr(cfg, field)
        google_only = field == "fallback_gemini_model" or (kind == "gemini" and field in ("model", "vision_model"))
        if value and not studio_gemini_allowed(value, google_only=google_only):
            setattr(cfg, field, None if field == "vision_model" else "auto")
    if kind=="ollama" and s.get("offline_pipeline"):
        cfg.fallback_openai_key=None
        cfg.fallback_gemini_key=None
    cfg.api_key = key or None
    return cfg


def voice_key(s, mode):
    name, e, _ = VOICES[mode]
    k = str(s.get("voice_key", "")).strip() or os.getenv(e, "")
    if not k and e and s.get("writer") in WRITERS and WRITERS[s["writer"]][1] == e:
        k = str(s.get("writer_key", "")).strip()
    return k or None


def voice(s, ref=None):
    mode = s.get("voice_provider", "vieneu_tts" if s.get("offline_pipeline") else "edge_tts")
    if mode == "cit_tts":
        raise ValueError("CIT Voice Studio API đã được bỏ. Chọn lại giọng VieNeu hoặc Voicebox Offline; WAV cũ không bị xóa.")
    if mode not in VOICES:
        raise ValueError("Chọn dịch vụ giọng đọc.")
    models = VOICES[mode][2]
    mod = s.get("voice_model") or next(iter(models))
    if mode == "voicebox_tts" and mod == "Voicebox Local API":
        mod = "Voicebox Offline"
    if mod not in models:
        raise ValueError("Model giọng đọc không thuộc dịch vụ đang chọn.")
    v = str(s.get("voice") or next(iter(models[mod]), "")).strip()
    k = voice_key(s, mode)
    if mode == "vieneu_tts" and v not in models[mod]:
        raise ValueError("Giọng không có trong model này. Hãy chọn lại đúng giọng.")
    if mode == "vieneu_clone" and (s.get("consent") is not True or not ref):
        raise ValueError("Cần mẫu giọng và xác nhận quyền sử dụng giọng này.")
    if mode == "external" and not ref:
        raise ValueError("Tải lên bản thu lời kể cả bài trước.")
    if not v and mode == "elevenlabs_tts":
        v = os.getenv("ELEVENLABS_VOICE_ID", "")
    if mode == "piper_tts" and v=="vietnamese":v=PIPER
    if mode == "piper_tts" and v != PIPER:
        raise ValueError("Chọn giọng VAIS.")
    if mode == "openai_tts" and v not in models[mod]:
        raise ValueError("Tên giọng chưa khớp model OpenAI.")
    if mode == "local" and (not s.get("consent") or not ref or not str(s.get("reference_text", "")).strip()):
        raise ValueError("Hãy tải giọng mẫu, nhập đúng lời trong bản thu và xác nhận quyền dùng giọng.")
    fields = dict(
        mode=mode,
        speed=float(s.get("speed", 1 if mode == "external" else 1.08)),
        sentence_pause_ms=int(s.get("pause", 80)),
        voice_direction=str(s.get("direction", ""))[:300],
        api_key=k if mode in ("api", "azure_tts") else None,
        gemini_api_key=None,
        openai_tts_key=None,
        elevenlabs_api_key=None,
        ref_audio=str(ref) if ref and mode in ("local", "external", "vieneu_clone") else None,
        ref_text=s.get("reference_text") if mode in ("local", "vieneu_clone") else None,
        voice_prompt_cache=None,
    )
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
    from script_quality import lexicon

    names, spoken = lexicon(s.get("name_map", ""))
    fields["pronunciation"] = spoken
    fields["aliases"] = {r["aliases"]: r["name"] for r in names if r["aliases"]}
    if mode in v7.FITTED and s.get("edit_profile") != "lucia_story_v1":
        fields["sentence_pause_ms"] = max(500, min(1000, int(s.get("pause") or 500)))
    if mode == "vibevoice_tts":
        fields.update(vibevoice_voice=v or "Carter", vibevoice_base_url=str(s.get("vibevoice_base_url") or "http://127.0.0.1:8000").strip())
    if mode == "voicebox_tts":
        fields.update(voicebox_voice=v)
    if mode in v7.NATIVE:
        fields.update(vieneu_voice_id=v, cit_model=mod, cit_threads=int(s.get("cit_threads") or 0))
    if mode == "api":
        fields.update(voice_name=v or None)
    cfg = OmniVoiceConfig(**fields)
    if s.get("offline_pipeline"):
        from offline736 import check_voice
        check_voice(cfg)
    return cfg


def require_voice(cfg):
    mode = cfg.mode
    if mode in v7.NATIVE:
        from importlib.util import find_spec

        if not find_spec("vieneu"):
            raise ValueError("Chạy setup_cit_vieneu.bat trước khi dùng VieNeu.")
    if mode == "voicebox_tts":
        from voicebox_local import selected_voice
        selected_voice(cfg.voicebox_voice, None)
    if mode == "piper_tts" and not catalog()["piper"]:
        raise ValueError("Mở Giọng đọc và tải dữ liệu Piper trước.")
    if mode == "local":
        import importlib.util

        if not importlib.util.find_spec("omnivoice"):
            raise ValueError("Chạy setup_clone_cpu.bat hoặc setup_clone.bat, rồi mở CHAY_STUDIO_CLONE.bat để dùng OmniVoice.")
        from clone_dependency import transformer_conflicts
        conflicts = transformer_conflicts()
        if conflicts:
            raise ValueError("OmniVoice/VibeVoice xung đột thư viện: " + "; ".join(conflicts) + ". Dùng môi trường clone riêng bằng setup_clone_cpu.bat và CHAY_STUDIO_CLONE.bat.")
        try:
            from omnivoice import OmniVoice, VoiceClonePrompt  # import smoke check before processing a film
        except Exception as exc:
            raise ValueError("OmniVoice chưa import được. Chạy setup_clone_cpu.bat, rồi CHAY_STUDIO_CLONE.bat. " + safe_error(exc)) from exc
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
    is_auto = cfg.model.strip().lower() == "auto"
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
    used_label = "AI tự chọn (mới nhất trước)" if is_auto else cfg.model
    msg = f"{used_label} đã trả đúng JSON trong {time.monotonic() - t:.1f} giây."
    if cfg.enable_vision and getattr(cfg,"offline_pipeline",False):
        from offline736 import installed
        ok = installed(cfg.local_vision_model)
        msg += " Model đọc hình cục bộ đã tải." if ok else " Chưa tải model hình Offline; chạy CAI_OFFLINE_736.bat. Không thử ảnh bằng API."
        if not ok:
            return {"message":msg,"partial":True}
    elif cfg.enable_vision:
        try:
            with TemporaryDirectory() as d:
                frame = Path(d) / "probe_0.0s.jpg"
                Image.new("RGB", (224, 160), "red").save(frame)
                f = _describe_batch_gemini if cfg.provider == "gemini" else _describe_batch_openai
                from studio_quota import ai_call

                vis_target = cfg.vision_model or cfg.model
                vis_auto = vis_target.strip().lower() == "auto"
                desc = ai_call(
                    cfg,
                    "Thử đọc ảnh",
                    lambda: (_describe_batch_gemini if __import__("studio_quota").current_provider(cfg.provider) == "gemini" else _describe_batch_openai)(cfg, [(1, [frame])], "en"),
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
    from media733 import MediaReadError

    if type(e).__name__=='Limit743':return str(e)[:250]
    if isinstance(e,str):
        # Some workbench callers report progress, not an exception.
        return re.sub(r"(?i)(?:https?://|bearer\s+|api[_-]?key[=: ]+|sk-|AIza|AQ\.)\S+", "[đã ẩn]", e)[:950]
    if isinstance(e,KeyError):
        key = str(e.args[0]) if e.args else ""
        key = key if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,34}",key) and not re.search("key|secret|token",key,re.I) else "không rõ"
        import traceback
        tb = traceback.extract_tb(e.__traceback__)
        at = (" · "+Path(tb[-1].filename).name+" dòng "+str(tb[-1].lineno)) if tb else ""
        return f"Thiếu trường {key}{at}. Kiểm tra dữ liệu tập này và chạy lại bước lỗi."
    if isinstance(e, MediaReadError):
        return str(e)[:650]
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
    if type(e).__name__ == "RenderCancelledError":
        return "Tác vụ đã bị dừng giữa chừng (đã giữ nguyên toàn bộ kết quả đã hoàn tất)."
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
        if cfg.billing_mode != "legacy":
            from model_access import discovery
            return discovery(cfg)
        google = cfg.provider == "gemini"
        if google:
            from config import discover_gemini_models, split_api_keys

            ids = set()
            failures = 0
            keys = list(dict.fromkeys(split_api_keys(cfg.api_key)))
            for key in keys:
                try:
                    ids.update(discover_gemini_models(key, base_url=cfg.base_url, refresh=True, strict=True))
                except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
                    failures += 1
            if not ids:
                raise ValueError("Không nạp được model Gemini. Kiểm tra khóa, quyền API hoặc kết nối.")
            filtered = sorted((m for m in ids if studio_gemini_allowed(m, google_only=True)), key=gemini_model_sort_key)
            if not filtered:
                raise ValueError("API không liệt kê Gemini 3.6 trở xuống đang hỗ trợ.")
            items = [["auto", "auto (Tự chọn model khả dụng)"]] + [[x, x] for x in filtered]
            note = f" · {failures} khóa chưa đọc được danh sách" if failures else ""
            return {"items": items, "message": f"Đã nạp {len(filtered)} model · Ưu tiên {filtered[0]} trong Auto{note}."}
        if cfg.provider == "openai":
            from config import discover_openai_models, split_api_keys
            ids, failures = set(), 0
            for key in dict.fromkeys(split_api_keys(cfg.api_key)):
                try:
                    ids.update(discover_openai_models(key, cfg.base_url, refresh=True, strict=True))
                except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
                    failures += 1
            if not ids:
                raise ValueError("Không nạp được model OpenAI. Kiểm tra quyền API hoặc kết nối.")
            filtered = sorted(ids, key=openai_model_sort_key)
            items = [["auto", "auto (Mới nhất trước)"]] + [[x, x] for x in filtered]
            return {"items": items, "message": f"Đã nạp {len(filtered)} model · Auto ưu tiên {filtered[0]} · {failures} khóa chưa nạp được."}
        headers = {"Authorization": "Bearer " + cfg.api_key} if cfg.api_key else {}
        r = requests.get(cfg.base_url.rstrip("/") + "/models", headers=headers, params=None, timeout=(8, 18))
        r.raise_for_status()
        ids = [it["id"] for it in r.json()["data"]]
        items = [[x, x] for x in sorted(set(ids)) if not re.search(GEMINI_EXCLUDE_RE, x.lower()) and studio_gemini_allowed(x)]
    if not items:
        raise ValueError("Không tìm thấy mục phù hợp trong tài khoản.")
    return {"items": items, "message": f"Đã nạp {len(items)} lựa chọn. Chạy thử để kiểm tra khả năng sử dụng."}


def sample(s, folder, ref=None):
    cfg = voice(s, ref)
    require_voice(cfg)
    if cfg.mode == "external":
        raise ValueError("Nghe thử bằng trình phát trong khung bản thu ngoài.")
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
