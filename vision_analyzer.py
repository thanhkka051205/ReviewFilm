from __future__ import annotations

import base64
import json
import subprocess
import time
from pathlib import Path
from typing import Dict, List

from config import LLMConfig, check_cancelled
from scene_extractor import HighlightClip


def extract_clip_keyframes(
    video_path: Path,
    clip: HighlightClip,
    frames_dir: Path,
) -> List[Path]:
    """Extract 2 representative keyframes (25% and 70%) from a highlight clip."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    dur = clip.end - clip.start
    offsets = [clip.start + dur * 0.25, clip.start + dur * 0.70]
    out_paths: List[Path] = []
    for idx, ts in enumerate(offsets, start=1):
        out_jpg = frames_dir / f"clip_{clip.index:04d}_f{idx}.jpg"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            "scale=640:-1",
            "-q:v",
            "5",
            str(out_jpg),
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode == 0 and out_jpg.exists():
            out_paths.append(out_jpg)
    return out_paths


def _describe_batch_openai(
    llm_cfg: LLMConfig,
    batch: List[tuple[int, List[Path]]],
    language: str,
) -> Dict[int, str]:
    from openai import OpenAI

    client = OpenAI(api_key=llm_cfg.api_key, base_url=llm_cfg.base_url)
    model_name = llm_cfg.vision_model or llm_cfg.model

    content: list[dict] = [
        {
            "type": "text",
            "text": (
                f"You are analyzing keyframes from movie highlight clips. "
                f"For each clip_index below, write a concise 1-sentence visual description in {language} "
                f"focusing on action, character expression, and setting. "
                f"Return strict JSON: {{\"descriptions\": {{\"<clip_index>\": \"...\"}}}}"
            ),
        }
    ]
    for clip_idx, img_paths in batch:
        content.append({"type": "text", "text": f"clip_index: {clip_idx}"})
        for p in img_paths:
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
                }
            )

    resp = client.chat.completions.create(
        model=model_name,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": content}],  # type: ignore[arg-type]
    )
    data = json.loads(resp.choices[0].message.content or "{}")
    raw_desc = data.get("descriptions", {})
    return {int(k): str(v) for k, v in raw_desc.items()}


def _describe_batch_gemini(
    llm_cfg: LLMConfig,
    batch: List[tuple[int, List[Path]]],
    language: str,
) -> Dict[int, str]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=llm_cfg.api_key)
    model_name = llm_cfg.vision_model or llm_cfg.model

    parts: list = [
        (
            f"Analyze keyframes from movie highlight clips. For each clip_index, write a concise "
            f"1-sentence visual description in {language} (actions, expressions, setting). "
            f"Return strict JSON: {{\"descriptions\": {{\"<clip_index>\": \"...\"}}}}"
        )
    ]
    for clip_idx, img_paths in batch:
        parts.append(f"clip_index: {clip_idx}")
        for p in img_paths:
            parts.append(types.Part.from_bytes(data=p.read_bytes(), mime_type="image/jpeg"))

    candidates = [model_name]
    for fb in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-neon", "gemini-4-hydrogen"):
        if fb not in candidates:
            candidates.append(fb)

    resp = None
    last_err = None
    for cand in candidates:
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=cand,
                    contents=parts,
                    config=types.GenerateContentConfig(
                        temperature=0.3,
                        response_mime_type="application/json",
                    ),
                )
                break
            except Exception as exc:
                last_err = exc
                msg = str(exc)
                if "404" in msg or "NOT_FOUND" in msg:
                    break
                if "503" in msg or "429" in msg or "UNAVAILABLE" in msg:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise
        if resp is not None:
            break
    if resp is None:
        raise RuntimeError(f"Vision Gemini 503/429: {last_err}")
    data = json.loads(resp.text or "{}")
    raw_desc = data.get("descriptions", {})
    return {int(k): str(v) for k, v in raw_desc.items()}


def analyze_clips_with_vision(
    video_path: Path,
    clips: List[HighlightClip],
    llm_cfg: LLMConfig,
    frames_dir: Path,
    language: str = "vi",
    batch_size: int = 6, cancel_event: Optional[threading.Event] = None) -> Dict[int, str]:
    """Extract keyframes for each clip and annotate visual content via Vision LLM."""
    if not llm_cfg.enable_vision or not llm_cfg.api_key:
        return {}

    clip_frames: List[tuple[int, List[Path]]] = []
    for c in clips:
        imgs = extract_clip_keyframes(video_path, c, frames_dir)
        if imgs:
            clip_frames.append((c.index, imgs))

    descriptions: Dict[int, str] = {}
    for i in range(0, len(clip_frames), batch_size):
        batch = clip_frames[i : i + batch_size]
        try:
            if llm_cfg.provider == "gemini":
                res = _describe_batch_gemini(llm_cfg, batch, language)
            else:
                res = _describe_batch_openai(llm_cfg, batch, language)
            descriptions.update(res)
        except Exception:
            # Fail gracefully so pipeline still succeeds on dialogue context
            continue
    return descriptions
