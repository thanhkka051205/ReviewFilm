"""Reusable configuration presets for Auto Review Studio v7.50."""

import time
from pathlib import Path
from subtitle732 import read_json, atomic_json

PRESET_KEYS = (
    "mode",
    "ratio",
    "framing",
    "look",
    "burn_sub",
    "background",
    "mask",
    "resize",
    "duration",
    "format",
    "transition",
    "writer",
    "translation",
    "gemini_model",
    "model",
    "cloud_sub",
    "engine743",
    "perspective743",
    "pace743",
    "voice_provider",
    "voice_model",
    "voice",
    "ref",
    "reference_text",
    "consent",
    "cit_threads",
    "speed",
    "pause",
    "original",
    "voice_gain",
    "fontsize",
    "color",
    "outline",
    "margin",
    "characters",
    "glossary",
    "focus",
    "subtitle_mode",
    "subtitle_screen_lang",
    "subtitle_ocr",
    "subtitle_region",
    "whisper",
)


def _store_path(root: Path) -> Path:
    return Path(root) / "_presets750.json"


def list_presets(root: Path) -> list:
    data = read_json(_store_path(root), [])
    return data if isinstance(data, list) else []


def save_preset(root: Path, name: str, opts: dict) -> list:
    label = " ".join(str(name or "").split())[:80]
    if not label:
        raise ValueError("Nhập tên mẫu cấu hình trước khi lưu.")
    clean = {k: opts[k] for k in PRESET_KEYS if k in opts}
    items = [p for p in list_presets(root) if isinstance(p, dict) and p.get("name") != label]
    items.insert(0, {"name": label, "saved_at": time.time(), "opts": clean})
    atomic_json(_store_path(root), items[:50])
    return items[:50]


def delete_preset(root: Path, name: str) -> list:
    label = " ".join(str(name or "").split())
    items = [p for p in list_presets(root) if isinstance(p, dict) and p.get("name") != label]
    atomic_json(_store_path(root), items)
    return items
