"""R9. Edge suggestions never authorize trimming. Keep all source times in seconds."""
from __future__ import annotations

import re
from typing import Any

TRIM_POLICY_VERSION = "774.9-confirm"
TRIM_MODES = ("skip", "manual", "ai")


def parse_timestamp(value: Any) -> float:
    """Parse seconds (90, '90.5'), MM:SS ('01:30'), or HH:MM:SS ('00:01:30') to float seconds."""
    import math
    raw = str(value).strip()
    if not re.fullmatch(r"(?:[0-9]{1,5}:)?(?:[0-9]{1,5}:)?[0-9]+(?:\.[0-9]{1,3})?", raw):
        raise ValueError("Nhập giây, MM:SS hoặc HH:MM:SS.mmm. Không bỏ trống.")
    parts=raw.split(":")
    if len(parts)>1 and not re.fullmatch(r"[0-5][0-9](?:\.[0-9]{1,3})?",parts[-1]):
        raise ValueError("Giây phải từ 00 đến 59.")
    if len(parts)==3 and not re.fullmatch("[0-5][0-9]",parts[-2]):
        raise ValueError("Phút phải từ 00 đến 59.")
    total=sum(float(x)*60**i for i,x in enumerate(reversed(parts)))
    if not math.isfinite(total):
        raise ValueError("Thời gian không hợp lệ.")
    return round(total,3)


def format_timestamp(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    total_int = int(round(sec))
    hh = total_int // 3600
    mm = (total_int % 3600) // 60
    ss = total_int % 60
    if hh > 0:
        return f"{hh:02d}:{mm:02d}:{ss:02d}"
    return f"{mm:02d}:{ss:02d}"


def merge_zones(zones: list[tuple[float, float]] | list[list[float]]) -> list[list[float]]:
    cleaned = sorted(
        (float(z[0]), float(z[1]))
        for z in zones
        if len(z) >= 2 and float(z[1]) > float(z[0])
    )
    if not cleaned:
        return []
    merged: list[list[float]] = [[cleaned[0][0], cleaned[0][1]]]
    for a, b in cleaned[1:]:
        if a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [[round(a, 6), round(b, 6)] for a, b in merged]


def kept_ranges_from_zones(total_duration: float, zones: list[list[float]]) -> list[list[float]]:
    dur = max(0.0, float(total_duration))
    if dur <= 0:
        return []
    cur = [[0.0, dur]]
    for ca, cb in merge_zones(zones):
        nxt: list[list[float]] = []
        for a, b in cur:
            if cb <= a or ca >= b:
                nxt.append([a, b])
            else:
                if ca > a:
                    nxt.append([round(a, 6), round(ca, 6)])
                if cb < b:
                    nxt.append([round(cb, 6), round(b, 6)])
        cur = nxt
    return cur


def normalize_trim_mode(mode: Any) -> str:
    m = str(mode or "skip").strip().lower()
    if m in ("skip", "none", "off", "bo_qua", "bỏ qua"):
        return "skip"
    if m in ("manual", "thu_cong", "thủ công"):
        return "manual"
    if m in ("ai", "auto", "ai_auto", "tự động"):
        return "ai"
    return "skip"


def build_manual_zones(cfg: dict[str, Any], total_duration: float) -> list[list[float]]:
    dur = float(total_duration)
    if dur <= 0:
        raise ValueError("Thời lượng video không hợp lệ.")
    raw_zones: list[tuple[float, float]] = []

    if cfg.get("cut_head_s") not in (None, ""):
        head = parse_timestamp(cfg["cut_head_s"])
        if head > dur:
            raise ValueError(f"Số giây cắt đầu ({head:.1f}s) vượt thời lượng phim ({dur:.1f}s).")
        if head > 0:
            raw_zones.append((0.0, head))

    if cfg.get("cut_tail_s") not in (None, ""):
        tail = parse_timestamp(cfg["cut_tail_s"])
        if tail > dur:
            raise ValueError(f"Số giây cắt cuối ({tail:.1f}s) vượt thời lượng phim ({dur:.1f}s).")
        if tail > 0:
            raw_zones.append((dur - tail, dur))

    if cfg.get("keep_start") not in (None, ""):
        ks = parse_timestamp(cfg["keep_start"])
        if ks >= dur:
            raise ValueError(f"Điểm bắt đầu giữ ({ks:.1f}s) phải nhỏ hơn thời lượng phim ({dur:.1f}s).")
        if ks > 0:
            raw_zones.append((0.0, ks))

    if cfg.get("keep_end") not in (None, ""):
        ke = parse_timestamp(cfg["keep_end"])
        if ke <= 0 or ke > dur:
            raise ValueError(f"Điểm kết thúc giữ ({ke:.1f}s) phải nằm trong (0, {dur:.1f}s].")
        if ke < dur:
            raw_zones.append((ke, dur))

    for idx, item in enumerate(cfg.get("remove_ranges") or []):
        if isinstance(item, dict):
            a = parse_timestamp(item.get("start", item.get("a")))
            b = parse_timestamp(item.get("end", item.get("b")))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            a = parse_timestamp(item[0])
            b = parse_timestamp(item[1])
        else:
            raise ValueError(f"Khoảng cắt thủ công #{idx + 1} không hợp lệ.")
        if a >= b:
            raise ValueError(f"Khoảng cắt #{idx + 1}: điểm bắt đầu ({a:.1f}s) phải nhỏ hơn kết thúc ({b:.1f}s).")
        if b > dur:
            raise ValueError(f"Khoảng cắt #{idx + 1}: điểm kết thúc ({b:.1f}s) vượt thời lượng phim ({dur:.1f}s).")
        raw_zones.append((a, b))

    merged = merge_zones(raw_zones)
    cut_sec = sum(b - a for a, b in merged)
    if cut_sec >= dur or (cut_sec >= dur - 0.5 and not cfg.get("confirmed")):
        raise ValueError(f"Thiết lập cắt thủ công loại bỏ gần như toàn bộ phim ({cut_sec:.1f}s / {dur:.1f}s).")
    return merged


def build_trim_plan(
    mode: Any,
    total_duration: float,
    manual_cfg: dict[str, Any] | None = None,
    ai_zones: list[list[float]] | None = None,
    ai_error: str = "",
) -> dict[str, Any]:
    """Compute final Step 2 trim plan obeying R4 mode precedence."""
    dur = max(0.0, float(total_duration))
    norm_mode = normalize_trim_mode(mode)
    warnings: list[dict[str, Any]] = []
    zones: list[list[float]] = []

    if norm_mode == "skip":
        # Mode A (default): keep 100%, never use AI or cached zones
        zones = []
    elif norm_mode == "manual":
        zones = build_manual_zones(manual_cfg or {}, dur)
    elif norm_mode == "ai":
        if ai_error:
            warnings.append({
                "code": "STEP2_AI_FALLBACK_KEEP_ALL",
                "message": f"AI Bước 2 gặp lỗi ({ai_error}); tự động giữ nguyên 100% phim để không dừng pipeline.",
            })
            zones = []
        else:
            from coverage774 import enforce_cut_safety
            _, safety_warns = enforce_cut_safety(list(ai_zones or []), dur)
            warnings.extend(safety_warns)

    kept_ranges = kept_ranges_from_zones(dur, zones)
    cut_sec = sum(b - a for a, b in zones)
    kept_sec = max(0.0, dur - cut_sec)

    return {
        "policy_version": TRIM_POLICY_VERSION,
        "mode": norm_mode,
        "zones": zones,
        "total_duration": round(dur, 6),
        "cut_seconds": round(cut_sec, 6),
        "kept_seconds": round(kept_sec, 6),
        "kept_ranges": kept_ranges,
        "confirmed": norm_mode in ("skip", "manual") and (manual_cfg or {}).get("confirmed") is True and all((manual_cfg or {}).get(k) not in ("",None) for k in ("cut_head_s","cut_tail_s")),
        "warnings": warnings,
    }


def separate_subtitle_layers(
    original_cues: list[dict[str, Any]],
    *,
    translated_cues: list[dict[str, Any]] | None = None,
    normalized_cues: list[dict[str, Any]] | None = None,
    kept_cues: list[dict[str, Any]] | None = None,
    cut_zones: list[list[float]] | None = None,
) -> dict[str, Any]:
    """Keep all 4 subtitle layers separate so trimming never overwrites original cues."""
    orig = list(original_cues or [])
    trans = list(translated_cues) if translated_cues is not None else list(orig)
    norm = list(normalized_cues) if normalized_cues is not None else list(trans)
    if kept_cues is not None:
        kept = list(kept_cues)
    else:
        cuts = merge_zones(cut_zones or [])
        kept = []
        for cue in norm:
            try:
                cs = float(cue.get("start", 0.0) or 0.0)
                ce = float(cue.get("end", cs) or cs)
            except (ValueError, TypeError):
                continue
            from coverage774 import _subtract_intervals
            for a,b in _subtract_intervals((cs, ce), cuts):
                if b>a:
                    kept.append(dict(cue,start=a,end=b))
    return {
        "original_cues": orig,
        "translated_cues": trans,
        "normalized_cues": norm,
        "kept_cues": kept,
        "counts": {
            "original": len(orig),
            "translated": len(trans),
            "normalized": len(norm),
            "kept": len(kept),
        },
    }


def diagnose_missing_head(
    cues: list[dict[str, Any]],
    total_duration: float,
    *,
    head_gap_threshold: float = 45.0,
) -> dict[str, Any]:
    """Detect late-starting subtitle lists (e.g. first cue at 03:59) so Step 1 can recover missing speech."""
    if not cues:
        return {
            "missing_head": bool(total_duration > head_gap_threshold),
            "first_cue_start": None,
            "first_cue_label": None,
            "gap_seconds": round(max(0.0, float(total_duration)), 3),
            "action": "CHECK_AUDIO_AND_RETRANSCRIBE_HEAD" if total_duration > head_gap_threshold else "OK",
            "message": "Không có phụ đề nào; cần kiểm tra âm thanh và chạy Whisper Vulkan hoặc giữ hình để AI Vision phân tích.",
        }
    first_start = min(float(c.get("start", 0.0) or 0.0) for c in cues)
    missing = first_start > head_gap_threshold
    return {
        "missing_head": missing,
        "first_cue_start": round(first_start, 3),
        "first_cue_label": format_timestamp(first_start),
        "gap_seconds": round(first_start, 3),
        "action": "RETRANSCRIBE_OR_KEEP_VISUAL_HEAD" if missing else "OK",
        "message": (
            f"Phụ đề đầu tiên xuất hiện muộn tại {format_timestamp(first_start)} ({first_start:.1f}s). "
            "Cần kiểm tra lời thoại đoạn đầu để nhận dạng bổ sung nếu thiếu, hoặc giữ hình ảnh nếu là cảnh không thoại."
            if missing
            else f"Phụ đề bắt đầu hợp lệ tại {format_timestamp(first_start)}."
        ),
    }


def probe_audio_mean_db(video_path: str, start_s: float, end_s: float) -> float | None:
    """Measure mean audio volume (dB) for [start_s, end_s] using FFmpeg volumedetect."""
    import subprocess
    dur = max(0.1, float(end_s) - float(start_s))
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-nostats",
                "-ss", f"{max(0.0, float(start_s)):.3f}",
                "-t", f"{dur:.3f}",
                "-i", str(video_path),
                "-vn", "-af", "volumedetect",
                "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=30,
        )
        m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", proc.stderr or "")
        if m:
            return float(m.group(1))
        if "inf dB" in (proc.stderr or "").lower():
            return -99.0
    except Exception:
        return None
    return None


def recover_missing_head_audio(
    video_path: str,
    cues: list[dict[str, Any]],
    total_duration: float,
    *,
    whisper_fn: Any = None,
    head_gap_threshold: float = 45.0,
    silence_db_threshold: float = -42.0,
) -> dict[str, Any]:
    """Check audio energy in missing head gap; run targeted ASR ONLY for that gap if speech/audio exists."""
    diag = diagnose_missing_head(cues, total_duration, head_gap_threshold=head_gap_threshold)
    if not diag.get("missing_head"):
        return {**diag, "recovered": False, "audio_mean_db": None, "added_cues": 0, "cues": list(cues or [])}

    gap_end = float(diag["first_cue_start"] if diag["first_cue_start"] is not None else total_duration)
    mean_db = probe_audio_mean_db(video_path, 0.0, gap_end) if video_path else None
    has_audio = mean_db is not None and mean_db > silence_db_threshold

    if not has_audio:
        return {
            **diag,
            "recovered": False,
            "audio_mean_db": mean_db,
            "has_audio": False,
            "added_cues": 0,
            "action": "KEEP_VISUAL_NO_SPEECH",
            "message": f"Đoạn đầu 00:00–{format_timestamp(gap_end)} gần như im lặng ({mean_db} dB). Giữ hình ảnh để AI Vision phân tích.",
            "cues": list(cues or []),
        }

    if whisper_fn is None:
        return {
            **diag,
            "recovered": False,
            "audio_mean_db": mean_db,
            "has_audio": True,
            "added_cues": 0,
            "action": "NEEDS_TARGETED_WHISPER_HEAD",
            "message": f"Phát hiện âm thanh đoạn đầu ({mean_db:.1f} dB) trong 00:00–{format_timestamp(gap_end)}. Cần chạy Whisper bổ sung riêng đoạn này.",
            "cues": list(cues or []),
        }

    head_cues = list(whisper_fn(video_path, 0.0, gap_end) or [])
    merged = sorted(
        list(head_cues) + list(cues or []),
        key=lambda c: (float(c.get("start", 0.0) or 0.0), float(c.get("end", 0.0) or 0.0)),
    )
    return {
        **diag,
        "recovered": len(head_cues) > 0,
        "audio_mean_db": mean_db,
        "has_audio": True,
        "added_cues": len(head_cues),
        "action": "RECOVERED_TARGETED_HEAD" if head_cues else "NO_SPEECH_FOUND_IN_HEAD",
        "message": f"Đã nhận dạng bổ sung {len(head_cues)} câu thoại đoạn đầu 00:00–{format_timestamp(gap_end)} (không chạy lại toàn phim).",
        "cues": merged,
    }


def detect_non_silent_segments(video_path: str, start_s: float, end_s: float, *, noise_db: str = "-38dB", min_silence_d: float = 0.8) -> list[tuple[float, float]]:
    """Lightweight FFmpeg VAD (silencedetect) returning active non-silent segments inside [start_s, end_s]."""
    import subprocess
    dur = max(0.2, float(end_s) - float(start_s))
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-nostats",
                "-ss", f"{max(0.0, float(start_s)):.3f}",
                "-t", f"{dur:.3f}",
                "-i", str(video_path),
                "-vn", "-af", f"silencedetect=noise={noise_db}:d={min_silence_d}",
                "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=45,
        )
        stderr = proc.stderr or ""
        s_starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", stderr)]
        s_ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", stderr)]
        silences: list[tuple[float, float]] = []
        for idx, st in enumerate(s_starts):
            en = s_ends[idx] if idx < len(s_ends) else dur
            if en > st:
                silences.append((st, en))
        # Invert silences to get active segments
        active: list[tuple[float, float]] = []
        cursor = 0.0
        for st, en in sorted(silences):
            if st - cursor >= 0.5:
                active.append((round(start_s + cursor, 3), round(start_s + st, 3)))
            cursor = max(cursor, en)
        if dur - cursor >= 0.5:
            active.append((round(start_s + cursor, 3), round(start_s + dur, 3)))
        return active
    except Exception:
        return []


def find_subtitle_gaps(cues: list[dict[str, Any]], total_duration: float, *, min_gap_s: float = 45.0) -> list[dict[str, Any]]:
    """Detect missing subtitle gaps at HEAD, MIDDLE, and TAIL of a film."""
    dur = max(0.0, float(total_duration))
    if dur <= 0:
        return []
    ordered = sorted(
        (float(c.get("start", 0.0) or 0.0), float(c.get("end", 0.0) or 0.0))
        for c in (cues or [])
        if float(c.get("end", 0.0) or 0.0) > float(c.get("start", 0.0) or 0.0)
    )
    gaps: list[dict[str, Any]] = []
    if not ordered:
        if dur >= min_gap_s:
            gaps.append({"position": "full", "start": 0.0, "end": round(dur, 3), "duration_s": round(dur, 3)})
        return gaps

    # Head gap
    if ordered[0][0] >= min_gap_s:
        gaps.append({"position": "head", "start": 0.0, "end": round(ordered[0][0], 3), "duration_s": round(ordered[0][0], 3)})

    # Middle gaps
    cursor_end = ordered[0][1]
    for s, e in ordered[1:]:
        if s - cursor_end >= min_gap_s:
            gaps.append({"position": "middle", "start": round(cursor_end, 3), "end": round(s, 3), "duration_s": round(s - cursor_end, 3)})
        cursor_end = max(cursor_end, e)

    # Tail gap
    if dur - cursor_end >= min_gap_s:
        gaps.append({"position": "tail", "start": round(cursor_end, 3), "end": round(dur, 3), "duration_s": round(dur - cursor_end, 3)})
    return gaps


_SILERO_CACHE = {"model": None, "utils": None, "failed": False}


def _extract_pcm16k_wav(video_path: str, start_s: float, end_s: float, out_wav: str) -> tuple[bool, str]:
    import subprocess
    dur = max(0.25, float(end_s) - float(start_s))
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{max(0.0, float(start_s)):.3f}",
                "-t", f"{dur:.3f}",
                "-i", str(video_path),
                "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                str(out_wav),
            ],
            check=True, timeout=60, capture_output=True,
        )
        return True, ""
    except subprocess.CalledProcessError as exc:
        err = (exc.stderr or b"").decode("utf-8", "replace").strip()[:220]
        return False, f"ffmpeg_error: {err or exc}"
    except FileNotFoundError:
        return False, "ffmpeg_error: ffmpeg not installed"
    except Exception as exc:
        return False, f"ffmpeg_error: {exc}"


def _read_wav_pcm(wav_path: str):
    import wave, numpy as np
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n = wf.getnframes()
        raw = wf.readframes(n)
    pcm_i16 = np.frombuffer(raw, dtype="<i2")
    pcm_f32 = (pcm_i16.astype(np.float32) / 32768.0) if len(pcm_i16) else np.zeros(0, dtype=np.float32)
    return pcm_i16, pcm_f32, sr


def _detect_vad_backend() -> tuple[str, bool]:
    """Return (backend_name, is_true_speech_vad) in priority order:
    1. silero_vad (offline, cached once)
    2. webrtcvad
    3. ffmpeg_silencedetect (audio energy only — NOT speech detection)
    """
    if not _SILERO_CACHE["failed"]:
        try:
            import silero_vad  # noqa: F401
            return "silero_vad", True
        except Exception:
            _SILERO_CACHE["failed"] = True
    try:
        from faster_whisper.vad import get_vad_model
        get_vad_model()
        return "silero_vad",True
    except Exception:
        pass
    try:
        import webrtcvad  # noqa: F401
        return "webrtcvad", True
    except Exception:
        pass
    return "ffmpeg_silencedetect", False


import threading
_silero_lock = threading.Lock()

def _run_silero_vad(*args):
    with _silero_lock:
        return _silero_serial(*args)

def _silero_serial(pcm_f32, sr: int, offset_s: float) -> list[dict[str, float]]:
    if _SILERO_CACHE["failed"]:
        from faster_whisper.vad import get_speech_timestamps,VadOptions
        ts=get_speech_timestamps(pcm_f32,VadOptions(min_speech_duration_ms=200,min_silence_duration_ms=450,speech_pad_ms=120))
        return [dict(start=round(offset_s+x["start"]/sr,3),end=round(offset_s+x["end"]/sr,3)) for x in ts]
    import torch
    import silero_vad
    if _SILERO_CACHE["model"] is None:
        _SILERO_CACHE["model"] = silero_vad.load_silero_vad()
    model = _SILERO_CACHE["model"]
    wav_t = torch.from_numpy(pcm_f32)
    ts = silero_vad.get_speech_timestamps(wav_t, model, sampling_rate=sr, return_seconds=True)
    return [
        {"start": round(offset_s + float(x["start"]), 3), "end": round(offset_s + float(x["end"]), 3)}
        for x in (ts or [])
        if float(x["end"]) > float(x["start"])
    ]


def _run_webrtcvad(pcm_i16, sr: int, offset_s: float, aggressiveness: int = 2) -> list[dict[str, float]]:
    import webrtcvad
    vad = webrtcvad.Vad(aggressiveness)
    frame_ms = 30
    frame_len = int(sr * frame_ms / 1000)
    raw = pcm_i16.tobytes()
    stride = frame_len * 2
    segments: list[dict[str, float]] = []
    cur_start = None
    for i in range(0, len(raw) - stride + 1, stride):
        frame = raw[i : i + stride]
        t = offset_s + (i / 2) / sr
        if vad.is_speech(frame, sr):
            if cur_start is None:
                cur_start = t
        else:
            if cur_start is not None:
                segments.append({"start": round(cur_start, 3), "end": round(t, 3)})
                cur_start = None
    if cur_start is not None:
        segments.append({"start": round(cur_start, 3), "end": round(offset_s + len(pcm_i16) / sr, 3)})
    return segments


def detect_speech_segments(video_path: str, start_s: float, end_s: float) -> dict[str, Any]:
    """Run the actually selected VAD backend. Never claims Silero/WebRTC when falling back."""
    import tempfile
    from pathlib import Path as _P

    backend, is_speech_vad = _detect_vad_backend()
    if backend == "ffmpeg_silencedetect":
        segs = detect_non_silent_segments(video_path, start_s, end_s)
        return {
            "backend": "ffmpeg_silencedetect",
            "is_speech_vad": False,
            "detection_mode": "audio_energy_only",
            "note": "FFmpeg silencedetect chỉ phát hiện âm thanh, không phân biệt lời thoại với nhạc/hiệu ứng.",
            "segments": segs,
            "error": "",
        }

    with tempfile.TemporaryDirectory(prefix="vad774_") as td:
        wav = _P(td) / "seg_16k.wav"
        ok, err = _extract_pcm16k_wav(video_path, start_s, end_s, str(wav))
        if not ok:
            return {
                "backend": backend,
                "is_speech_vad": is_speech_vad,
                "detection_mode": "speech_vad",
                "note": "",
                "segments": [],
                "error": err,
            }
        pcm_i16, pcm_f32, sr = _read_wav_pcm(str(wav))
        if len(pcm_i16) == 0:
            return {
                "backend": backend,
                "is_speech_vad": is_speech_vad,
                "detection_mode": "speech_vad",
                "note": "",
                "segments": [],
                "error": "FFmpeg trả âm thanh rỗng.",
            }
        try:
            if backend == "silero_vad":
                segs = _run_silero_vad(pcm_f32, sr, float(start_s))
            else:
                segs = _run_webrtcvad(pcm_i16, sr, float(start_s))
            return {
                "backend": backend,
                "is_speech_vad": True,
                "detection_mode": "speech_vad",
                "note": "",
                "segments": segs,
                "error": "",
            }
        except Exception as exc:
            # Honest fallback to ffmpeg_silencedetect with explicit warning
            segs = detect_non_silent_segments(video_path, start_s, end_s)
            return {
                "backend": "ffmpeg_silencedetect",
                "is_speech_vad": False,
                "detection_mode": "audio_energy_only",
                "note": f"Fallback từ {backend} ({exc}); FFmpeg silencedetect chỉ phát hiện âm thanh.",
                "segments": segs,
                "error": "",
            }


def default_whisper_vulkan_segment(
    video_path: str,
    start_s: float,
    end_s: float,
    *,
    language: str = "vi",
    stop: Any = None,
    cpu_model: str = "large-v3-turbo",
) -> dict[str, Any]:
    """Extract ONLY [start_s, end_s] to 16kHz mono WAV and invoke asr773.invoke(pcm, lang, quality, stop).

    Returns a structured dict distinguishing:
    ok | no_speech | whisper_not_installed | gpu_error | ffmpeg_error | whisper_error
    """
    import tempfile
    from pathlib import Path as _P

    try:
        import asr773
    except Exception as exc:
        return {"status": "whisper_not_installed", "cues": [], "error": f"Không import được asr773: {exc}"}

    exe, model, _vad, _gpu, why = asr773.settings()
    with tempfile.TemporaryDirectory(prefix="gap_vk_") as td:
        wav = _P(td) / "gap_16k.wav"
        ok, ff_err = _extract_pcm16k_wav(video_path, start_s, end_s, str(wav))
        if not ok:
            return {"status": "ffmpeg_error", "cues": [], "error": ff_err}
        try:
            _pcm_i16, pcm_f32, _sr = _read_wav_pcm(str(wav))
            if len(pcm_f32) == 0:
                return {"status":"ffmpeg_error","cues":[],"error":"FFmpeg trả âm thanh rỗng."}
            try:
                if why:raise asr773.DeviceError(why)
                rows,detected_lang,gpu_name=asr773.invoke(pcm_f32,language,"accurate",stop)
            except asr773.DeviceError as problem:
                from config import check_cancelled
                from faster_whisper import WhisperModel
                from script_generator import _subtitle_whisper_engine,_ASR_LOCK
                check_cancelled(stop)
                with _ASR_LOCK:
                    try:
                        engine=_subtitle_whisper_engine(WhisperModel,cpu_model,"cpu","accurate",force_local=True)
                    except Exception:
                        return dict(status="whisper_not_installed",cues=[],error=f"{problem} · chưa nạp được model CPU {cpu_model} offline")
                    segs,details=engine.transcribe(pcm_f32,language=None if language=="auto" else language,beam_size=3)
                    rows=[]
                    for seg in segs:
                        check_cancelled(stop)
                        rows.append(dict(start=seg.start,end=seg.end,text=seg.text))
                    detected_lang,gpu_name=details.language,"CPU "+cpu_model
                asr773.log(f"Khôi phục {start_s:.3f}–{end_s:.3f}s · {gpu_name}")
        except asr773.DeviceError as exc:
            return {"status": "gpu_error", "cues": [], "error": str(exc)}
        except Exception as exc:
            from config import check_cancelled
            check_cancelled(stop)
            return {"status": "whisper_error", "cues": [], "error": str(exc)}

    out = []
    for r in (rows or []):
        s = float(r.get("start", 0.0) or 0.0) + float(start_s)
        e = min(float(end_s),float(r.get("end") or 0) + float(start_s))
        s = max(float(start_s),s)
        text = str(r.get("text") or "").strip()
        if text and e > s:
            out.append({"start": round(s, 3), "end": round(e, 3), "text": text, "recovered774": True})
    return {
        "status": "ok" if out else "no_speech",
        "cues": out,
        "language": detected_lang,
        "gpu": gpu_name,
        "error": "",
    }


def recover_all_subtitle_gaps(
    video_path: str,
    cues: list[dict[str, Any]],
    total_duration: float,
    *,
    whisper_fn: Any = None,
    min_gap_s: float = 8.0,
) -> dict[str, Any]:
    """Detect and recover missing subtitle gaps across HEAD, MIDDLE, and TAIL of the entire film.

    Uses the actually selected VAD backend (silero_vad -> webrtcvad -> ffmpeg_silencedetect).
    Distinguishes no_speech, speech_missing_sub, whisper_error, whisper_not_installed, gpu_error, ffmpeg_error.
    """
    vad_backend, is_speech_vad = _detect_vad_backend()
    gaps = find_subtitle_gaps(cues, total_duration, min_gap_s=min_gap_s)
    if not gaps:
        return {
            "missing_head": False,
            "vad_backend": vad_backend,
            "is_speech_vad": is_speech_vad,
            "gaps_found": 0,
            "gaps_recovered": 0,
            "added_cues": 0,
            "all_gaps774": [],
            "errors": [],
            "cues": list(cues or []),
            "recovered": False,
            "action": "OK",
            "message": "Phụ đề phủ kín, không phát hiện khoảng thiếu.",
        }

    recovered_cues: list[dict[str, Any]] = []
    gaps_recovered = 0
    gap_reports: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    actual_backends: set[str] = set()

    for g in gaps:
        gs, ge = float(g["start"]), float(g["end"])
        vad_res = detect_speech_segments(video_path, gs, ge) if video_path else {
            "backend": vad_backend, "is_speech_vad": is_speech_vad, "detection_mode": "none", "segments": [], "error": ""
        }
        actual_backends.add(vad_res["backend"])
        rep = dict(
            g,
            vad_backend=vad_res["backend"],
            is_speech_vad=vad_res["is_speech_vad"],
            detection_mode=vad_res["detection_mode"],
            active_segments=len(vad_res["segments"]),
            recovered=False,
            added_cues=0,
        )
        if vad_res.get("error"):
            rep["action"] = "FFMPEG_ERROR"
            rep["error"] = vad_res["error"]
            errors.append({"gap": g, "status": "ffmpeg_error", "error": vad_res["error"]})
            gap_reports.append(rep)
            continue
        if not vad_res["segments"] and not vad_res["is_speech_vad"]:
            errors.append({"gap":g,"status":"vad_unavailable","error":"Chưa có bằng chứng VAD."})
            rep["action"]="VAD_UNAVAILABLE"
            gap_reports.append(rep)
            continue
        if not vad_res["segments"]:
            rep["action"] = "KEEP_VISUAL_NO_SPEECH"
            gap_reports.append(rep)
            continue
        if whisper_fn is None:
            rep["action"] = "NEEDS_TARGETED_WHISPER"
            gap_reports.append(rep)
            continue

        if not vad_res["is_speech_vad"] and getattr(whisper_fn,"__name__","") in ("whisper_gap","default_whisper_vulkan_segment"):
            rep.update(action="VAD_UNAVAILABLE")
            errors.append({"gap":g,"status":"vad_unavailable"})
            gap_reports.append(rep)
            continue
        # Decode only speech clusters in long gaps, with phoneme padding.
        clusters=[]
        for segment in vad_res["segments"]:
            left,right=max(gs,segment["start"]-.35),min(ge,segment["end"]+.35)
            if clusters and left-clusters[-1][1] < 1.2:
                clusters[-1][1]=max(right,clusters[-1][1])
            else:
                clusters.append([left,right])
        if ge-gs <= 6:
            clusters=[[gs,ge]]
        raw_res=[]
        for left,right in clusters:
            result=whisper_fn(video_path,left,right)
            if isinstance(result,dict) and result.get("status") not in (None,"ok","no_speech"):
                raw_res=result
                break
            raw_res.extend((result.get("cues") if isinstance(result,dict) else result) or [])
        if isinstance(raw_res, dict):
            w_status = raw_res.get("status", "ok" if raw_res.get("cues") else "no_speech")
            new_rows = list(raw_res.get("cues") or [])
            if w_status not in ("ok","no_speech"):
                rep["action"] = w_status.upper()
                rep["error"] = raw_res.get("error", "")
                errors.append({"gap": g, "status": w_status, "error": raw_res.get("error", "")})
                gap_reports.append(rep)
                continue
        else:
            new_rows = list(raw_res or [])

        if new_rows:
            recovered_cues.extend(new_rows)
            gaps_recovered += 1
            rep["recovered"] = True
            rep["added_cues"] = len(new_rows)
            rep["action"] = "RECOVERED_TARGETED_GAP"
        else:
            rep["action"] = "NO_SPEECH_FOUND"
        gap_reports.append(rep)

    # Merge & deduplicate by (rounded start, normalized text)
    seen = set()
    merged: list[dict[str, Any]] = []
    for c in sorted(
        list(cues or []) + recovered_cues,
        key=lambda x: (float(x.get("start", 0.0) or 0.0), float(x.get("end", 0.0) or 0.0)),
    ):
        key = (round(float(c.get("start", 0.0) or 0.0), 1), str(c.get("text") or c.get("source") or "").strip().lower())
        if key in seen:
            continue
        seen.add(key)
        merged.append(c)

    used_label = ", ".join(sorted(actual_backends)) if actual_backends else vad_backend
    note_suffix = " (chỉ phát hiện âm thanh, không phải lời thoại)" if (not is_speech_vad and "ffmpeg_silencedetect" in used_label) else ""
    return {
        "missing_head": any(g.get("position") in ("head", "full") for g in gaps),
        "first_cue_start": round(float(merged[0].get("start", 0.0) or 0.0), 3) if merged else None,
        "first_cue_label": format_timestamp(float(merged[0].get("start", 0.0) or 0.0)) if merged else None,
        "vad_backend": used_label,
        "is_speech_vad": is_speech_vad and ("ffmpeg_silencedetect" not in actual_backends),
        "gaps_found": len(gaps),
        "gaps_recovered": gaps_recovered,
        "added_cues": len(recovered_cues),
        "recovered": gaps_recovered > 0,
        "errors": errors,
        "all_gaps774": gap_reports,
        "cues": merged,
        "action": "RECOVERED_ALL_GAPS" if gaps_recovered > 0 else ("ERRORS_FOUND" if errors else "CHECKED_ALL_GAPS"),
        "message": (
            f"Đã kiểm tra {len(gaps)} khoảng thiếu (đầu/giữa/cuối) bằng {used_label}{note_suffix}, "
            f"khôi phục bổ sung {len(recovered_cues)} câu thoại"
            + (f", {len(errors)} lỗi cần xử lý." if errors else ".")
        ),
    }

from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=12)
def _source_info(path, size, modified, changed):
    import json, subprocess, hashlib
    with open(path,"rb") as f:
        sig=hashlib.file_digest(f,"sha256").hexdigest()
    obj=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=start_time,duration:format=start_time:packet=pts_time,duration_time","-of","json",path],
        timeout=180))
    stream=obj["streams"][0]
    packets=[p for p in obj.get("packets",[]) if p.get("pts_time") is not None]
    if not packets: raise ValueError("Không đọc được PTS dòng hình.")
    first=min(float(p["pts_time"]) for p in packets)
    pts=sorted(set(round(float(p["pts_time"])-first,6) for p in packets))
    end=max(float(p["pts_time"])+float(p.get("duration_time") or 0) for p in packets)-first
    if end<=pts[-1]:
        end=float(stream.get("duration") or (2*pts[-1]-pts[-2] if len(pts)>1 else 0))
    if end<=pts[-1]:raise ValueError("Thiếu thời lượng khung hình cuối.")
    base=float(obj.get("format",{}).get("start_time",first))
    return dict(source=sig,duration=round(end,6),pts=pts,origin=first,offset=round(first-base,6))

def source_info(path):
    path=Path(path).resolve()
    stat=path.stat()
    return _source_info(str(path),stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)

def confirmed_config(info, head, tail, confirmed=False):
    from bisect import bisect_left
    if confirmed is not True: raise ValueError("Cần xác nhận thời lượng bỏ đầu và bỏ đuôi.")
    try: a=parse_timestamp(head)
    except ValueError as exc: raise ValueError("Bỏ đầu · "+str(exc)) from exc
    try: b=parse_timestamp(tail)
    except ValueError as exc: raise ValueError("Bỏ đuôi · "+str(exc)) from exc
    d=info["duration"]
    end=round(d-b,6)
    pts=info["pts"]
    i,j=bisect_left(pts,a),bisect_left(pts,end)
    if a>=end or i>=j:
        raise ValueError("Hai mốc không để lại khung hình nào.")
    return dict(mode="manual" if a or b else "skip",confirmed=True,
                cut_head_s=a,cut_tail_s=b,duration=d,source=info["source"],
                first_frame=pts[i],last_frame=pts[j-1],policy=TRIM_POLICY_VERSION)

def clip_cues(cues, cfg):
    left=cfg["cut_head_s"]
    right=cfg["duration"]-cfg["cut_tail_s"]
    clipped=[]
    for i,item in enumerate(cues):
        a=max(left,float(item["start"]))
        z=min(right,float(item["end"]))
        if a>=z: continue
        new=dict(item,start=a,end=z,relative_start=round(a-left,6),relative_end=round(z-left,6))
        new.setdefault("id",f"gap-{a}-{i}")
        new.setdefault("source",new.get("text",""))
        clipped.append(new)
    return clipped

def decode_bounds(path,a,z):
    """Translate a half-open video interval to FFmpeg input seek arguments."""
    from bisect import bisect_left
    info=source_info(path)
    pts=info["pts"]
    i=bisect_left(pts,round(a,6))
    j=bisect_left(pts,round(z,6))
    if i>=j or a<-.000001 or z>info["duration"]+.000001:
        raise ValueError("Khoảng dựng vượt dòng hình hoặc không có khung hợp lệ.")
    start=pts[i]
    return f"{start+info.get('offset',0):.6f}",f"{z-start:.6f}"
