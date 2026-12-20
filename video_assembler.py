from __future__ import annotations

import os

import gc
import json
import math
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from config import (
    ReviewConfig,
    check_cancelled,
    review_body_duration,
    review_intro_duration,
    run_cancellable_subprocess,
)
from scene_extractor import HighlightClip, validate_clip_rules
from script_generator import ReviewScript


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
    "podcast": ("highpass=f=80,acompressor=threshold=-18dB:ratio=4:attack=5:release=100:makeup=2"),
    "noise_reduce": ("afftdn=nf=-25:nt=w,highpass=f=100"),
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
                "ffprobe",
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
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
                            "ffmpeg",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-ss",
                            f"{ts:.2f}",
                            "-i",
                            str(output_mp4),
                            "-frames:v",
                            "1",
                            "-vf",
                            "scale=64:36",
                            "-f",
                            "rawvideo",
                            "-pix_fmt",
                            "rgb24",
                            "pipe:1",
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


_HW_ENCODER_LOCK = threading.Lock()
_HW_ENCODER_CACHE: Optional[str] = None



def _safe_replace(src: Path, dst: Path) -> None:
    """Windows-safe atomic replace with retry + copy fallback to avoid WinError 32 file-lock crashes."""
    for attempt in range(6):
        try:
            src.replace(dst)
            return
        except PermissionError:
            gc.collect()
            if attempt < 5:
                time.sleep(0.35 * (attempt + 1))
    # Fallback: overwrite dst in-place if rename is blocked by an open handle
    try:
        shutil.copyfile(src, dst)
    except PermissionError:
        pass


def _detect_hw_encoder() -> str:
    """Detect and smoke-test a hardware H.264 encoder once; returns '' to use libx264."""
    from cpu738 import enabled
    from studio_quota import option740
    if enabled() and not option740("gpu740"):return ""
    global _HW_ENCODER_CACHE
    if _HW_ENCODER_CACHE is not None:
        return _HW_ENCODER_CACHE
    with _HW_ENCODER_LOCK:
        if _HW_ENCODER_CACHE is not None:
            return _HW_ENCODER_CACHE
        found = ""
        try:
            res = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            txt = res.stdout or ""
            for enc in ("h264_nvenc", "h264_qsv", "h264_amf"):
                if enc in txt:
                    test = subprocess.run(
                        [
                            "ffmpeg",
                            "-y",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-f",
                            "lavfi",
                            "-i",
                            "color=c=black:s=640x360:d=0.1:r=30",
                            "-c:v",
                            enc,
                            "-f",
                            "null",
                            "-",
                        ],
                        capture_output=True,
                        env={k:v for k,v in os.environ.items() if not (option740("gpu740") and k in ("CUDA_VISIBLE_DEVICES","HIP_VISIBLE_DEVICES","ROCR_VISIBLE_DEVICES") and v=="-1")},
                        timeout=6,
                    )
                    if test.returncode == 0:
                        found = enc
                        break
        except Exception:
            found = ""
        _HW_ENCODER_CACHE = found
        try:
            from studio_log import log_event

            log_event("Dựng hình", f"Bộ mã hóa video: {found or 'libx264 (CPU)'}")
        except Exception:
            pass
        return found


def _video_encode_args(
    crf: int = 18,
    threads: str = "2",
    bitrate: Optional[str] = None,
    fast: bool = False,
) -> List[str]:
    enc = _detect_hw_encoder()
    if enc == "h264_nvenc":
        preset = "p2" if fast else "p4"
        if bitrate:
            return ["-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-preset", preset, "-b:v", bitrate]
        return ["-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-preset", preset, "-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
    if enc == "h264_qsv":
        preset = "veryfast" if fast else "faster"
        if bitrate:
            return ["-c:v", "h264_qsv", "-pix_fmt", "yuv420p", "-preset", preset, "-b:v", bitrate]
        return ["-c:v", "h264_qsv", "-pix_fmt", "yuv420p", "-preset", preset, "-global_quality", str(crf)]
    if enc == "h264_amf":
        if bitrate:
            return ["-c:v", "h264_amf", "-pix_fmt", "yuv420p", "-quality", "speed", "-b:v", bitrate]
        return ["-c:v", "h264_amf", "-pix_fmt", "yuv420p", "-quality", "speed", "-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf)]
    from cpu738 import enabled, inference_threads
    if enabled():
        threads = str(inference_threads()) if threads == "0" else str(min(int(threads),inference_threads()))
    preset = "ultrafast" if fast else "superfast"
    if bitrate:
        return ["-c:v", "libx264", "-threads", threads, "-preset", preset, "-b:v", bitrate]
    return ["-c:v", "libx264", "-preset", preset, "-threads", threads, "-crf", str(crf)]


def _run_ffmpeg(cmd: List[str], cancel_event: Optional[threading.Event] = None) -> None:
    try:
        run_cancellable_subprocess(cmd, cancel_event=cancel_event, text=True)
    except subprocess.CalledProcessError as exc:
        global _HW_ENCODER_CACHE
        if "-c:v" in cmd:
            at = cmd.index("-c:v")
            if cmd[at + 1] in ("h264_nvenc", "h264_qsv", "h264_amf") and "-c:a" in cmd[at:]:
                check_cancelled(cancel_event)
                end = cmd.index("-c:a", at)
                with _HW_ENCODER_LOCK:
                    _HW_ENCODER_CACHE = ""
                from studio_log import log_event

                log_event(
                    "Dựng hình", "Bộ mã hóa GPU bị lỗi. Chuyển sang libx264 và thử lại đoạn này.", level="WARN"
                )
                return _run_ffmpeg(
                    [
                        *cmd[:at],
                        "-c:v",
                        "libx264",
                        "-threads",
                        "2",
                        "-preset",
                        "ultrafast",
                        "-crf",
                        "18",
                        *cmd[end:],
                    ],
                    cancel_event,
                )
        raise RuntimeError(f"FFmpeg lỗi: {(exc.stderr or '')[-1600:]}") from exc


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
            f"fps={fps},setsar=1,format=yuv420p",
            *_video_encode_args(crf=18, threads="2", fast=True),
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
    fps: int = 30,
    elastic_av_sync: bool = True,
) -> List[Tuple[HighlightClip, float]]:
    """Allocate whole frames on a single narration timeline, in source order."""
    validate_clip_rules(clips, max_clip_sec=max_clip_sec, min_gap_sec=min_gap_sec)
    ordered = sorted(clips, key=lambda c: c.start)
    by_id = {c.index: idx for idx, c in enumerate(ordered)}
    assignments = []
    last = -1
    for seg in script.segments:
        try:
            indices = sorted({by_id[cid] for cid in seg.clip_indices})
        except KeyError as exc:
            raise ValueError(
                f"Đoạn {seg.segment_id} tham chiếu clip không có trong dự án ({exc.args[0]})."
            ) from exc
        if not indices or indices[0] <= last:
            raise ValueError(
                f"Đoạn {seg.segment_id} gán clip trùng hoặc đi ngược thứ tự phim. Hãy tạo lại kịch bản."
            )
        last = indices[-1]
        assignments.append(indices)

    planned = []
    last_used = -1
    elapsed = 0.0
    prev_frame = 0
    for position, (seg, indices) in enumerate(zip(script.segments, assignments)):
        duration = seg.actual_audio_sec if seg.actual_audio_sec is not None else seg.estimated_duration_sec
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"Thời lượng lời dẫn đoạn {seg.segment_id} không hợp lệ.")
        elapsed += duration
        next_frame = round(elapsed * fps)
        frames = next_frame - prev_frame
        prev_frame = next_frame
        if frames <= 0:
            continue
        if len(indices) > frames:
            raise ValueError(f"Đoạn {seg.segment_id} có quá ít lời dẫn cho số clip đã gán.")

        target = frames / fps
        natural_duration = sum(ordered[idx].duration / speed_factor for idx in indices)
        next_start = assignments[position + 1][0] if position + 1 < len(assignments) else len(ordered)
        adjacent = [
            idx
            for idx in range(last_used + 1, next_start)
            if idx not in indices and ordered[idx].duration >= 1 / fps
        ]
        adjacent.sort(key=lambda idx: min(abs(idx - assigned) for assigned in indices))
        for idx in adjacent:
            if natural_duration >= target - 1 / fps or len(indices) == frames:
                break
            indices.append(idx)
            natural_duration += ordered[idx].duration / speed_factor
        indices.sort()

        selected = [ordered[idx] for idx in indices]
        source_total = sum(clip.duration for clip in selected)
        min_speed = min(speed_factor, 0.88) if elastic_av_sync else speed_factor
        max_duration = source_total / min_speed + 1.0 * len(selected)
        if target > max_duration + 1 / fps:
            raise ValueError(
                f"Đoạn {seg.segment_id} có {target:.1f}s lời dẫn nhưng chỉ có {source_total:.1f}s hình phù hợp. "
                "Hãy gán thêm clip đúng diễn biến, giảm độ dài đoạn hoặc giảm thời lượng mục tiêu."
            )

        assigned_frames = 0
        proportion = 0.0
        for idx, clip in enumerate(selected):
            proportion += clip.duration / source_total
            end_frame = min(
                frames - (len(selected) - idx - 1), max(assigned_frames + 1, round(frames * proportion))
            )
            planned.append((clip, (end_frame - assigned_frames) / fps))
            assigned_frames = end_frame
        last_used = indices[-1]
    if not planned:
        raise ValueError("Không có clip để dựng video.")
    return planned


def portrait_fill(w, h):
    """Keep the full scene within a portrait output, using its own blurred edges as background."""
    return (
        f"split=2[bg0][fg0];[bg0]scale={w // 4}:{h // 4}:force_original_aspect_ratio=increase,"
        f"crop={w // 4}:{h // 4},boxblur=10:2,eq=brightness=-0.12,scale={w}:{h},setsar=1[bg];"
        f"[fg0]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1"
    )


def _cut_normalized_clip(
    input_video: Path,
    clip: HighlightClip,
    target_duration: float,
    out_mp4: Path,
    cfg: ReviewConfig,
    override_speed: Optional[float] = None,
    cancel_event: Optional[threading.Event] = None,
    has_source_audio: bool = True,
) -> None:
    """Cut a single <=14s clip with optional delogo, smart face 9:16 crop, color preset, Ken Burns, speed & pitch shift."""
    speed = 1.0
    safe_source_dur = min(clip.duration, target_duration + 0.12, cfg.clips.max_clip_sec)
    w, h, fps = cfg.video.width, cfg.video.height, cfg.video.fps

    base_filters = [f"trim=duration={safe_source_dur:.6f}", "setpts=PTS-STARTPTS"]
    if cfg.edit_profile == "lucia_story_v1" and cfg.video.content_rect:
        base_filters.append("crop=" + ":".join(map(str, cfg.video.content_rect)))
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
            f"scale={int(w * 1.1)}:{int(h * 1.1)}:force_original_aspect_ratio=increase,"
            f"zoompan=z='1+0.06*(on/{n_frames})':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
        )
    elif cfg.edit_profile == "lucia_story_v1":
        base_filters.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black")
    elif h > w and not cfg.video.smart_face_reframe:
        base_filters.append(portrait_fill(w, h))
    elif cfg.video.crop_remove_hardsub or h > w:
        if face_x is not None:
            crop_expr = f"crop={w}:{h}:'max(0,min(iw-{w},iw*{face_x:.3f}-{w}/2))':(ih-{h})/2"
        else:
            crop_expr = f"crop={w}:{h}"
        base_filters.append(f"scale={w}:{h}:force_original_aspect_ratio=increase,{crop_expr}")
    else:
        base_filters.append(
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black"
        )

    # Strict 1.0x video playback: never speed up or slow down video

    target_frames = round(target_duration * fps)
    base_filters.extend(
        [
            f"fps={fps}",
            "setsar=1",
            "tpad=stop_mode=clone:stop_duration=0.35",
            f"trim=end_frame={target_frames}",
            f"setpts=N/({fps}*TB)",
            "format=yuv420p",
        ]
    )
    pitch = cfg.video.audio_pitch_shift
    af_parts = ["aresample=48000", "asetpts=N/SR/TB"]
    if abs(pitch - 1.0) > 1e-3:
        atempo_comp = speed / pitch
        af_parts.append(f"asetrate=48000*{pitch:.4f},aresample=48000,atempo={atempo_comp:.4f}")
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
        "-t",
        f"{safe_source_dur + 0.15:.6f}",
        "-threads",
        "2",
        "-i",
        str(input_video),
        "-f",
        "lavfi",
        "-t",
        f"{target_duration:.6f}",
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=48000",
        "-filter_complex_threads",
        "1",
    ]

    ad_blur_hit = False
    if (
        getattr(cfg, "ad_skip_mode", "off") == "manual"
        and getattr(cfg, "ad_skip_action", "cut") == "blur"
        and getattr(cfg, "ad_skip_ranges", "")
    ):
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
    else:
        fc = f"[0:v]{','.join(base_filters)},format=yuv420p[vout]"

    audio_map = "1:a"
    if has_source_audio and cfg.video.orig_audio_volume > 0:
        af_parts.append("aformat=channel_layouts=stereo")
        fc += f";[0:a:0]{','.join(af_parts)}[source_a]"
        fc += ";[1:a][source_a]amix=inputs=2:duration=first:normalize=0[aout]"
        audio_map = "[aout]"
    cmd.extend(["-filter_complex", fc, "-map", "[vout]", "-map", audio_map])

    cmd.extend(
        [
            *_video_encode_args(crf=18, threads="2", fast=True),
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-t",
            f"{target_duration:.6f}",
            str(out_mp4),
        ]
    )
    _run_ffmpeg(cmd, cancel_event=cancel_event)


def _concat_parts(
    paths: List[Path],
    durations: List[float],
    output: Path,
    cancel_event: Optional[threading.Event],
    *,
    picture_only=False,
) -> None:
    if len(paths) == 1:
        shutil.copyfile(paths[0], output)
        return
    concat_list = output.with_suffix(".ffconcat")
    lines = []
    for path, duration in zip(paths, durations):
        escaped = path.resolve().as_posix().replace("'", "'\\''")
        lines.extend([f"file '{escaped}'", f"duration {duration:.6f}"])
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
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
            str(concat_list),
            *(["-copyts", "-map", "0:v:0", "-an", "-avoid_negative_ts", "disabled"] if picture_only else []),
            "-c",
            "copy",
            str(output),
        ],
        cancel_event=cancel_event,
    )


def _concat_with_xfade(
    paths: List[Path],
    durations: List[float],
    overlaps: List[float],
    output: Path,
    fps: int,
    cancel_event: Optional[threading.Event],
) -> None:
    """Apply fades where scheduled and preserve the same timeline at chunk boundaries."""
    if not any(overlaps):
        _concat_parts(paths, durations, output, cancel_event)
        return

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-filter_complex_threads", "1"]
    filters = []
    for idx, (path, duration) in enumerate(zip(paths, durations)):
        cmd.extend(["-i", str(path)])
        filters.extend(
            [
                f"[{idx}:v]setpts=PTS-STARTPTS,fps={fps}[cv{idx}]",
                f"[{idx}:a]atrim=duration={duration:.6f},asetpts=PTS-STARTPTS[ca{idx}]",
            ]
        )
    elapsed = durations[0]
    prev_v, prev_a = "cv0", "ca0"
    for idx, overlap in enumerate(overlaps, start=1):
        out_v, out_a = f"v{idx}", f"a{idx}"
        if overlap > 0:
            filters.extend(
                [
                    f"[{prev_v}][cv{idx}]xfade=transition=fade:duration={overlap:.6f}:offset={elapsed - overlap:.6f},fps={fps}[{out_v}]",
                    f"[{prev_a}][ca{idx}]acrossfade=d={overlap:.6f}[{out_a}]",
                ]
            )
        else:
            filters.extend(
                [
                    f"[{prev_v}][cv{idx}]concat=n=2:v=1:a=0,fps={fps}[{out_v}]",
                    f"[{prev_a}][ca{idx}]concat=n=2:v=0:a=1[{out_a}]",
                ]
            )
        elapsed += durations[idx] - overlap
        prev_v, prev_a = out_v, out_a
    frames = round(elapsed * fps)
    filters.append(
        f"[{prev_v}]tpad=stop_mode=clone:stop=2,trim=end_frame={frames},setsar=1,format=yuv420p[vgroup]"
    )
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[vgroup]",
            "-map",
            f"[{prev_a}]",
            *_video_encode_args(crf=20, threads="0", fast=True),
            "-c:a",
            "aac",
            "-ar",
            "48000",
            str(output),
        ]
    )
    _run_ffmpeg(cmd, cancel_event=cancel_event)


def _probe_streams(path: Path, cancel_event: Optional[threading.Event]) -> List[dict]:
    result = run_cancellable_subprocess(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,duration,codec_name,width,height,pix_fmt,r_frame_rate,nb_frames,profile,time_base,level,has_b_frames,extradata_hash,channels",
            "-show_data_hash", "sha256",
            "-of",
            "json",
            str(path),
        ],
        cancel_event=cancel_event,
        text=True,
        timeout=15,
    )
    return json.loads(result.stdout).get("streams", [])


def assemble_final_video(
    cfg: ReviewConfig,
    clips: List[HighlightClip],
    script: ReviewScript,
    subtitle_paths: Dict[str, Path],
    work_dir: Path,
    output_mp4: Path,
    cancel_event: Optional[threading.Event] = None,
    prepared_parts: Optional[List[Tuple[Path, float]]] = None,
) -> Path:
    """Cut compliant clips, add Intro/Outro CTA, mix enhanced OmniVoice + ducked movie audio + BGM, add subtitles, and run Visual QA."""
    import numpy as np
    import soundfile as sf

    check_cancelled(cancel_event)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    fps = cfg.video.fps
    intro_offset = review_intro_duration(cfg)
    body_duration = review_body_duration(cfg)
    outro_duration = cfg.target_duration_sec - body_duration - intro_offset

    audio_chunks = [np.zeros(round(intro_offset * 24000), dtype=np.float32)]
    for seg in script.segments:
        if not seg.audio_path:
            raise ValueError(f"Thiếu giọng đọc cho đoạn {seg.segment_id}.")
        arr, sr = sf.read(seg.audio_path, dtype="float32", always_2d=True)
        if sr != 24000 or not len(arr):
            raise ValueError(f"Giọng đọc đoạn {seg.segment_id} phải là WAV 24 kHz có âm thanh.")
        if cfg.edit_profile == "lucia_story_v1" and (not np.isfinite(arr).all() or float(np.max(np.abs(arr))) < .0002):
            raise ValueError(f"WAV câu {seg.segment_id} không có tín hiệu đọc hợp lệ. Tạo lại riêng câu này, không cần duyệt cảnh.")
        seg.actual_audio_sec = len(arr) / sr
        audio_chunks.append(arr.mean(axis=1))
    actual_body = sum(len(chunk) for chunk in audio_chunks[1:]) / 24000
    if cfg.duration_mode == "auto":
        body_duration = actual_body
    if abs(actual_body - body_duration) > max(0.06, 1 / fps):
        raise ValueError(
            f"Lời dẫn dài {actual_body:.2f}s, phần dựng cần {body_duration:.2f}s. Hãy tạo lại giọng đọc."
        )
    audio_chunks.append(np.zeros(round(outro_duration * 24000), dtype=np.float32))
    narration_wav = work_dir / "narration_full.wav"
    with sf.SoundFile(narration_wav, "w", samplerate=24000, channels=1, subtype="PCM_16") as voice_file:
        for chunk in audio_chunks:
            voice_file.write(chunk)
    audio_chunks.clear()

    body_video = work_dir / "body_video.mp4"
    if prepared_parts is not None:
        if not prepared_parts:
            raise ValueError("Timeline không có đoạn để ghép.")
        prepared_paths, durations = zip(*prepared_parts)
        _concat_parts(
            list(prepared_paths),
            list(durations),
            body_video,
            cancel_event,
            picture_only=not cfg.video.orig_audio_volume and not intro_offset and not outro_duration,
        )
        cut_body_duration = sum(durations)
    else:
        slices = plan_segment_clip_slices(
            script,
            clips,
            max_clip_sec=cfg.clips.max_clip_sec,
            min_gap_sec=cfg.clips.min_gap_sec,
            speed_factor=cfg.video.speed_factor,
            fps=fps,
            elastic_av_sync=cfg.elastic_av_sync,
        )
        clips_dir = work_dir / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)
        has_audio = any(
            stream["codec_type"] == "audio" for stream in _probe_streams(cfg.input_video, cancel_event)
        )

        group_size = 12
        fades = [
            math.floor(min(cfg.video.xfade_sec, dur / 3, slices[idx + 1][1] / 3) * fps + 1e-6) / fps
            if idx + 1 < len(slices) and (idx + 1) % group_size != 0
            else 0.0
            for idx, (_, dur) in enumerate(slices)
        ]

        def _cut_one(item):
            idx, ((clip, duration), overlap) = item
            check_cancelled(cancel_event)
            speed = 1.0
            if cfg.elastic_av_sync and clip.duration < duration * speed:
                speed = max(min(speed, 0.88), clip.duration / duration)
            part = clips_dir / f"part_{idx:04d}_c{clip.index}.mp4"
            _cut_normalized_clip(
                cfg.input_video,
                clip,
                duration + overlap,
                part,
                cfg,
                override_speed=speed,
                cancel_event=cancel_event,
                has_source_audio=has_audio,
            )
            return part, duration + overlap

        cut_items = list(enumerate(zip(slices, fades)))
        max_cut_workers = max(1, min(12, os.cpu_count() or 4, len(cut_items)))
        if max_cut_workers > 1:
            with ThreadPoolExecutor(max_workers=max_cut_workers) as pool:
                cut_results = list(pool.map(_cut_one, cut_items))
        else:
            cut_results = [_cut_one(it) for it in cut_items]
        part_paths = [p for p, _ in cut_results]
        part_durations = [d for _, d in cut_results]

        body_video = work_dir / "body_video.mp4"
        if any(fades):

            def _xfade_one(start: int):
                end = min(start + group_size, len(slices))
                group = clips_dir / f"group_{start:04d}.mp4"
                _concat_with_xfade(
                    part_paths[start:end],
                    part_durations[start:end],
                    fades[start : end - 1],
                    group,
                    fps,
                    cancel_event,
                )
                return group, sum(duration for _, duration in slices[start:end])

            starts = list(range(0, len(slices), group_size))
            if len(starts) > 1:
                with ThreadPoolExecutor(max_workers=min(4, len(starts))) as pool:
                    g_res = list(pool.map(_xfade_one, starts))
            else:
                g_res = [_xfade_one(s) for s in starts]
            groups = [g for g, _ in g_res]
            group_durations = [d for _, d in g_res]
            _concat_parts(groups, group_durations, body_video, cancel_event)
        else:
            _concat_parts(part_paths, part_durations, body_video, cancel_event)

        cut_body_duration = sum(duration for _, duration in slices)

    # Optional Intro Title Card & Outro CTA Card
    bookend_parts: List[Path] = []
    bookend_durations = []
    if cfg.video.intro_title_card:
        intro_mp4 = work_dir / "intro_card.mp4"
        _render_card_clip(
            cfg.movie_title.upper(),
            "REVIEW PHIM & PHÂN TÍCH CHI TIẾT",
            intro_offset,
            intro_mp4,
            cfg,
            cancel_event=cancel_event,
        )
        bookend_parts.append(intro_mp4)
        bookend_durations.append(intro_offset)

    bookend_parts.append(body_video)
    bookend_durations.append(cut_body_duration)

    if cfg.video.outro_cta_card:
        outro_mp4 = work_dir / "outro_cta.mp4"
        _render_card_clip(
            "CẢM ƠN BẠN ĐÃ XEM!",
            cfg.video.outro_cta_text,
            outro_duration,
            outro_mp4,
            cfg,
            accent_rgb=(250, 204, 21),
            cancel_event=cancel_event,
        )
        bookend_parts.append(outro_mp4)
        bookend_durations.append(outro_duration)

    merged_video = body_video
    if len(bookend_parts) > 1:
        merged_video = work_dir / "merged_video.mp4"
        _concat_parts(bookend_parts, bookend_durations, merged_video, cancel_event)

    # Final mix: video + burn-in ASS + enhanced voice + ducked orig audio + optional BGM + soft SRTs
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-filter_complex_threads",
        "0",
        "-i",
        str(merged_video),
        "-i",
        str(narration_wav),
    ]

    has_bgm = bool(cfg.video.bgm_path and Path(cfg.video.bgm_path).exists())
    if has_bgm:
        cmd.extend(["-stream_loop", "-1", "-i", str(cfg.video.bgm_path)])

    # SRT is a sidecar, never attach tracks from the source or generated SRT.
    enhance_key = getattr(cfg.video, "audio_enhance_preset", "clean_speech")
    enhance_af = AUDIO_ENHANCE_PRESETS.get(enhance_key, AUDIO_ENHANCE_PRESETS["clean_speech"])
    voice_prefix = (
        f"[1:a]aresample=48000:async=1:first_pts=0,{enhance_af},"
        if enhance_af != "anull"
        else "[1:a]aresample=48000:async=1:first_pts=0,"
    )

    if not cfg.video.orig_audio_volume and not has_bgm:
        # No source samples or AAC priming offsets enter the voice-only mix.
        fc_parts = [
            voice_prefix + "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[aout]"
        ]
    elif not cfg.video.orig_audio_volume:
        fc_parts = [
            f"{voice_prefix}asplit=2[voice_a][v_key]",
            f"[2:a]volume={cfg.video.bgm_volume},afade=t=in:d=1.5[bgm_raw]",
            "[bgm_raw][v_key]sidechaincompress=threshold=0.02:ratio=9:attack=200:release=500[bgm_duck]",
            "[voice_a][bgm_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[aout]",
        ]
    elif has_bgm:
        fc_parts = [
            f"[0:a]volume={cfg.video.orig_audio_volume}[orig_raw]",
            f"{voice_prefix}asplit=3[voice_a][v_key1][v_key2]",
            f"[2:a]volume={cfg.video.bgm_volume},afade=t=in:d=1.5[bgm_raw]",
            "[orig_raw][v_key1]sidechaincompress=threshold=0.02:ratio=8:attack=180:release=450[orig_duck]",
            "[bgm_raw][v_key2]sidechaincompress=threshold=0.02:ratio=9:attack=200:release=500[bgm_duck]",
            "[voice_a][orig_duck][bgm_duck]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[aout]",
        ]
    else:
        fc_parts = [
            f"[0:a]volume={cfg.video.orig_audio_volume}[orig_raw]",
            f"{voice_prefix}asplit=2[voice_a][v_key1]",
            "[orig_raw][v_key1]sidechaincompress=threshold=0.02:ratio=8:attack=180:release=450[orig_duck]",
            "[voice_a][orig_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[aout]",
        ]

    total_duration = intro_offset + actual_body + outro_duration
    copy_picture = prepared_parts is not None and not cfg.subtitles.burn_in and len(bookend_parts) == 1
    video_map = "0:v:0"
    if not copy_picture:
        fc_parts.append(f"[0:v]setpts=N/({fps}*TB),fps={fps},tpad=stop_mode=clone:stop=2[video_base]")
        video_map = "[video_base]"
    ass_path = subtitle_paths.get("_ass_burnin")
    if cfg.subtitles.burn_in and ass_path and ass_path.exists():
        escaped_ass = str(ass_path.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"'\''")
        fc_parts.append(f"[video_base]ass=filename='{escaped_ass}'[vout]")
        video_map = "[vout]"

    cmd.extend(["-filter_complex", ";".join(fc_parts)])
    cmd.extend(["-map", video_map, "-map", "[aout]"])

    cmd.extend(
        ["-c:v", "copy"] if copy_picture else _video_encode_args(threads="0", bitrate=cfg.video.video_bitrate)
    )
    cmd.extend(["-c:a", "aac", "-b:a", cfg.video.audio_bitrate])

    pending = output_mp4.with_suffix(".rendering.mp4")
    cmd.extend(["-t", f"{total_duration:.6f}", "-movflags", "+faststart", str(pending)])
    try:
        _run_ffmpeg(cmd, cancel_event=cancel_event)
        streams = _probe_streams(pending, cancel_event)
        durations = {
            stream["codec_type"]: float(stream["duration"])
            for stream in streams
            if stream["codec_type"] in ("video", "audio") and stream.get("duration") not in (None, "N/A")
        }
        tolerance = max(0.10, 2 / fps)
        if any(abs(durations.get(track, 0) - total_duration) > tolerance for track in ("video", "audio")):
            raise RuntimeError(
                f"Xuất video sai thời lượng. Mục tiêu {total_duration:.1f}s, "
                f"hình {durations.get('video', 0):.2f}s, tiếng {durations.get('audio', 0):.2f}s."
            )
        _safe_replace(pending, output_mp4)
    finally:
        try:
            pending.unlink(missing_ok=True)
        except OSError:
            pass

    if getattr(cfg.video, "run_visual_qa", True):
        qa = run_visual_qa(output_mp4, cfg.video.width, cfg.video.height)
        qa_path = output_mp4.with_suffix(".qa.json")
        qa_path.write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")

    return output_mp4
