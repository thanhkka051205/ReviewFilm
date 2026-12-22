from __future__ import annotations

import json
import math
import re
import subprocess
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image

from config import ClipRuleConfig, check_cancelled, run_cancellable_subprocess


@dataclass
class HighlightClip:
    index: int
    start: float
    end: float
    score: float
    reason: str = "highlight"

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 3)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["duration"] = self.duration
        return d


def get_video_duration(video_path: Path) -> float:
    """Return total video duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
    data = json.loads(res.stdout)
    return float(data["format"]["duration"])


def get_video_codec(video_path: Path) -> str:
    """Return primary video stream codec_name (e.g. h264, hevc, av1, vp9)."""
    try:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "json",
            str(video_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            streams = json.loads(res.stdout).get("streams", [])
            if streams:
                return str(streams[0].get("codec_name", "")).lower()
    except Exception:
        pass
    return ""


def _pick_h264_encoder() -> List[str]:
    """Prefer hardware H.264 encoder (NVENC/QSV/AMF) when available, else fast CPU libx264."""
    try:
        res = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=5)
        txt = res.stdout or ""
        if "h264_nvenc" in txt:
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22"]
        if "h264_qsv" in txt:
            return ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "22"]
        if "h264_amf" in txt:
            return ["-c:v", "h264_amf", "-quality", "speed"]
    except Exception:
        pass
    return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20"]


def ensure_h264_working_copy(
    video_path: Path,
    work_dir: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """
    v0.3.9: If source video uses AV1/VP9 (very slow random seek in FFmpeg),
    transcode a fast H.264 working copy once so scene detection, preview, and cutting run smoothly.
    """
    codec = get_video_codec(video_path)
    if codec not in {"av1", "vp9", "vp8"}:
        return video_path

    work_dir.mkdir(parents=True, exist_ok=True)
    proxy_path = work_dir / f"{video_path.stem}_{video_path.stat().st_mtime_ns}_h264_work.mp4"
    if proxy_path.exists() and proxy_path.stat().st_size > 1024 * 100:
        return proxy_path

    enc_args = _pick_h264_encoder()
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        *enc_args,
        "-g",
        "30",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        str(proxy_path),
    ]
    try:
        run_cancellable_subprocess(cmd, cancel_event=cancel_event)
        if proxy_path.exists() and proxy_path.stat().st_size > 0:
            return proxy_path
    except subprocess.CalledProcessError:
        proxy_path.unlink(missing_ok=True)
        fallback = (
            cmd[: cmd.index("-c:v")]
            + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]
            + cmd[cmd.index("-g") :]
        )
        run_cancellable_subprocess(fallback, cancel_event=cancel_event)
        return proxy_path
    except Exception:
        proxy_path.unlink(missing_ok=True)
        raise
    return video_path


def detect_hardsub_region(
    video_path: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[float, float]:
    """Crop only repeated rows of short, contrasting glyphs near a frame boundary."""
    from io import BytesIO

    dur = get_video_duration(video_path)
    detections = [[], []]
    for frac in (0.06, 0.17, 0.28, 0.39, 0.51, 0.63, 0.74, 0.86, 0.94):
        check_cancelled(cancel_event)
        try:
            result = run_cancellable_subprocess(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    f"{dur * frac:.3f}",
                    "-threads",
                    "2",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=640:-2",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "-",
                ],
                cancel_event=cancel_event,
                timeout=15,
            )
            arr = np.asarray(Image.open(BytesIO(result.stdout)).convert("L"), dtype=np.int16)
        except (ValueError, OSError, subprocess.SubprocessError):
            continue
        h, w = arr.shape
        band = arr[:, w // 8 : 7 * w // 8]
        # Glyphs have many nearby light/dark transitions. A white wall has almost none.
        edges = np.abs(band[:, 2:] - band[:, :-2]) > 85
        hits = (edges.sum(axis=1) >= 12) & (band.max(axis=1) > 170)
        for i, portion in enumerate([hits[::-1][: int(0.29 * h)], hits[: int(0.18 * h)]]):
            rows = np.flatnonzero(portion)
            if len(rows) < 3 or len(rows) > h * 0.14:
                continue
            groups = np.split(rows, np.where(np.diff(rows) > 3)[0] + 1)
            for group in groups:
                if 3 <= len(group) <= 0.085 * h:
                    detections[i].append((frac, float(group[-1]) / h))

    def repeated(points, cap, min_frames=3):
        values = [v for _, v in points if len({f for f, x in points if abs(x - v) < 0.022}) >= min_frames]
        return min(cap, round(float(np.percentile(values, 85)) + 0.024, 2)) if values else 0.0

    return repeated(detections[0], 0.30, min_frames=2), repeated(detections[1], 0.20, min_frames=3)


def resolve_auto_crop(cfg, cancel_event=None):
    """Remember a per-source probe. Non-zero sliders are explicit manual overrides."""
    video = cfg.video
    if cfg.edit_profile == "lucia_story_v1":
        from content_frame import resolve_content_rect
        resolve_content_rect(cfg, cancel_event)
        return
    if not (video.crop_remove_hardsub and video.auto_detect_sub_region):
        return
    if video.crop_bottom_pct or video.crop_top_pct:
        return
    path = cfg.output_dir / "crop.json"
    stat = cfg.input_video.stat()
    stamp = [str(cfg.input_video.resolve()), stat.st_size, stat.st_mtime_ns]
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if cached["source"] == stamp:
            video.crop_bottom_pct, video.crop_top_pct = cached["crop"]
            return
    except (OSError, ValueError, KeyError):
        pass
    crop = detect_hardsub_region(cfg.input_video, cancel_event)
    video.crop_bottom_pct, video.crop_top_pct = crop
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"source": stamp, "crop": crop}), encoding="utf-8")


def check_media_health(video_path: Path) -> Optional[str]:
    """Check if audio stream is missing or significantly shorter than video stream."""
    try:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,duration",
            "-of",
            "json",
            str(video_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            return None
        streams = json.loads(res.stdout).get("streams", [])
        v_durs = [float(s["duration"]) for s in streams if s.get("codec_type") == "video" and s.get("duration")]
        a_durs = [float(s["duration"]) for s in streams if s.get("codec_type") == "audio" and s.get("duration")]
        if not v_durs:
            return None
        v_dur = max(v_durs)
        if not a_durs:
            return f"File phim không có track âm thanh (hình {v_dur:.0f}s)."
        a_dur = max(a_durs)
        if v_dur > 30 and a_dur < v_dur * 0.80 and (v_dur - a_dur) > 15:
            return f"Cảnh báo file phim có thể bị lỗi: phần tiếng ({a_dur:.0f}s) ngắn hơn phần hình ({v_dur:.0f}s) rất nhiều!"
    except Exception:
        return None
    return None


def parse_exclude_ranges(raw: str, total_dur: float, edge_pad_sec: float = 0.5) -> List[tuple[float, float]]:
    """Parse manual ad/intro skip ranges like '0-15, 1140-1200' or '0:00-0:15' with clean edge padding."""
    out: List[tuple[float, float]] = []
    if not raw or not raw.strip():
        return out

    def _to_sec(tok: str) -> float:
        tok = tok.strip()
        if ":" in tok:
            parts = [float(x) for x in tok.split(":")]
            if len(parts) == 2:
                return parts[0] * 60 + parts[1]
            if len(parts) == 3:
                return parts[0] * 3600 + parts[1] * 60 + parts[2]
        return float(tok)

    for item in raw.split(","):
        if "-" not in item:
            continue
        a, b = item.split("-", 1)
        try:
            s, e = _to_sec(a), _to_sec(b)
            if e > s >= 0:
                out.append((max(0.0, s - edge_pad_sec), min(total_dur, e + edge_pad_sec)))
        except ValueError:
            continue
    return out


def detect_scene_changes(
    video_path: Path,
    threshold: float = 0.32,
    cancel_event: Optional[threading.Event] = None,
    *, force_ffmpeg: bool = False, content_rect=None, sample_fps=6,
) -> List[float]:
    """Use PySceneDetect (movie-narrator architecture) when available, else FFmpeg scene filter."""
    try:
        from scenedetect import ContentDetector, detect as pyscene_detect  # type: ignore
        if not force_ffmpeg and (cancel_event is None or not cancel_event.is_set()):
            scenes = pyscene_detect(str(video_path), ContentDetector(threshold=27.0))
            if scenes:
                cuts = sorted({round(float(s[0].get_seconds()), 3) for s in scenes if float(s[0].get_seconds()) > 0.05})
                if cuts:
                    return cuts
    except Exception:
        pass
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(video_path),
        "-an",
        "-vf",
        (f"crop={':'.join(map(str, content_rect))}," if content_rect else "")
        + f"fps={sample_fps},scale=256:-2,select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    from cpu738 import enabled, inference_threads
    if enabled():cmd[2:2]=["-err_detect","ignore_err","-threads",str(inference_threads()),"-filter_threads","1"]
    res = run_cancellable_subprocess(cmd, cancel_event=cancel_event)
    stderr_txt = (
        res.stderr.decode("utf-8", errors="ignore")
        if isinstance(res.stderr, (bytes, bytearray))
        else str(res.stderr or "")
    )
    timestamps: List[float] = []
    pattern = re.compile(r"pts_time:(\d+(?:\.\d+)?)")
    for line in stderr_txt.splitlines():
        if "showinfo" in line:
            m = pattern.search(line)
            if m:
                timestamps.append(float(m.group(1)))
    return sorted(set(timestamps))


def compute_audio_rms_profile(
    video_path: Path,
    window_sec: float = 2.0,
    sample_rate: int = 8000,
    cancel_event: Optional[threading.Event] = None,
) -> np.ndarray:
    """Stream mono PCM from FFmpeg and compute RMS energy per window."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "s16le",
        "pipe:1",
    ]
    res = run_cancellable_subprocess(cmd, cancel_event=cancel_event)
    if res.returncode != 0:
        raise RuntimeError("FFmpeg audio RMS failed")
    samples = np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    if len(samples) == 0:
        return np.zeros(1, dtype=np.float32)

    win_samples = int(window_sec * sample_rate)
    n_windows = math.ceil(len(samples) / win_samples)
    samples = np.pad(samples, (0, n_windows * win_samples - len(samples)))
    trimmed = samples[: n_windows * win_samples].reshape(n_windows, win_samples)
    rms = np.sqrt(np.mean(trimmed**2, axis=1))
    max_rms = float(np.max(rms)) if np.max(rms) > 0 else 1.0
    return rms / max_rms


def compute_auto_target_duration(
    video_duration: float,
    coverage_pct: int = 60,
    max_cap_sec: Optional[float] = None,
) -> int:
    """Soft script budget respecting coverage_pct (default ~50% for <=25m, scaled down gently for very long films)."""
    if video_duration <= 0 or not math.isfinite(video_duration):
        raise ValueError("Không đọc được độ dài phim.")
    ratio = max(0.30, min(0.75, float(coverage_pct or 50) / 100.0))
    first = min(video_duration, 1500)
    seconds = first * ratio + (video_duration - first) * max(0.28, ratio * 0.72)
    if max_cap_sec is not None:
        seconds = min(seconds, max_cap_sec)
    return max(1, round(seconds))


def validate_clip_rules(
    clips: List[HighlightClip],
    max_clip_sec: float = 14.0,
    min_gap_sec: float = 8.0,
) -> None:
    """Verify the configured clip length and gap."""
    ordered = sorted(clips, key=lambda c: c.start)
    for i, clip in enumerate(ordered):
        dur = clip.end - clip.start
        if dur <= 0:
            raise ValueError(f"Clip {clip.index} has non-positive duration: {dur:.3f}s")
        if dur > max_clip_sec + 1e-3:
            raise ValueError(f"Rule violation: Clip {clip.index} duration {dur:.2f}s > {max_clip_sec}s")
        if i > 0:
            prev = ordered[i - 1]
            gap = clip.start - prev.end
            if gap < min_gap_sec - 1e-3:
                raise ValueError(
                    f"Rule violation: Gap between clip {prev.index} ({prev.end:.2f}s) "
                    f"and clip {clip.index} ({clip.start:.2f}s) is {gap:.2f}s < {min_gap_sec}s"
                )


def detect_black_intervals(
    video_path: Path,
    cancel_event: Optional[threading.Event] = None,
    min_dur: float = 0.35,
) -> List[tuple[float, float]]:
    """Detect black/fade-to-black intervals so highlight selection avoids blank frames."""
    try:
        res = run_cancellable_subprocess(
            [
                "ffmpeg",
                "-hide_banner",
                "-i",
                str(video_path),
                "-an",
                "-vf",
                f"fps=4,scale=160:-2,blackdetect=d={min_dur:.2f}:pix_th=0.12",
                "-f",
                "null",
                "-",
            ],
            cancel_event=cancel_event,
            timeout=45,
        )
        stderr_txt = (
            res.stderr.decode("utf-8", errors="ignore")
            if isinstance(res.stderr, (bytes, bytearray))
            else str(res.stderr or "")
        )
        out: List[tuple[float, float]] = []
        for m in re.finditer(r"black_start:(\d+(?:\.\d+)?)\s+black_end:(\d+(?:\.\d+)?)", stderr_txt):
            s, e = float(m.group(1)), float(m.group(2))
            if e > s:
                out.append((s, e))
        return out
    except Exception:
        return []


def select_compliant_highlights(
    video_duration: float,
    target_total_sec: float,
    scene_cuts: List[float],
    audio_rms: Optional[np.ndarray],
    rules: ClipRuleConfig,
    audio_window_sec: float = 2.0,
    ad_skip_mode: str = "off",
    ad_skip_ranges: str = "",
    ad_skip_action: str = "cut",
    bad_intervals: Optional[List[tuple[float, float]]] = None,
) -> List[HighlightClip]:
    """
    Select highlight clips across the movie timeline such that:
    - Every clip has duration in [min_clip_sec, max_clip_sec] (<= 14.0s)
    - Every adjacent pair in source timeline has gap >= min_gap_sec (>= 8.0s)
    - Total selected clip duration covers target_total_sec (or maximum feasible)
    """
    max_clip = min(rules.max_clip_sec, 14.0)
    min_clip = min(rules.min_clip_sec, max_clip)
    min_gap = max(rules.min_gap_sec, 8.0)

    # Pre-compute ad/intro skip zones once (if action == 'cut')
    skip_zones: List[tuple[float, float]] = []
    if ad_skip_action == "cut":
        if ad_skip_mode == "manual" and ad_skip_ranges:
            skip_zones = parse_exclude_ranges(ad_skip_ranges, video_duration, edge_pad_sec=0.5)
        # Auto boundaries are resolved from visible and spoken evidence during scripting.
    # Build candidate segments around scene cuts or regular grid
    candidates: List[tuple[float, float, float, str]] = []
    step = (max_clip + min_gap) / max(2, math.ceil((max_clip + min_gap) / max_clip))
    t = 0.0
    cut_set = np.array(scene_cuts, dtype=np.float32) if scene_cuts else np.array([])
    skipped_ad_candidates = 0

    while t + min_clip <= video_duration:
        # Snap end to a nearby scene cut if within [min_clip, max_clip], else cap at max_clip
        end = min(t + max_clip, video_duration)
        if len(cut_set) > 0:
            in_range = cut_set[(cut_set >= t + min_clip) & (cut_set <= t + max_clip)]
            if len(in_range) > 0:
                end = float(in_range[-1])

        dur = end - t
        if dur > max_clip:
            end = t + max_clip
            dur = max_clip

        if dur >= min_clip:
            # Skip ad / intro-outro bumper ranges cleanly without stalling loop
            if skip_zones and any(not (end <= zs or t >= ze) for zs, ze in skip_zones):
                skipped_ad_candidates += 1
                t += step
                continue

            # Score by audio mean+peak energy + scene cut density + climax/hook arc boost
            audio_score = 0.5
            peak_score = 0.5
            if audio_rms is not None and len(audio_rms) > 0:
                i0 = max(0, int(t / audio_window_sec))
                i1 = min(len(audio_rms), max(i0 + 1, int(end / audio_window_sec)))
                win_rms = audio_rms[i0:i1]
                if win_rms.size:
                    audio_score = float(np.mean(win_rms))
                    peak_score = float(np.max(win_rms))

            cut_density = 0.0
            if len(cut_set) > 0:
                cuts_in_win = np.sum((cut_set >= t) & (cut_set <= end))
                cut_density = min(1.0, float(cuts_in_win) / 4.0)

            pos_ratio = (t / video_duration) if video_duration > 0 else 0.5
            arc_boost = 0.18 if (0.65 <= pos_ratio <= 0.92) else (0.12 if pos_ratio <= 0.10 else 0.0)

            score = round(0.45 * audio_score + 0.25 * peak_score + 0.30 * cut_density + arc_boost, 4)
            if 0.65 <= pos_ratio <= 0.92 and (peak_score >= 0.6 or cut_density >= 0.5):
                reason = "climax_peak"
            elif audio_score >= 0.55 or peak_score >= 0.72:
                reason = "high_action_audio"
            else:
                reason = "scene_progression"
            if bad_intervals and any(max(t, bs) < min(end, be) for bs, be in bad_intervals):
                score = round(max(0.01, score - 0.45), 4)
            candidates.append((t, end, score, reason))

        t += step

    if ad_skip_mode != "off":
        print(
            f"[AdSkip] Mode={ad_skip_mode} ({ad_skip_action}) | Vùng loại trừ={len(skip_zones)} | Đã bỏ qua {skipped_ad_candidates} đoạn ứng viên."
        )

    # Stratified selection across timeline buckets so review spans whole film
    n_buckets = max(6, math.ceil(target_total_sec / max_clip))
    bucket_len = video_duration / n_buckets if video_duration > 0 else 1.0
    buckets: List[List[tuple[float, float, float, str]]] = [[] for _ in range(n_buckets)]
    for cand in candidates:
        b_idx = min(n_buckets - 1, int(cand[0] / bucket_len))
        buckets[b_idx].append(cand)

    # Sort each bucket by score descending
    for b in buckets:
        b.sort(key=lambda x: x[2], reverse=True)

    selected_raw: List[tuple[float, float, float, str]] = []
    total_dur = 0.0

    def conflicts_with_selected(s: float, e: float) -> bool:
        for ss, ee, _, _ in selected_raw:
            if not (e + min_gap <= ss + 1e-6 or s + 1e-6 >= ee + min_gap):
                return True
        return False

    # Round-robin across buckets first for even story coverage
    round_idx = 0
    while total_dur < target_total_sec:
        added_any = False
        for b in buckets:
            if round_idx < len(b):
                cand = b[round_idx]
                if not conflicts_with_selected(cand[0], cand[1]):
                    selected_raw.append(cand)
                    total_dur += cand[1] - cand[0]
                    added_any = True
                    if total_dur >= target_total_sec:
                        break
        if not added_any:
            if all(round_idx >= len(b) for b in buckets):
                break
        round_idx += 1

    # Sort chronologically and assign indices
    selected_raw.sort(key=lambda x: x[0])
    clips = [
        HighlightClip(
            index=i + 1,
            start=round(s, 3),
            end=round(min(e, s + max_clip), 3),
            score=sc,
            reason=rs,
        )
        for i, (s, e, sc, rs) in enumerate(selected_raw)
    ]

    validate_clip_rules(clips, max_clip_sec=max_clip, min_gap_sec=min_gap)
    return clips


def extract_highlights(
    video_path: Path,
    target_duration_sec: float,
    rules: ClipRuleConfig,
    ad_skip_mode: str = "off",
    ad_skip_ranges: str = "",
    ad_skip_action: str = "cut",
    cancel_event: Optional[threading.Event] = None,
) -> List[HighlightClip]:
    """Analyze video and return compliant highlight clips."""
    duration = get_video_duration(video_path)
    scene_cuts = detect_scene_changes(video_path, threshold=rules.scene_threshold, cancel_event=cancel_event)
    try:
        audio_rms = compute_audio_rms_profile(video_path, cancel_event=cancel_event)
    except subprocess.CalledProcessError as exc:
        error = (exc.stderr or b"").decode("utf-8", errors="replace").lower()
        if "does not contain any stream" not in error and "matches no streams" not in error:
            raise
        audio_rms = None
    bad_intervals = detect_black_intervals(video_path, cancel_event=cancel_event)
    if duration > 30.0:
        bad_intervals = [(0.0, 1.2), *bad_intervals]
    return select_compliant_highlights(
        video_duration=duration,
        target_total_sec=target_duration_sec * 1.35,
        scene_cuts=scene_cuts,
        audio_rms=audio_rms,
        rules=rules,
        ad_skip_mode=ad_skip_mode,
        ad_skip_ranges=ad_skip_ranges,
        ad_skip_action=ad_skip_action,
        bad_intervals=bad_intervals,
    )


def story_windows(path, rules, mode, ranges, cancel_event=None, *, reference_genre=None, content_rect=None, shot_boundaries=None):
    """Cover the source in order. These are evidence windows, not final clips."""
    length = get_video_duration(path)
    if length < 0.5:
        raise ValueError("Phim quá ngắn để căn lời dẫn.")
    excluded = parse_exclude_ranges(ranges, length, 0.5) if mode == "manual" else []
    bounds = []
    cursor = 0.0
    for a, b in sorted(excluded):
        if a > cursor:
            bounds.append((cursor, a))
        cursor = max(cursor, b)
    if length > cursor:
        bounds.append((cursor, length))
    width = min(rules.max_clip_sec, 8.5 if length <= 100 else 13.5)
    if reference_genre is not None:
        from reference_profile import window_seconds
        width = min(rules.max_clip_sec, window_seconds(reference_genre))
        cuts = (list(shot_boundaries) if shot_boundaries is not None else detect_scene_changes(path, min(rules.scene_threshold, 0.15), cancel_event, force_ffmpeg=True, content_rect=content_rect, sample_fps=12))
    else:
        cuts = detect_scene_changes(path, rules.scene_threshold, cancel_event) if length <= 300 else []
    out = []
    for start, end in bounds:
        check_cancelled(cancel_event)
        while end - start >= 0.5 or (reference_genre is not None and end - start > 0.001):
            n = max(1, math.ceil((end - start) / width))
            step = (end - start) / n
            target = start + step
            if n > 1:
                nearby = [
                    c
                    for c in cuts
                    if abs(c - target) < step * 0.22 and c - start <= width and end - c >= step * 0.75
                ]
                if reference_genre is not None:
                    # Prefer an actual angle boundary, not a mechanically equal interval.
                    nearby = [c for c in cuts if start + max(1.5, width*.52) <= c <= min(start+width,end-.5)]
                if nearby:
                    target = min(nearby, key=lambda c: abs(c - target))
            if reference_genre is not None and end-target < .5: target=end
            out.append(
                HighlightClip(
                    len(out) + 1, round(start, 3), round(target, 3), 1.0, "Dữ liệu liên tục theo thời gian"
                )
            )
            start = target
    return out
