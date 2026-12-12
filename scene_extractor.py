from __future__ import annotations

import json
import re
import subprocess
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np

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
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    return float(data["format"]["duration"])




def check_media_health(video_path: Path) -> Optional[str]:
    """Check if audio stream is missing or significantly shorter than video stream."""
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,duration",
            "-of", "json", str(video_path),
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


def parse_exclude_ranges(raw: str, total_dur: float) -> List[tuple[float, float]]:
    """Parse manual ad/intro skip ranges like '0-15, 1140-1200' or '0:00-0:15'."""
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
                out.append((max(0.0, s), min(total_dur, e)))
        except ValueError:
            continue
    return out


def detect_scene_changes(video_path: Path, threshold: float = 0.32, cancel_event: Optional[threading.Event] = None) -> List[float]:
    """Use FFmpeg scdet/scene filter to find visual cut timestamps."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(video_path),
        "-vf",
        f"select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    res = run_cancellable_subprocess(cmd, cancel_event=cancel_event, text=True)
    timestamps: List[float] = []
    pattern = re.compile(r"pts_time:(\d+(?:\.\d+)?)")
    for line in res.stderr.splitlines():
        if "showinfo" in line:
            m = pattern.search(line)
            if m:
                timestamps.append(float(m.group(1)))
    return sorted(set(timestamps))


def compute_audio_rms_profile(
    video_path: Path, window_sec: float = 2.0, sample_rate: int = 8000, cancel_event: Optional[threading.Event] = None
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
    res = run_cancellable_subprocess(cmd, cancel_event=cancel_event, text=False)
    if res.returncode != 0:
        raise RuntimeError('FFmpeg audio RMS failed')
    samples = np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    if len(samples) == 0:
        return np.zeros(1, dtype=np.float32)

    win_samples = int(window_sec * sample_rate)
    n_windows = max(1, len(samples) // win_samples)
    trimmed = samples[: n_windows * win_samples].reshape(n_windows, win_samples)
    rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
    max_rms = float(np.max(rms)) if np.max(rms) > 0 else 1.0
    return rms / max_rms


def compute_auto_target_duration(
    video_duration: float,
    coverage_pct: int = 65,
    max_cap_sec: float = 900.0,
) -> int:
    """Compute automatic target review duration keeping 60-70% of core content & climax."""
    if video_duration <= 0:
        return 180
    raw = video_duration * (max(25, min(90, coverage_pct)) / 100.0)
    clamped = min(max_cap_sec, max(min(30.0, video_duration), raw))
    return max(15, int(round(clamped)))


def validate_clip_rules(
    clips: List[HighlightClip],
    max_clip_sec: float = 14.0,
    min_gap_sec: float = 8.0,
) -> None:
    """Strictly verify copyright/fair-use rules: each clip <= 14s and gap >= 8s."""
    ordered = sorted(clips, key=lambda c: c.start)
    for i, clip in enumerate(ordered):
        dur = clip.end - clip.start
        if dur <= 0:
            raise ValueError(f"Clip {clip.index} has non-positive duration: {dur:.3f}s")
        if dur > max_clip_sec + 1e-3:
            raise ValueError(
                f"Rule violation: Clip {clip.index} duration {dur:.2f}s > {max_clip_sec}s"
            )
        if i > 0:
            prev = ordered[i - 1]
            gap = clip.start - prev.end
            if gap < min_gap_sec - 1e-3:
                raise ValueError(
                    f"Rule violation: Gap between clip {prev.index} ({prev.end:.2f}s) "
                    f"and clip {clip.index} ({clip.start:.2f}s) is {gap:.2f}s < {min_gap_sec}s"
                )


def select_compliant_highlights(
    video_duration: float,
    target_total_sec: float,
    scene_cuts: List[float],
    audio_rms: Optional[np.ndarray],
    rules: ClipRuleConfig,
    audio_window_sec: float = 2.0,
    ad_skip_mode: str = 'off',
    ad_skip_ranges: str = '',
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

    # Build candidate segments around scene cuts or regular grid
    candidates: List[tuple[float, float, float, str]] = []
    step = max_clip * 0.75
    t = 0.0
    cut_set = np.array(scene_cuts, dtype=np.float32) if scene_cuts else np.array([])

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
            # Score by audio mean+peak energy + scene cut density + climax/hook arc boost
            audio_score = 0.5
            peak_score = 0.5
            if audio_rms is not None and len(audio_rms) > 0:
                i0 = max(0, int(t / audio_window_sec))
                i1 = min(len(audio_rms), max(i0 + 1, int(end / audio_window_sec)))
                win_rms = audio_rms[i0:i1]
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
            # Skip ad / intro-outro bumper ranges if configured
        skip_zones: List[tuple[float, float]] = []
        if ad_skip_mode == "manual" and ad_skip_ranges:
            skip_zones = parse_exclude_ranges(ad_skip_ranges, video_duration)
        elif ad_skip_mode == "auto" and video_duration > 90:
            skip_zones = [(0.0, min(8.0, video_duration * 0.02)), (max(0.0, video_duration - min(12.0, video_duration * 0.03)), video_duration)]
        if any(not (end <= zs or start >= ze) for zs, ze in skip_zones):
            continue
        candidates.append((t, end, score, reason))

        t += step

    # Stratified selection across timeline buckets so review spans whole film
    n_buckets = max(6, int(target_total_sec / max_clip))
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
            # Must maintain >= min_gap on both sides
            if not (e + min_gap <= ss or s >= ee + min_gap):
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
            # Check if any deeper candidates remain in any bucket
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
    rules: ClipRuleConfig, cancel_event: Optional[threading.Event] = None) -> List[HighlightClip]:
    """Analyze video and return compliant highlight clips."""
    duration = get_video_duration(video_path)
    scene_cuts = detect_scene_changes(video_path, threshold=rules.scene_threshold)
    audio_rms = compute_audio_rms_profile(video_path)
    # Request slightly more footage (~1.15x) so FFmpeg assembler has spare compliant clips
    return select_compliant_highlights(
        video_duration=duration,
        target_total_sec=target_duration_sec * 1.15,
        scene_cuts=scene_cuts,
        audio_rms=audio_rms,
        rules=rules,
    )
