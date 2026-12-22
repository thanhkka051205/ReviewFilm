"""CPU-optimized HH3D & Anime scene detection, grouping, and Gemini analysis pipeline.

Stack:
1. PySceneDetect AdaptiveDetector (anti-flash, downscale=2, min_scene_len=40).
   Optional TransNetV2 refinement if `transnetv2_pytorch` is installed.
2. Keyframe extraction (1 representative sharp frame per shot).
3. Lightweight block grouping using `open_clip` (ViT-B-32 on CPU) when installed,
   with automatic fallback to OpenCV HSV histogram cosine similarity.
4. Optional Gemini Flash Vision API call with `.srt` subtitles + character glossary
   to output structured JSON: start, end, characters, action_summary, climax_score.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def parse_srt(srt_path: Path | None) -> list[dict[str, Any]]:
    """Parse a standard .srt file into [{start, end, text}]."""
    if not srt_path or not srt_path.is_file():
        return []
    raw = srt_path.read_text(encoding="utf-8-sig", errors="ignore")
    blocks = re.split(r"\r?\n\s*\r?\n", raw.strip())
    cues: list[dict[str, Any]] = []
    ts_rx = re.compile(
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
    )

    def _to_sec(h: str, m: str, s: str, ms: str) -> float:
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        match = None
        text_idx = 0
        for idx, ln in enumerate(lines):
            match = ts_rx.search(ln)
            if match:
                text_idx = idx + 1
                break
        if not match:
            continue
        g = match.groups()
        start = _to_sec(g[0], g[1], g[2], g[3])
        end = _to_sec(g[4], g[5], g[6], g[7])
        text = " ".join(lines[text_idx:]).strip()
        if text:
            cues.append({"start": round(start, 3), "end": round(end, 3), "text": text})
    return cues


def cues_for_span(cues: list[dict[str, Any]], a: float, b: float) -> str:
    hits = [c["text"] for c in cues if c["start"] < b and c["end"] > a]
    return " ".join(hits).strip()


def detect_shots_pyscenedetect(
    video_path: Path,
    *,
    adaptive_threshold: float = 3.0,
    min_scene_len: int = 40,
    downscale: int = 2,
    window_width: int = 2,
) -> tuple[list[tuple[float, float]], str]:
    """Detect shot boundaries using PySceneDetect AdaptiveDetector on CPU."""
    try:
        from scenedetect import SceneManager, open_video  # type: ignore

        try:
            from scenedetect.detectors import AdaptiveDetector  # type: ignore

            detector = AdaptiveDetector(
                adaptive_threshold=adaptive_threshold,
                min_scene_len=min_scene_len,
                window_width=window_width,
            )
            method = "pyscenedetect_adaptive"
        except Exception:
            from scenedetect.detectors import ContentDetector  # type: ignore

            detector = ContentDetector(threshold=27.0, min_scene_len=min_scene_len)
            method = "pyscenedetect_content"

        video = open_video(str(video_path))
        sm = SceneManager()
        sm.downscale = max(1, int(downscale))
        sm.auto_downscale = False
        sm.add_detector(detector)
        sm.detect_scenes(video)
        raw_scenes = sm.get_scene_list()
        shots = [
            (round(s.get_seconds(), 3), round(e.get_seconds(), 3))
            for s, e in raw_scenes
            if e.get_seconds() - s.get_seconds() >= 0.25
        ]
        if shots:
            return shots, method
    except Exception as exc:
        print(f"[SceneCPU] PySceneDetect unavailable/failed ({exc}); falling back to FFmpeg.", flush=True)

    # FFmpeg scene filter fallback
    proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(video_path),
            "-vf",
            "select='gt(scene,0.32)',showinfo",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    cuts = [0.0] + [float(m.group(1)) for m in re.finditer(r"pts_time:([\d.]+)", proc.stderr or "")]
    dur = probe_duration(video_path)
    if dur > cuts[-1] + 0.25:
        cuts.append(dur)
    shots = [(round(a, 3), round(b, 3)) for a, b in zip(cuts, cuts[1:]) if b - a >= 0.25]
    return shots, "ffmpeg_scene"


def refine_with_transnet(
    video_path: Path,
    shots: list[tuple[float, float]],
    *,
    min_scene_sec: float = 1.5,
) -> tuple[list[tuple[float, float]], bool]:
    """Optional dissolve/fade refinement using transnetv2_pytorch if installed."""
    try:
        from transnetv2_pytorch import TransNetV2  # type: ignore
    except Exception:
        print("[SceneCPU] transnetv2_pytorch not installed; keeping PySceneDetect boundaries.", flush=True)
        return shots, False

    try:
        model = TransNetV2(device="cpu")
        _, single_frame_predictions, _ = model.predict_video(str(video_path))
        scenes_np = model.predictions_to_scenes(single_frame_predictions)
        fps = probe_fps(video_path) or 25.0
        refined: list[tuple[float, float]] = []
        for s_frame, e_frame in scenes_np:
            a, b = round(float(s_frame) / fps, 3), round(float(e_frame) / fps, 3)
            if b - a >= min_scene_sec:
                refined.append((a, b))
        if refined:
            print(f"[SceneCPU] TransNetV2 refined to {len(refined)} shots.", flush=True)
            return refined, True
    except Exception as exc:
        print(f"[SceneCPU] TransNetV2 failed ({exc}); keeping PySceneDetect boundaries.", flush=True)
    return shots, False


def probe_duration(video_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    try:
        return max(0.0, float((proc.stdout or "").strip()))
    except ValueError:
        return 0.0


def probe_fps(video_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=r_frame_rate",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    txt = (proc.stdout or "").strip()
    if "/" in txt:
        num, den = txt.split("/", 1)
        try:
            return float(num) / max(1.0, float(den))
        except ValueError:
            return 25.0
    try:
        return float(txt)
    except ValueError:
        return 25.0


def extract_keyframes(
    video_path: Path,
    shots: list[tuple[float, float]],
    keyframe_dir: Path,
) -> list[Path]:
    """Extract 1 sharp representative keyframe per shot (checking 3 offsets)."""
    keyframe_dir.mkdir(parents=True, exist_ok=True)
    out_paths: list[Path] = []
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        cap = cv2.VideoCapture(str(video_path))
        try:
            for idx, (a, b) in enumerate(shots, 1):
                best_frame = None
                best_score = -1.0
                for frac in (0.35, 0.5, 0.65):
                    t_sec = a + (b - a) * frac
                    cap.set(cv2.CAP_PROP_POS_MSEC, t_sec * 1000.0)
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        continue
                    gray = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
                    if float(np.mean(gray < 14)) > 0.96:
                        continue
                    score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                    if score > best_score:
                        best_score = score
                        best_frame = frame
                kp = keyframe_dir / f"shot_{idx:04d}.jpg"
                if best_frame is not None:
                    h, w = best_frame.shape[:2]
                    if w > 960:
                        scale = 960.0 / w
                        best_frame = cv2.resize(best_frame, (960, int(h * scale)))
                    cv2.imwrite(str(kp), best_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
                out_paths.append(kp)
        finally:
            cap.release()
        return out_paths
    except Exception:
        # FFmpeg single-frame fallback
        for idx, (a, b) in enumerate(shots, 1):
            t_mid = (a + b) / 2.0
            kp = keyframe_dir / f"shot_{idx:04d}.jpg"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    f"{t_mid:.3f}",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "4",
                    str(kp),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            out_paths.append(kp)
        return out_paths


def compute_embeddings(
    keyframe_paths: list[Path],
    *,
    prefer_clip: bool = True,
) -> tuple[list[list[float]], str]:
    """Compute normalized embeddings via OpenCLIP ViT-B-32 (CPU) or HSV histogram fallback."""
    if prefer_clip:
        try:
            import open_clip  # type: ignore
            import torch  # type: ignore
            from PIL import Image  # type: ignore

            model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k"
            )
            model.eval()
            vecs: list[list[float]] = []
            with torch.no_grad():
                for kp in keyframe_paths:
                    if not kp.is_file():
                        vecs.append([])
                        continue
                    img = preprocess(Image.open(kp).convert("RGB")).unsqueeze(0)
                    feat = model.encode_image(img)
                    feat = feat / feat.norm(dim=-1, keepdim=True)
                    vecs.append(feat[0].cpu().numpy().tolist())
            return vecs, "open_clip_vit_b32"
        except Exception as exc:
            print(f"[SceneCPU] open_clip not available ({exc}); falling back to HSV histogram.", flush=True)

    # Lightweight CPU fallback: normalized HSV color histogram
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    vecs = []
    for kp in keyframe_paths:
        if not kp.is_file():
            vecs.append([])
            continue
        img = cv2.imread(str(kp))
        if img is None:
            vecs.append([])
            continue
        hsv = cv2.cvtColor(cv2.resize(img, (160, 90)), cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256]).flatten()
        norm = float(np.linalg.norm(hist))
        vecs.append((hist / max(norm, 1e-8)).tolist())
    return vecs, "hsv_histogram"


def cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return dot / (na * nb)


def group_shots_into_blocks(
    shots: list[tuple[float, float]],
    keyframes: list[Path],
    embeddings: list[list[float]],
    cues: list[dict[str, Any]],
    *,
    min_block_sec: float = 6.0,
    max_block_sec: float = 8.0,
    sim_threshold: float = 0.72,
) -> list[dict[str, Any]]:
    """Group consecutive similar shots into blocks respecting [min_block_sec, max_block_sec]."""
    if not shots:
        return []
    blocks: list[dict[str, Any]] = []
    cur_a, cur_b = shots[0]
    cur_shots = [1]
    cur_kf = str(keyframes[0]) if keyframes else ""
    cur_emb = embeddings[0] if embeddings else []
    sims: list[float] = []

    def _flush() -> None:
        a, b = round(cur_a, 3), round(cur_b, 3)
        dur = round(b - a, 3)
        if dur > max_block_sec:
            n_parts = max(2, math.ceil(dur / max_block_sec))
            step = dur / n_parts
            for part_idx in range(n_parts):
                t = a + part_idx * step
                end_t = b if part_idx == n_parts - 1 else (a + (part_idx + 1) * step)
                blocks.append(
                    {
                        "block_id": len(blocks) + 1,
                        "start": round(t, 3),
                        "end": round(end_t, 3),
                        "duration": round(end_t - t, 3),
                        "shot_ids": cur_shots,
                        "keyframe": cur_kf,
                        "avg_similarity": round(sum(sims) / len(sims), 3) if sims else 1.0,
                        "srt_text": cues_for_span(cues, t, end_t),
                    }
                )
        else:
            blocks.append(
                {
                    "block_id": len(blocks) + 1,
                    "start": a,
                    "end": b,
                    "duration": dur,
                    "shot_ids": cur_shots,
                    "keyframe": cur_kf,
                    "avg_similarity": round(sum(sims) / len(sims), 3) if sims else 1.0,
                    "srt_text": cues_for_span(cues, a, b),
                }
            )

    for idx in range(1, len(shots)):
        a, b = shots[idx]
        emb = embeddings[idx] if idx < len(embeddings) else []
        sim = cosine_sim(cur_emb, emb)
        cur_dur = cur_b - cur_a
        next_dur = b - cur_a
        can_merge = (next_dur <= max_block_sec) and (cur_dur < min_block_sec or sim >= sim_threshold)
        if can_merge:
            cur_b = b
            cur_shots.append(idx + 1)
            sims.append(sim)
        else:
            _flush()
            cur_a, cur_b = a, b
            cur_shots = [idx + 1]
            cur_kf = str(keyframes[idx]) if idx < len(keyframes) else ""
            cur_emb = emb
            sims = []
    _flush()
    return blocks


def analyze_block_with_gemini(
    block: dict[str, Any],
    *,
    api_key: str,
    model: str = "gemini-2.5-flash",
    glossary_text: str = "",
) -> dict[str, Any]:
    """Call Gemini Vision REST API on 1 block's keyframe + subtitle text."""
    parts: list[dict[str, Any]] = []
    prompt = (
        "Bạn là biên tập viên review anime/HH3D tiếng Việt. "
        "Phân tích ảnh keyframe và lời thoại sau để trả về JSON thuần gồm: "
        '{"characters": ["..."], "action_summary": "1-2 câu ngắn gọn", "climax_score": 1-5}.\n'
    )
    if glossary_text:
        prompt += f"Từ điển nhân vật/cảnh giới bắt buộc:\n{glossary_text}\n"
    prompt += (
        f"Thời gian: {block['start']}s -> {block['end']}s ({block['duration']}s)\n"
        f"Phụ đề: {block.get('srt_text', '') or '(không có phụ đề)'}"
    )
    parts.append({"text": prompt})
    kf = Path(block.get("keyframe", ""))
    if kf.is_file():
        b64 = base64.b64encode(kf.read_bytes()).decode("ascii")
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError) as exc:
        return {"error": str(exc), "characters": [], "action_summary": "", "climax_score": 0}


def save_shots_csv(shots: list[tuple[float, float]], keyframes: list[Path], csv_path: Path) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["shot_id", "start", "end", "duration", "keyframe"])
        for idx, (a, b) in enumerate(shots, 1):
            kf = str(keyframes[idx - 1]) if idx - 1 < len(keyframes) else ""
            writer.writerow([idx, a, b, round(b - a, 3), kf])


def run_pipeline(
    video_path: Path,
    out_dir: Path,
    *,
    srt_path: Path | None = None,
    glossary_path: Path | None = None,
    adaptive_threshold: float = 3.0,
    min_scene_len: int = 40,
    downscale: int = 2,
    min_block_sec: float = 6.0,
    max_block_sec: float = 8.0,
    use_transnet: bool = False,
    use_clip: bool = True,
    gemini_key: str = "",
    gemini_model: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    kf_dir = out_dir / "keyframes"

    print(f"[SceneCPU] 1/4 Detecting shots on {video_path.name} (downscale={downscale}, min_scene_len={min_scene_len})...", flush=True)
    shots, detect_method = detect_shots_pyscenedetect(
        video_path,
        adaptive_threshold=adaptive_threshold,
        min_scene_len=min_scene_len,
        downscale=downscale,
    )
    transnet_used = False
    if use_transnet:
        shots, transnet_used = refine_with_transnet(video_path, shots)

    print(f"[SceneCPU] Found {len(shots)} shots via {detect_method}. Extracting keyframes...", flush=True)
    keyframes = extract_keyframes(video_path, shots, kf_dir)
    save_shots_csv(shots, keyframes, out_dir / "shots.csv")

    print("[SceneCPU] 2/4 Computing embeddings & grouping blocks...", flush=True)
    embeddings, embed_method = compute_embeddings(keyframes, prefer_clip=use_clip)
    sim_thr = 0.72 if embed_method.startswith("open_clip") else 0.68
    cues = parse_srt(srt_path)
    blocks = group_shots_into_blocks(
        shots,
        keyframes,
        embeddings,
        cues,
        min_block_sec=min_block_sec,
        max_block_sec=max_block_sec,
        sim_threshold=sim_thr,
    )

    if gemini_key:
        print(f"[SceneCPU] 3/4 Analyzing {len(blocks)} blocks via Gemini ({gemini_model})...", flush=True)
        glossary_text = glossary_path.read_text(encoding="utf-8-sig") if glossary_path and glossary_path.is_file() else ""
        for blk in blocks:
            blk["analysis"] = analyze_block_with_gemini(
                blk, api_key=gemini_key, model=gemini_model, glossary_text=glossary_text
            )
    else:
        print("[SceneCPU] 3/4 Skipping Gemini call (no --gemini-key / GEMINI_API_KEY).", flush=True)

    result = {
        "video": str(video_path),
        "detect_method": detect_method,
        "transnet_refined": transnet_used,
        "embed_method": embed_method,
        "min_block_sec": min_block_sec,
        "max_block_sec": max_block_sec,
        "shot_count": len(shots),
        "block_count": len(blocks),
        "blocks": blocks,
    }
    json_path = out_dir / "blocks.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SceneCPU] 4/4 Done -> {json_path} ({len(blocks)} blocks).", flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="CPU HH3D/Anime scene detection & block grouping")
    parser.add_argument("video", type=Path, help="Input .mp4 video file")
    parser.add_argument("--out", type=Path, default=Path("scene_cpu_out"), help="Output directory")
    parser.add_argument("--srt", type=Path, default=None, help="Optional .srt subtitle file")
    parser.add_argument("--glossary", type=Path, default=None, help="Optional character glossary file")
    parser.add_argument("--threshold", type=float, default=3.0, help="AdaptiveDetector threshold (default 3.0)")
    parser.add_argument("--min-scene-len", type=int, default=40, help="Min shot length in frames (default 40)")
    parser.add_argument("--downscale", type=int, default=2, help="PySceneDetect downscale factor (default 2)")
    parser.add_argument("--min-block-sec", type=float, default=6.0, help="Min grouped block seconds (default 6.0)")
    parser.add_argument("--max-block-sec", type=float, default=8.0, help="Max grouped block seconds (default 8.0)")
    parser.add_argument("--use-transnet", action="store_true", help="Refine boundaries with TransNetV2 if installed")
    parser.add_argument("--no-clip", action="store_true", help="Skip open_clip and use fast HSV histogram")
    parser.add_argument("--gemini-key", type=str, default=os.environ.get("GEMINI_API_KEY", ""), help="Gemini API key")
    parser.add_argument("--gemini-model", type=str, default="gemini-2.5-flash", help="Gemini model name")
    args = parser.parse_args()

    if not args.video.is_file():
        print(f"Video not found: {args.video}", file=sys.stderr)
        return 1
    run_pipeline(
        args.video,
        args.out,
        srt_path=args.srt,
        glossary_path=args.glossary,
        adaptive_threshold=args.threshold,
        min_scene_len=args.min_scene_len,
        downscale=args.downscale,
        min_block_sec=args.min_block_sec,
        max_block_sec=args.max_block_sec,
        use_transnet=args.use_transnet,
        use_clip=not args.no_clip,
        gemini_key=args.gemini_key,
        gemini_model=args.gemini_model,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
