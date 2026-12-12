from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from config import ReviewConfig, check_cancelled, run_cancellable_subprocess
from scene_extractor import HighlightClip, validate_clip_rules
from script_generator import ReviewScript
from subtitle_engine import ISO_639_2


_ACTIVE_CANCEL_EVENT: Optional[threading.Event] = None

# OpenMontage tools/audio/audio_enhance.py presets (before sidechain ducking)
AUDIO_ENHANCE_PRESETS: Dict[str, str] = {
    "clean_speech": (
        "highpass=f=80,"
        "lowpass=f=13000,"
        "agate=threshold=0.01:ratio=2:attack=5:release=50,"
        "acompressor=threshold=-20dB:ratio=3:attack=5:release=100"
    ),
    "voice_clarity": (
        "highpass=f=80,"
        "equalizer=f=200:t=q:w=1.5:g=-3,"
        "equalizer=f=3000:t=q:w=1.0:g=3,"
        "equalizer=f=5000:t=q:w=1.5:g=2,"
        "acompressor=threshold=-20dB:ratio=2.5:attack=10:release=100"
    ),
    "podcast": (
        "highpass=f=80,"
        "acompressor=threshold=-18dB:ratio=4:attack=5:release=100:makeup=2"
    ),
    "noise_reduce": (
        "afftdn=nf=-25:nt=w,"
        "highpass=f=100"
    ),
    "normalize_only": "anull",
}

# OpenMontage skills/core/color-grading.md preset recipes
COLOR_GRADING_PRESETS: Dict[str, List[str]] = {
    "cinematic_warm": [
        "colorbalance=rs=0.06:gs=0.02:bs=-0.04:rh=0.05:gh=0.01:bh=-0.03",
        "eq=contrast=1.05:saturation=1.08:brightness=0.01",
    ],
    "cinematic_cool": [
        "colorbalance=rs=-0.03:gs=-0.01:bs=0.06:rh=-0.02:gh=0.01:bh=0.04",
        "eq=contrast=1.06:saturation=0.95",
    ],
    "moody_dark": [
        "curves=all='0/0 0.25/0.18 0.5/0.46 0.8/0.82 1/0.95'",
        "eq=contrast=1.08:saturation=0.88:brightness=-0.03",
    ],
    "bright_clean": [
        "eq=contrast=1.03:saturation=1.06:brightness=0.04",
    ],
    "vintage_film": [
        "colorbalance=rs=0.04:gs=0.02:bs=-0.05:rm=0.02:gm=0.01:bm=-0.03",
        "curves=all='0/0.04 0.5/0.52 1/0.94'",
        "eq=contrast=0.96:saturation=0.85",
    ],
    "high_contrast": [
        "curves=all='0/0 0.15/0.08 0.5/0.52 0.85/0.92 1/1'",
        "eq=contrast=1.14:saturation=1.18",
    ],
}


def build_color_filter_chain(
    color_preset: str = "custom",
    brightness: float = 0.0,
    contrast: float = 1.04,
    saturation: float = 1.08,
    sharpness: float = 0.35,
    vignette: bool = False,
) -> List[str]:
    """Build FFmpeg video color-grading filter list from OpenMontage presets or custom sliders."""
    filters: List[str] = []
    if color_preset and color_preset != "custom" and color_preset in COLOR_GRADING_PRESETS:
        filters.extend(COLOR_GRADING_PRESETS[color_preset])
    else:
        filters.append(
            f"eq=brightness={float(brightness or 0.0):.3f}:contrast={float(contrast or 1.04):.3f}:saturation={float(saturation or 1.08):.3f}"
        )
    if float(sharpness or 0.0) > 0.02:
        filters.append(f"unsharp=5:5:{float(sharpness):.2f}")
    if vignette:
        filters.append("vignette=PI/5")
    return filters


def _detect_clip_face_center_x(
    input_video: Path,
    start_sec: float,
    duration_sec: float,
) -> Optional[float]:
    """
    OpenMontage face_tracker-inspired 9:16 smart reframe:
    Sample up to 3 frames in the clip using OpenCV Haar cascade (graceful fallback if unavailable)
    and return normalized horizontal face center [0.0..1.0], or None if no face found.
    """
    try:
        import cv2
    except ImportError:
        return None

    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if not cascade_path.exists():
        return None

    detector = cv2.CascadeClassifier(str(cascade_path))
    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        return None

    centers: List[float] = []
    try:
        for frac in (0.25, 0.5, 0.75):
            t_ms = max(0.0, (start_sec + duration_sec * frac) * 1000.0)
            cap.set(cv2.CAP_PROP_POS_MSEC, t_ms)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            fh, fw = frame.shape[:2]
            if fw <= 0:
                continue
            scale_w = 320.0 / fw
            small = cv2.resize(frame, (320, max(180, int(fh * scale_w))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(24, 24))
            if len(faces) > 0:
                # Pick largest face
                fx, _, f_w, _ = max(faces, key=lambda b: b[2] * b[3])
                centers.append((fx + f_w * 0.5) / 320.0)
    except Exception:
        return None
    finally:
        cap.release()

    if not centers:
        return None
    avg_x = sum(centers) / len(centers)
    return max(0.15, min(0.85, avg_x))


def run_visual_qa(
    output_mp4: Path,
    expected_width: int,
    expected_height: int,
) -> dict:
    """
    OpenMontage visual_qa + composition_validator checks:
    1) Verify file exists, size > 0, expected resolution, audio stream present, duration > 0.
    2) Sample 3 frames (15%, 50%, 85%) via FFmpeg rawvideo pipe to detect all-black frames.
    """
    report: dict = {
        "passed": False,
        "warnings": [],
        "duration": 0.0,
        "resolution": "unknown",
        "file_size_mb": 0.0,
        "has_audio": False,
    }
    if not output_mp4.exists():
        report["warnings"].append("File đầu ra không tồn tại.")
        return report

    size_bytes = output_mp4.stat().st_size
    report["file_size_mb"] = round(size_bytes / (1024 * 1024), 2)
    if size_bytes < 1024:
        report["warnings"].append("File đầu ra quá nhỏ (<1KB), có thể bị lỗi render.")
        return report

    try:
        probe_res = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json",
                str(output_mp4),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if probe_res.returncode == 0 and probe_res.stdout:
            meta = json.loads(probe_res.stdout)
            fmt = meta.get("format", {})
            dur = float(fmt.get("duration") or 0.0)
            report["duration"] = round(dur, 2)
            streams = meta.get("streams", [])
            v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
            a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
            report["has_audio"] = a_stream is not None
            if not a_stream:
                report["warnings"].append("Thiếu luồng âm thanh (audio stream).")
            if v_stream:
                vw = int(v_stream.get("width") or 0)
                vh = int(v_stream.get("height") or 0)
                report["resolution"] = f"{vw}x{vh}"
                if vw != expected_width or vh != expected_height:
                    report["warnings"].append(
                        f"Độ phân giải thực tế {vw}x{vh} khác cấu hình {expected_width}x{expected_height}."
                    )
            else:
                report["warnings"].append("Thiếu luồng hình ảnh (video stream).")

            # Sample 3 frames for black-frame detection
            if dur > 2.0:
                import numpy as np
                black_hits = 0
                for frac in (0.15, 0.50, 0.85):
                    ts = max(0.2, dur * frac)
                    f_res = subprocess.run(
                        [
                            "ffmpeg", "-hide_banner", "-loglevel", "error",
                            "-ss", f"{ts:.2f}", "-i", str(output_mp4),
                            "-frames:v", "1", "-vf", "scale=64:36",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
                        ],
                        capture_output=True,
                        timeout=10,
                    )
                    if f_res.returncode == 0 and len(f_res.stdout) >= 64 * 36 * 3:
                        arr = np.frombuffer(f_res.stdout[: 64 * 36 * 3], dtype=np.uint8)
                        if float(arr.mean()) < 5.0:
                            black_hits += 1
                if black_hits >= 2:
                    report["warnings"].append(f"Phát hiện {black_hits}/3 khung hình mẫu bị tối đen.")
    except Exception as exc:
        report["warnings"].append(f"Visual QA bỏ qua kiểm tra chi tiết: {exc}")

    report["passed"] = len(report["warnings"]) == 0
    return report


def _run_ffmpeg(cmd: List[str], cancel_event: Optional[threading.Event] = None) -> None:
    ev = cancel_event or _ACTIVE_CANCEL_EVENT
    res = run_cancellable_subprocess(cmd, cancel_event=ev, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{' '.join(cmd)}\n\n{(res.stderr or '')[-2000:]}")


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _render_card_clip(
    title: str,
    subtitle: str,
    duration: float,
    out_mp4: Path,
    cfg: ReviewConfig,
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """Render a clean Intro Title Card or Outro CTA Card using Pillow + FFmpeg."""
    w, h, fps = cfg.video.width, cfg.video.height, cfg.video.fps
    img = Image.new("RGB", (w, h), (10, 14, 24))
    d = ImageDraw.Draw(img)

    bar_w = int(w * 0.14)
    d.rounded_rectangle(
        [(w // 2 - bar_w // 2, int(h * 0.34)), (w // 2 + bar_w // 2, int(h * 0.34) + 8)],
        radius=4,
        fill=accent_rgb,
    )

    title_font = _load_font(int(min(w, h) * 0.065))
    sub_font = _load_font(int(min(w, h) * 0.032))

    tb = d.textbbox((0, 0), title, font=title_font)
    tw = tb[2] - tb[0]
    d.text(((w - tw) // 2, int(h * 0.41)), title, font=title_font, fill=(255, 255, 255))

    sb = d.textbbox((0, 0), subtitle, font=sub_font)
    sw = sb[2] - sb[0]
    d.text(((w - sw) // 2, int(h * 0.54)), subtitle, font=sub_font, fill=accent_rgb)

    png_path = out_mp4.with_suffix(".png")
    img.save(png_path)

    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-loop",
            "1",
            "-i",
            str(png_path),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t",
            f"{duration:.3f}",
            "-vf",
            f"fps={fps},format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-shortest",
            str(out_mp4),
        ],
        cancel_event=cancel_event,
    )


def plan_segment_clip_slices(
    script: ReviewScript,
    clips: List[HighlightClip],
    max_clip_sec: float = 14.0,
    min_gap_sec: float = 8.0,
    speed_factor: float = 1.0,
) -> List[Tuple[HighlightClip, float]]:
    """
    Pair each narration segment's exact audio duration with one or more compliant
    source clips so that NO single extracted clip ever exceeds max_clip_sec (14s)
    and all used clips respect min_gap_sec (8s) in the source timeline.
    """
    validate_clip_rules(clips, max_clip_sec=max_clip_sec, min_gap_sec=min_gap_sec)
    clip_by_id = {c.index: c for c in clips}
    used_indices = set()
    ordered_clips = sorted(clips, key=lambda c: c.start)

    planned: List[Tuple[HighlightClip, float]] = []

    for seg in script.segments:
        needed = float(seg.actual_audio_sec or seg.estimated_duration_sec)
        candidate_clips: List[HighlightClip] = []

        for cid in seg.clip_indices:
            if cid in clip_by_id and cid not in used_indices:
                candidate_clips.append(clip_by_id[cid])
                used_indices.add(cid)

        while sum(c.duration for c in candidate_clips) < needed:
            spare = next((c for c in ordered_clips if c.index not in used_indices), None)
            if spare is None:
                break
            candidate_clips.append(spare)
            used_indices.add(spare.index)

        if not candidate_clips:
            reused = [clip_by_id[cid] for cid in seg.clip_indices if cid in clip_by_id]
            if reused:
                candidate_clips.extend(reused)
            elif ordered_clips:
                candidate_clips.append(ordered_clips[(seg.segment_id - 1) % len(ordered_clips)])
            else:
                raise ValueError(f"No compliant clips available for segment {seg.segment_id}")

        spd = max(0.8, float(speed_factor or 1.0))
        max_out_per_clip = max(1.0, min(max_clip_sec, 14.0) / spd)
        remaining = needed
        for idx, clip in enumerate(candidate_clips):
            if remaining <= 0:
                break
            avail_out = clip.duration / spd
            if idx == len(candidate_clips) - 1 and remaining <= min(avail_out, max_out_per_clip):
                take_dur = remaining
            else:
                take_dur = min(avail_out, remaining, max_out_per_clip)

            planned.append((clip, round(take_dur, 3)))
            remaining = round(remaining - take_dur, 3)

        if remaining > 0.05:
            for spare in ordered_clips:
                if spare.index not in used_indices and remaining > 0:
                    take = min(spare.duration / spd, remaining, max_out_per_clip)
                    planned.append((spare, round(take, 3)))
                    used_indices.add(spare.index)
                    remaining = round(remaining - take, 3)

        cycle_idx = 0
        while remaining > 0.05 and ordered_clips:
            spare = ordered_clips[cycle_idx % len(ordered_clips)]
            take = min(spare.duration / spd, remaining, max_out_per_clip)
            planned.append((spare, round(take, 3)))
            remaining = round(remaining - take, 3)
            cycle_idx += 1

    return planned


def _cut_normalized_clip(
    input_video: Path,
    clip: HighlightClip,
    target_duration: float,
    out_mp4: Path,
    cfg: ReviewConfig,
    override_speed: Optional[float] = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """Cut a single <=14s clip with optional delogo, smart face 9:16 crop, color preset, Ken Burns, speed & pitch shift."""
    speed = float(override_speed if override_speed is not None else cfg.video.speed_factor)
    safe_source_dur = min(target_duration * speed, cfg.clips.max_clip_sec, 14.0)
    w, h, fps = cfg.video.width, cfg.video.height, cfg.video.fps

    base_filters = []
    if cfg.video.delogo_rect:
        base_filters.append(f"delogo={cfg.video.delogo_rect}")
    if cfg.video.crop_remove_hardsub and (cfg.video.crop_bottom_pct > 0 or cfg.video.crop_top_pct > 0):
        top_f = max(0.0, min(0.25, cfg.video.crop_top_pct))
        bot_f = max(0.0, min(0.35, cfg.video.crop_bottom_pct))
        keep_h = max(0.45, 1.0 - top_f - bot_f)
        base_filters.append(f"crop=iw:ih*{keep_h:.3f}:0:ih*{top_f:.3f}")
    if cfg.video.anti_cid_slight_crop:
        base_filters.append("crop=iw*0.95:ih*0.95")
    if cfg.video.mirror_flip:
        base_filters.append("hflip")
    if cfg.video.color_grade_anti_cid:
        base_filters.extend(
            build_color_filter_chain(
                color_preset=getattr(cfg.video, "color_preset", "custom"),
                brightness=getattr(cfg.video, "color_brightness", 0.0),
                contrast=getattr(cfg.video, "color_contrast", 1.04),
                saturation=getattr(cfg.video, "color_saturation", 1.08),
                sharpness=getattr(cfg.video, "color_sharpness", 0.35),
                vignette=getattr(cfg.video, "color_vignette", False),
            )
        )

    face_x: Optional[float] = None
    if h > w and getattr(cfg.video, "smart_face_reframe", True):
        face_x = _detect_clip_face_center_x(input_video, clip.start, safe_source_dur)

    if cfg.video.ken_burns:
        n_frames = max(30, int(safe_source_dur * fps))
        base_filters.append(
            f"scale={int(w*1.1)}:{int(h*1.1)}:force_original_aspect_ratio=increase,"
            f"zoompan=z='1+0.06*(on/{n_frames})':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
        )
    elif cfg.video.crop_remove_hardsub or h > w:
        if face_x is not None:
            crop_expr = f"crop={w}:{h}:'max(0,min(iw-{w},iw*{face_x:.3f}-{w}/2))':(ih-{h})/2"
        else:
            crop_expr = f"crop={w}:{h}"
        base_filters.append(
            f"scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"{crop_expr},fps={fps}"
        )
    else:
        base_filters.append(
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,fps={fps}"
        )

    if abs(speed - 1.0) > 1e-3:
        base_filters.append(f"setpts=PTS/{speed:.4f}")

    pitch = cfg.video.audio_pitch_shift
    af_parts = []
    if abs(pitch - 1.0) > 1e-3:
        atempo_comp = speed / pitch
        af_parts.append(
            f"asetrate=48000*{pitch:.4f},aresample=48000,atempo={atempo_comp:.4f}"
        )
    elif abs(speed - 1.0) > 1e-3:
        af_parts.append(f"atempo={speed:.4f}")

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{clip.start:.3f}",
        "-i",
        str(input_video),
        "-t",
        f"{safe_source_dur:.3f}",
    ]

    ad_blur_hit = False
    if getattr(cfg, "ad_skip_mode", "off") == "manual" and getattr(cfg, "ad_skip_action", "cut") == "blur" and getattr(cfg, "ad_skip_ranges", ""):
        from scene_extractor import parse_exclude_ranges
        for zs, ze in parse_exclude_ranges(cfg.ad_skip_ranges, clip.end + 10.0, edge_pad_sec=0.3):
            if not (clip.end <= zs or clip.start >= ze):
                ad_blur_hit = True
                break

    if cfg.video.blur_hardsub or ad_blur_hit:
        pct = cfg.video.hardsub_region_pct
        base_chain = ",".join(base_filters)
        fc = (
            f"[0:v]{base_chain},split=2[main][sub];"
            f"[sub]crop=iw:ih*{pct:.3f}:0:ih*(1-{pct:.3f}),boxblur=14:2[blurred];"
            f"[main][blurred]overlay=0:H-h,format=yuv420p[vout]"
        )
        cmd.extend(["-filter_complex", fc, "-map", "[vout]", "-map", "0:a?"])
    else:
        base_filters.append("format=yuv420p")
        cmd.extend(["-vf", ",".join(base_filters)])

    if af_parts:
        cmd.extend(["-af", ",".join(af_parts)])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-t",
            f"{target_duration:.3f}",
            str(out_mp4),
        ]
    )
    _run_ffmpeg(cmd, cancel_event=cancel_event)


def _concat_with_xfade(
    clip_paths: List[Path],
    durations: List[float],
    xfade_sec: float,
    out_mp4: Path,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """Concatenate clips with smooth xfade video + acrossfade audio transitions (chunked if > 24 clips)."""
    if len(clip_paths) == 1 or xfade_sec <= 0.0:
        raise ValueError("Use standard concat for single clip or xfade_sec <= 0")

    # Chunk in groups of 24 so long 10-15 min reviews never overflow FFmpeg filter graph limits
    if len(clip_paths) > 24:
        chunk_dir = out_mp4.parent / "xfade_chunks"
        chunk_dir.mkdir(parents=True, exist_ok=True)
        chunk_outs: List[Path] = []
        for b_idx in range(0, len(clip_paths), 24):
            sub_paths = clip_paths[b_idx : b_idx + 24]
            sub_durs = durations[b_idx : b_idx + 24]
            sub_out = chunk_dir / f"chunk_{b_idx // 24:03d}.mp4"
            if len(sub_paths) == 1:
                sub_out.write_bytes(sub_paths[0].read_bytes())
            else:
                _concat_with_xfade(sub_paths, sub_durs, xfade_sec, sub_out, cancel_event=cancel_event)
            chunk_outs.append(sub_out)
        concat_list = chunk_dir / "chunks_concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in chunk_outs) + "\n",
            encoding="utf-8",
        )
        _run_ffmpeg(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(out_mp4),
            ],
            cancel_event=cancel_event,
        )
        return

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for p in clip_paths:
        cmd.extend(["-i", str(p)])

    v_chains = []
    a_chains = []
    offset = max(0.2, durations[0] - xfade_sec)
    prev_v = "0:v"
    prev_a = "0:a"

    for i in range(1, len(clip_paths)):
        out_v = f"v{i}" if i < len(clip_paths) - 1 else "vout"
        out_a = f"a{i}" if i < len(clip_paths) - 1 else "aout"
        v_chains.append(
            f"[{prev_v}][{i}:v]xfade=transition=fade:duration={xfade_sec:.3f}:offset={offset:.3f}[{out_v}]"
        )
        a_chains.append(
            f"[{prev_a}][{i}:a]acrossfade=d={xfade_sec:.3f}[{out_a}]"
        )
        prev_v = out_v
        prev_a = out_a
        offset += max(0.2, durations[i] - xfade_sec)

    fc = ";".join(v_chains + a_chains)
    cmd.extend(
        [
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            str(out_mp4),
        ]
    )
    _run_ffmpeg(cmd, cancel_event=cancel_event)


def assemble_final_video(
    cfg: ReviewConfig,
    clips: List[HighlightClip],
    script: ReviewScript,
    subtitle_paths: Dict[str, Path],
    work_dir: Path,
    output_mp4: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Cut compliant clips, add Intro/Outro CTA, mix enhanced OmniVoice + ducked movie audio + BGM, add subtitles, and run Visual QA."""
    global _ACTIVE_CANCEL_EVENT
    _ACTIVE_CANCEL_EVENT = cancel_event
    check_cancelled(cancel_event)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    slices = plan_segment_clip_slices(
        script,
        clips,
        max_clip_sec=cfg.clips.max_clip_sec,
        min_gap_sec=cfg.clips.min_gap_sec,
        speed_factor=cfg.video.speed_factor,
    )
    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    part_paths: List[Path] = []
    part_durations: List[float] = []

    has_xfade = cfg.video.xfade_sec > 0.0 and len(slices) > 1
    for idx, (clip, dur) in enumerate(slices, start=1):
        check_cancelled(cancel_event)
        part_mp4 = clips_dir / f"part_{idx:04d}_c{clip.index}.mp4"
        cut_dur = min(14.0, dur + cfg.video.xfade_sec) if (has_xfade and idx < len(slices)) else dur
        eff_spd = cfg.video.speed_factor
        if getattr(cfg, "elastic_av_sync", True) and dur > 0.5:
            ratio = (clip.duration / dur)
            if 0.85 <= ratio <= 1.15 and abs(ratio - cfg.video.speed_factor) <= 0.12:
                eff_spd = max(0.88, min(1.18, ratio))
        _cut_normalized_clip(cfg.input_video, clip, cut_dur, part_mp4, cfg, override_speed=eff_spd, cancel_event=cancel_event)
        part_paths.append(part_mp4)
        part_durations.append(cut_dur)

    # Merge highlight clips (xfade or fast concat)
    body_video = work_dir / "body_video.mp4"
    if has_xfade:
        _concat_with_xfade(part_paths, part_durations, cfg.video.xfade_sec, body_video, cancel_event=cancel_event)
    else:
        concat_video_list = work_dir / "concat_video.txt"
        concat_video_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in part_paths) + "\n",
            encoding="utf-8",
        )
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_video_list),
                "-c",
                "copy",
                str(body_video),
            ],
            cancel_event=cancel_event,
        )

    # Optional Intro Title Card & Outro CTA Card
    bookend_parts: List[Path] = []
    intro_offset = 0.0
    if cfg.video.intro_title_card:
        intro_mp4 = work_dir / "intro_card.mp4"
        _render_card_clip(
            cfg.movie_title.upper(),
            "REVIEW PHIM & PHÂN TÍCH CHI TIẾT",
            cfg.video.intro_duration_sec,
            intro_mp4,
            cfg,
            cancel_event=cancel_event,
        )
        bookend_parts.append(intro_mp4)
        intro_offset = cfg.video.intro_duration_sec

    bookend_parts.append(body_video)

    if cfg.video.outro_cta_card:
        outro_mp4 = work_dir / "outro_cta.mp4"
        _render_card_clip(
            "CẢM ƠN BẠN ĐÃ XEM!",
            cfg.video.outro_cta_text,
            cfg.video.outro_duration_sec,
            outro_mp4,
            cfg,
            accent_rgb=(250, 204, 21),
            cancel_event=cancel_event,
        )
        bookend_parts.append(outro_mp4)

    merged_video = work_dir / "merged_video.mp4"
    if len(bookend_parts) == 1:
        merged_video = body_video
    else:
        bookend_list = work_dir / "bookends.txt"
        bookend_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in bookend_parts) + "\n",
            encoding="utf-8",
        )
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(bookend_list),
                "-c",
                "copy",
                str(merged_video),
            ],
            cancel_event=cancel_event,
        )

    # Verify narration WAVs and match intro silence sample_rate/channels
    seg_wavs: List[Path] = []
    for seg in script.segments:
        if not seg.audio_path or not Path(seg.audio_path).exists():
            raise FileNotFoundError(f"Missing TTS audio for segment {seg.segment_id}")
        seg_wavs.append(Path(seg.audio_path))

    import soundfile as sf
    first_info = sf.info(str(seg_wavs[0]))
    target_sr = int(first_info.samplerate)
    target_ch = int(first_info.channels)
    ch_layout = "mono" if target_ch == 1 else "stereo"

    audio_parts: List[Path] = []
    if intro_offset > 0:
        silence_wav = work_dir / "intro_silence.wav"
        _run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"anullsrc=channel_layout={ch_layout}:sample_rate={target_sr}",
                "-t",
                f"{intro_offset:.3f}",
                str(silence_wav),
            ],
            cancel_event=cancel_event,
        )
        audio_parts.append(silence_wav)

    for w_idx, w_path in enumerate(seg_wavs, start=1):
        w_info = sf.info(str(w_path))
        if int(w_info.samplerate) != target_sr or int(w_info.channels) != target_ch:
            norm_wav = work_dir / f"norm_seg_{w_idx:03d}.wav"
            _run_ffmpeg(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(w_path),
                    "-ar", str(target_sr),
                    "-ac", str(target_ch),
                    str(norm_wav),
                ],
                cancel_event=cancel_event,
            )
            audio_parts.append(norm_wav)
        else:
            audio_parts.append(w_path)

    concat_audio_list = work_dir / "concat_audio.txt"
    concat_audio_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in audio_parts) + "\n",
        encoding="utf-8",
    )

    narration_wav = work_dir / "narration_full.wav"
    _run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_audio_list),
            "-ar",
            "48000",
            "-ac",
            "2",
            str(narration_wav),
        ],
        cancel_event=cancel_event,
    )

    # Final mix: video + burn-in ASS + enhanced voice + ducked orig audio + optional BGM + soft SRTs
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(merged_video),
        "-i",
        str(narration_wav),
    ]

    has_bgm = bool(cfg.video.bgm_path and Path(cfg.video.bgm_path).exists())
    if has_bgm:
        cmd.extend(["-stream_loop", "-1", "-i", str(cfg.video.bgm_path)])

    srt_langs: List[Tuple[str, Path]] = [
        (lang, p)
        for lang, p in subtitle_paths.items()
        if not lang.startswith("_") and p.exists()
    ]
    for _, srt_p in srt_langs:
        cmd.extend(["-i", str(srt_p)])

    enhance_key = getattr(cfg.video, "audio_enhance_preset", "clean_speech")
    enhance_af = AUDIO_ENHANCE_PRESETS.get(enhance_key, AUDIO_ENHANCE_PRESETS["clean_speech"])
    voice_prefix = f"[1:a]{enhance_af}," if enhance_af != "anull" else "[1:a]"

    if has_bgm:
        fc_parts = [
            f"[0:a]volume={cfg.video.orig_audio_volume}[orig_raw]",
            f"{voice_prefix}asplit=3[voice_a][v_key1][v_key2]",
            f"[2:a]volume={cfg.video.bgm_volume},afade=t=in:d=1.5[bgm_raw]",
            "[orig_raw][v_key1]sidechaincompress=threshold=0.02:ratio=8:attack=180:release=450[orig_duck]",
            "[bgm_raw][v_key2]sidechaincompress=threshold=0.02:ratio=9:attack=200:release=500[bgm_duck]",
            "[voice_a][orig_duck][bgm_duck]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[aout]",
        ]
    else:
        fc_parts = [
            f"[0:a]volume={cfg.video.orig_audio_volume}[orig_raw]",
            f"{voice_prefix}asplit=2[voice_a][v_key1]",
            "[orig_raw][v_key1]sidechaincompress=threshold=0.02:ratio=8:attack=180:release=450[orig_duck]",
            "[voice_a][orig_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[aout]",
        ]

    video_map = "0:v"
    ass_path = subtitle_paths.get("_ass_burnin")
    if cfg.subtitles.burn_in and ass_path and ass_path.exists():
        escaped_ass = ass_path.resolve().as_posix().replace(":", "\\:")
        fc_parts.append(f"[0:v]ass='{escaped_ass}'[vout]")
        video_map = "[vout]"

    cmd.extend(["-filter_complex", ";".join(fc_parts)])
    cmd.extend(["-map", video_map, "-map", "[aout]"])

    srt_start_idx = 3 if has_bgm else 2
    for offset, _ in enumerate(srt_langs):
        cmd.extend(["-map", f"{srt_start_idx + offset}:0"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-b:v",
            cfg.video.video_bitrate,
            "-c:a",
            "aac",
            "-b:a",
            cfg.video.audio_bitrate,
        ]
    )

    if srt_langs:
        cmd.extend(["-c:s", "mov_text"])
        for offset, (lang, _) in enumerate(srt_langs):
            iso_code = ISO_639_2.get(lang, "und")
            cmd.extend([f"-metadata:s:s:{offset}", f"language={iso_code}"])

    cmd.extend(["-shortest", "-movflags", "+faststart", str(output_mp4)])
    _run_ffmpeg(cmd, cancel_event=cancel_event)

    if getattr(cfg.video, "run_visual_qa", True):
        qa = run_visual_qa(output_mp4, cfg.video.width, cfg.video.height)
        qa_path = output_mp4.with_suffix(".qa.json")
        qa_path.write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")

    return output_mp4
