"""Compatibility for old preferences. Local review endpoints are disabled."""
from __future__ import annotations
from pathlib import Path
import json
import requests
import offline736
from config import check_cancelled, RenderCancelledError


def review(opts):
    return opts.get("mode") == "review"


def enforce(opts):
    # Migrate saved settings, never silently enable cloud consent or paid billing.
    opts.update(allow_ollama_fallback764=False, qc_use_qwen_vl=False)
    if opts.get("translation") == "ollama": opts["translation"] = "gemini"
    if opts.get("writer") == "ollama": opts["writer"] = "gemini"
    if opts.get("rewrite") == "ollama": opts["rewrite"] = "gemini"
    if review(opts):
        opts.update(review_profile="anime_youtube_full", ratio="16:9", draft743=False)
        opts.setdefault("bundle_images768", True)
        if opts.get("engine743") == "classic": opts["engine743"] = "mn"
    return opts


def select(model=None):
    raise ValueError("Local AI disabled in 7.74; use Gemini.")


def ask(*args, **kwargs):
    raise ValueError("Local AI disabled in 7.74; use Gemini.")


def subtitle_check(*args, **kwargs):
    raise ValueError("Use Gemini subtitle review.")


def frame_checks(*args, **kwargs):
    raise ValueError("Use bundled Gemini visual review.")
