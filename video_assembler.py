from __future__ import annotations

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

    # Subtle accent bar
    bar_w = int(w * 0.14)
    d.rounded_rectangle(
        [(w // 2 - bar_w // 2, int(h * 0.34)), (w // 2 + bar_w // 2, int(h * 0.34) + 8)],
        radius=4,
        fill=accent_rgb,
    )

    title_font = _load_font(int(min(w, h) * 0.065))
    sub_font = _load_font(int(min(w, h) * 0.032))

    # Center text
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
        ]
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
            # All unique clips already used (e.g. short source video): reuse segment's or ordered compliant clips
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

        # If narration still exceeds total unique clip pool, cycle compliant clips (each <=14s)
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
    """Cut a single <=14s clip with optional delogo, hardsub blur, Ken Burns, speed & pitch shift."""
    speed = float(override_speed if override_speed is not None else cfg.video.speed_factor)
    # Ensure raw source cut NEVER exceeds 14.0s even when speed > 1.0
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
        br = getattr(cfg.video, "color_brightness", 0.0)
        ct = getattr(cfg.video, "color_contrast", 1.04)
        st = getattr(cfg.video, "color_saturation", 1.08)
        sh = getattr(cfg.video, "color_sharpness", 0.35)
        base_filters.append(f"eq=brightness={br:.3f}:contrast={ct:.3f}:saturation={st:.3f}")
        if sh > 0.02:
            base_filters.append(f"unsharp=5:5:{sh:.2f}")
        if getattr(cfg.video, "color_vignette", False):
            base_filters.append("vignette=PI/5")

    if cfg.video.ken_burns:
        # Subtle 1.00 -> 1.06 smooth zoom while preserving full-bleed resolution
        n_frames = max(30, int(safe_source_dur * fps))
        base_filters.append(
            f"scale={int(w*1.1)}:{int(h*1.1)}:force_original_aspect_ratio=increase,"
            f"zoompan=z='1+0.06*(on/{n_frames})':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
        )
    elif cfg.video.crop_remove_hardsub or h > w:
        # Full-bleed scale+crop removes black bars after bottom hardsub crop (ideal for YouTube & TikTok)
        base_filters.append(
            f"scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},fps={fps}"
        )
    else:
        base_filters.append(
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,fps={fps}"
        )

    if abs(speed - 1.0) > 1e-3:
        base_filters.append(f"setpts=PTS/{speed:.4f}")

    # Audio filter chain (speed + pitch shift)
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
) -> None:
    """Concatenate clips with smooth xfade video + acrossfade audio transitions."""
    if len(clip_paths) == 1 or xfade_sec <= 0.0:
        raise ValueError("Use standard concat for single clip or xfade_sec <= 0")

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
    """Cut compliant clips, add Intro/Outro CTA, mix OmniVoice + ducked movie audio + BGM, and add subtitles."""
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

    has_xfade = cfg.video.xfade_sec > 0.0 and 1 < len(slices) <= 40
    for idx, (clip, dur) in enumerate(slices, start=1):
        check_cancelled(cancel_event)
        part_mp4 = clips_dir / f"part_{idx:04d}_c{clip.index}.mp4"
        cut_dur = min(14.0, dur + cfg.video.xfade_sec) if (has_xfade and idx < len(slices)) else dur
        eff_spd = cfg.video.speed_factor
        if getattr(cfg, "elastic_av_sync", True) and dur > 0.5:
            ratio = (clip.duration / dur)
            if 0.85 <= ratio <= 1.15 and abs(ratio - cfg.video.speed_factor) <= 0.12:
                eff_spd = max(0.88, min(1.18, ratio))
        _cut_normalized_clip(cfg.input_video, clip, cut_dur, part_mp4, cfg, override_speed=eff_spd)
        part_paths.append(part_mp4)
        part_durations.append(cut_dur)

    # Merge highlight clips (xfade or fast concat)
    body_video = work_dir / "body_video.mp4"
    if cfg.video.xfade_sec > 0.0 and 1 < len(part_paths) <= 40:
        _concat_with_xfade(part_paths, part_durations, cfg.video.xfade_sec, body_video)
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
            ]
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
            ]
        )

    # Verify narration WAVs and match intro silence sample_rate/channels to prevent 4x pitch bug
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
            ]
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
                ]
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
        ]
    )

    # Final mix: video + burn-in ASS + ducked orig audio + OmniVoice + optional BGM + soft SRTs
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

    fc_parts = [
        f"[0:a]volume={cfg.video.orig_audio_volume}[orig_a]",
        "[1:a]volume=1.0[voice_a]",
    ]
    if has_bgm:
        fc_parts.append(f"[2:a]volume={cfg.video.bgm_volume}[bgm_a]")
        fc_parts.append(
            "[orig_a][voice_a][bgm_a]amix=inputs=3:duration=first:dropout_transition=2,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
    else:
        fc_parts.append(
            "[orig_a][voice_a]amix=inputs=2:duration=first:dropout_transition=2,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )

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
            "medium",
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
    return output_mp4
