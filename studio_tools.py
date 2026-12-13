from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

from config import OmniVoiceConfig, VoiceProfile
from scene_extractor import get_video_duration
from script_generator import _sanitize_for_tts_and_platform
from tts_omnivoice import OmniVoiceSynthesizer


PRESETS_FILE = Path("studio_presets.json")


def list_presets() -> List[str]:
    if not PRESETS_FILE.exists():
        return []
    try:
        data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
        return sorted(data.keys())
    except Exception:
        return []


def save_named_preset(name: str, payload: dict) -> List[str]:
    clean = (name or "").strip()
    if not clean:
        return list_presets()
    data = {}
    if PRESETS_FILE.exists():
        try:
            data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data[clean] = payload
    PRESETS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return sorted(data.keys())


def load_named_preset(name: str) -> dict:
    if not name or not PRESETS_FILE.exists():
        return {}
    try:
        data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
        return data.get(name, {})
    except Exception:
        return {}


def delete_named_preset(name: str) -> List[str]:
    if not name or not PRESETS_FILE.exists():
        return list_presets()
    try:
        data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
        data.pop(name, None)
        PRESETS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return sorted(data.keys())
    except Exception:
        return list_presets()


def merge_videos_tool(
    video_files: Optional[List[str]],
    resolution: str,
    fps: int,
    out_dir: Path,
) -> Tuple[Optional[str], str]:
    """Tool 1: Merge multiple video clips cleanly with uniform resolution & FPS."""
    if not video_files or len(video_files) < 2:
        return None, "Vui lòng chọn ít nhất 2 video để ghép."
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = (1080, 1920) if "9:16" in resolution else (1920, 1080)
    norm_files: List[Path] = []
    for idx, vf in enumerate(video_files, 1):
        norm_p = out_dir / f"merge_norm_{idx:03d}.mp4"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(vf),
            "-vf",
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,fps={int(fps)},format=yuv420p",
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
            str(norm_p),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        norm_files.append(norm_p)

    concat_txt = out_dir / "concat_list.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in norm_files),
        encoding="utf-8",
    )
    out_mp4 = out_dir / "merged_output.mp4"
    subprocess.run(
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
            str(concat_txt),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
    )
    return str(out_mp4), f"Đã ghép xong {len(video_files)} video thành {out_mp4.name}!"


def standalone_tts_tool(
    text: str,
    mode: str,
    edge_voice: str,
    speed: float,
    ref_audio: Optional[str],
    ref_text: str,
    out_dir: Path,
) -> Tuple[Optional[str], str]:
    """Tool 2: Standalone TTS & Voice Clone generator without running full movie pipeline."""
    clean_text = _sanitize_for_tts_and_platform(text or "", target_lang="vi")
    if not clean_text:
        return None, "Vui lòng nhập văn bản cần đọc."
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = OmniVoiceConfig(
        mode=mode,  # type: ignore[arg-type]
        edge_voice=edge_voice or "vi-VN-NamMinhNeural",
        speed=float(speed or 1.12),
        ref_audio=ref_audio if ref_audio else None,
        ref_text=(ref_text or "").strip() or None,
        voices={
            "default": VoiceProfile(
                voice_id="default",
                ref_audio=ref_audio if ref_audio else None,
                ref_text=(ref_text or "").strip() or None,
                speed=float(speed or 1.12),
            )
        },
    )
    synth = OmniVoiceSynthesizer(cfg, cache_dir=out_dir / "cache")
    out_wav = out_dir / "standalone_voice.wav"
    try:
        dur, _ = synth.synthesize_segment_with_timings(
            clean_text,
            "default",
            "neutral",
            cfg.sentence_pause_ms,
            out_wav,
        )
    except Exception as exc:
        return None, f"Lỗi tạo giọng đọc ({mode}): {exc}"
    return str(out_wav), f"Đã tạo giọng đọc xong ({dur:.1f}s)."


def batch_split_video_tool(
    video_file: Optional[str],
    split_mode: str,
    part_minutes: float,
    out_dir: Path,
) -> Tuple[List[str], str]:
    """Tool 3: Split a long movie into equal parts or trim start/end cleanly."""
    if not video_file:
        return [], "Vui lòng chọn video cần cắt."
    src = Path(video_file)
    dur = get_video_duration(src)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: List[str] = []

    if split_mode == "split_parts":
        seg_sec = max(30.0, float(part_minutes or 5.0) * 60.0)
        idx = 1
        cur = 0.0
        while cur < dur - 1.0:
            out_part = out_dir / f"{src.stem}_part{idx:02d}.mp4"
            cmd = [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{cur:.2f}",
                "-i",
                str(src),
                "-t",
                f"{seg_sec:.2f}",
                "-c",
                "copy",
                str(out_part),
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            outputs.append(str(out_part))
            cur += seg_sec
            idx += 1
        return outputs, f"Đã chia video thành {len(outputs)} phần."

    # Trim 5s intro & 8s outro in standalone trim mode
    trim_start = min(5.0, dur * 0.05)
    trim_len = max(5.0, dur - trim_start - min(8.0, dur * 0.05))
    out_trim = out_dir / f"{src.stem}_trimmed.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{trim_start:.2f}",
            "-i",
            str(src),
            "-t",
            f"{trim_len:.2f}",
            "-c",
            "copy",
            str(out_trim),
        ],
        check=True,
        capture_output=True,
    )
    return [str(out_trim)], f"Đã cắt bỏ đầu/đuôi xong ({out_trim.name})."


def cleanup_temp_workspace(staging_dir_str: str) -> str:
    """Tool 4: Clean temporary staging folders/proxy cache to free disk space."""
    removed = 0
    freed_mb = 0.0
    if staging_dir_str and Path(staging_dir_str).exists():
        p = Path(staging_dir_str)
        for sub in ("tmp_ffmpeg", "proxy", "keyframes", ".sub_probe"):
            sp = p / sub
            if sp.exists():
                for f in sp.rglob("*"):
                    if f.is_file():
                        freed_mb += f.stat().st_size / (1024 * 1024)
                shutil.rmtree(sp, ignore_errors=True)
                removed += 1
    return f"Đã dọn {removed} thư mục tạm, giải phóng ~{freed_mb:.1f} MB."


# =========================================================
# DEPENDENCY & MODEL MANAGER (TAB CÀI ĐẶT)
# =========================================================

PIPER_VI_MODEL_NAME = "vi_VN-vais1000-medium"
PIPER_VI_ONNX_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx"
)
PIPER_VI_JSON_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/"
    "vi_VN-vais1000-medium.onnx.json"
)

DEPENDENCY_CATALOG = [
    {
        "key": "ffmpeg",
        "label": "FFmpeg & FFprobe",
        "pkg": None,
        "min_ver": None,
        "note": "Cắt ghép, trộn âm, xuất video",
    },
    {
        "key": "piper_tts",
        "label": "Piper TTS + Giọng Việt",
        "pkg": "piper-tts",
        "min_ver": None,
        "note": "Đọc giọng offline CPU + model vi_VN-vais1000-medium",
    },
    {
        "key": "google_genai",
        "label": "Google GenAI SDK",
        "pkg": "google-genai",
        "min_ver": "2.25.0",
        "note": "Gemini AI & Gemini 3.8 TTS (>= 2.25.0)",
    },
    {
        "key": "edge_tts",
        "label": "Edge-TTS",
        "pkg": "edge-tts",
        "min_ver": None,
        "note": "Giọng Microsoft miền Bắc miễn phí",
    },
    {
        "key": "opencv",
        "label": "OpenCV (Face Tracker)",
        "pkg": "opencv-python",
        "min_ver": None,
        "note": "Tự bám khuôn mặt khi crop 9:16",
    },
    {
        "key": "faster_whisper",
        "label": "Faster-Whisper",
        "pkg": "faster-whisper",
        "min_ver": None,
        "note": "Tách thoại tự động khi không có SRT",
    },
    {
        "key": "omnivoice",
        "label": "OmniVoice",
        "pkg": "omnivoice",
        "min_ver": None,
        "note": "Clone giọng mẫu AI local",
    },
]


def _parse_ver(v: str) -> tuple:
    parts = []
    for tok in str(v or "0").split("."):
        digits = "".join(ch for ch in tok if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts[:4])


def _get_pkg_version(pkg_name: str) -> Optional[str]:
    try:
        from importlib import metadata

        return metadata.version(pkg_name)
    except Exception:
        return None


def _get_pypi_latest(pkg_name: str) -> Optional[str]:
    try:
        import json
        import urllib.request

        req = urllib.request.Request(
            f"https://pypi.org/pypi/{pkg_name}/json",
            headers={"User-Agent": "AutoReviewStudio/1.0"},
        )
        with urllib.request.urlopen(req, timeout=2.5) as r:
            data = json.loads(r.read().decode("utf-8", errors="ignore"))
        return str((data.get("info") or {}).get("version") or "").strip() or None
    except Exception:
        return None


def _piper_model_ready() -> bool:
    models_dir = Path.home() / ".piper" / "models"
    return (models_dir / f"{PIPER_VI_MODEL_NAME}.onnx").is_file() and (
        models_dir / f"{PIPER_VI_MODEL_NAME}.onnx.json"
    ).is_file()


def check_dependencies_status(check_pypi: bool = False) -> Tuple[List[List[str]], str]:
    """Return dependency status table rows and concise summary."""
    rows: List[List[str]] = []
    missing_cnt = 0
    update_cnt = 0

    for item in DEPENDENCY_CATALOG:
        key = item["key"]
        label = item["label"]
        pkg = item["pkg"]
        min_ver = item["min_ver"]
        note = item["note"]

        if key == "ffmpeg":
            has_ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
            ver = "Có sẵn" if has_ff else "Chưa có"
            status = "✅ Đã cài" if has_ff else "❌ Chưa cài"
            if not has_ff:
                missing_cnt += 1
            rows.append([label, key, ver, status, note])
            continue

        cur_ver = _get_pkg_version(pkg) if pkg else None
        if not cur_ver:
            missing_cnt += 1
            rows.append([label, key, "—", "❌ Chưa cài", note])
            continue

        status = "✅ Đã cài"
        if key == "piper_tts" and not _piper_model_ready():
            status = "🔄 Thiếu model giọng Việt (.onnx)"
            update_cnt += 1
        elif min_ver and _parse_ver(cur_ver) < _parse_ver(min_ver):
            status = f"🔄 Cần update (>= {min_ver})"
            update_cnt += 1
        elif check_pypi and pkg:
            latest = _get_pypi_latest(pkg)
            if latest and _parse_ver(cur_ver) < _parse_ver(latest):
                status = f"🔄 Có bản mới ({latest})"
                update_cnt += 1

        rows.append([label, key, cur_ver, status, note])

    summary = (
        f"Tổng {len(rows)} thành phần: "
        f"{len(rows) - missing_cnt - update_cnt} sẵn sàng | "
        f"{update_cnt} cần cập nhật/tải model | "
        f"{missing_cnt} chưa cài."
    )
    return rows, summary


def _download_file(url: str, dest: Path) -> None:
    import urllib.request

    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "AutoReviewStudio/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def install_or_update_dependency(target_key: str):
    """Generator yielding (table_rows, log_text) while installing/updating packages & Piper voice models."""
    import sys

    logs: List[str] = []

    def _emit(msg: str, check_pypi: bool = False):
        logs.append(msg)
        rows, summary = check_dependencies_status(check_pypi=check_pypi)
        return rows, f"{summary}\n\n" + "\n".join(logs[-18:])

    if target_key == "all_missing":
        cur_rows, _ = check_dependencies_status(check_pypi=False)
        keys_to_do = [r[1] for r in cur_rows if not str(r[3]).startswith("✅")]
        if not keys_to_do:
            yield _emit("✅ Tất cả thành phần đều đã được cài đặt đầy đủ!")
            return
    else:
        keys_to_do = [target_key]

    for key in keys_to_do:
        spec = next((x for x in DEPENDENCY_CATALOG if x["key"] == key), None)
        if not spec:
            yield _emit(f"⚠️ Không tìm thấy mã gói: {key}")
            continue

        if key == "ffmpeg":
            if shutil.which("ffmpeg") and shutil.which("ffprobe"):
                yield _emit("✅ FFmpeg đã có sẵn trong PATH.")
                continue
            import os

            if os.name == "nt" and shutil.which("winget"):
                yield _emit("⏳ Đang cài FFmpeg qua winget (Gyan.FFmpeg)...")
                res = subprocess.run(
                    [
                        "winget",
                        "install",
                        "-e",
                        "--id",
                        "Gyan.FFmpeg",
                        "--accept-source-agreements",
                        "--accept-package-agreements",
                    ],
                    capture_output=True,
                    text=True,
                )
                yield _emit(
                    "✅ Đã chạy winget xong (hãy mở lại app nếu cần nhận PATH mới)."
                    if res.returncode == 0
                    else f"❌ Winget lỗi: {(res.stderr or res.stdout)[-300:]}"
                )
            else:
                yield _emit("⚠️ Hãy tải FFmpeg tại https://ffmpeg.org/download.html và thêm vào PATH.")
            continue

        pkg = spec["pkg"]
        yield _emit(f"⏳ Đang cài đặt / cập nhật `{pkg}`...")
        res = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-U", pkg],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            yield _emit(f"❌ Lỗi cài `{pkg}`: {(res.stderr or res.stdout)[-400:]}")
            continue
        yield _emit(f"✅ Đã cài / cập nhật `{pkg}` thành công.")

        if key == "piper_tts" and not _piper_model_ready():
            models_dir = Path.home() / ".piper" / "models"
            onnx_dst = models_dir / f"{PIPER_VI_MODEL_NAME}.onnx"
            json_dst = models_dir / f"{PIPER_VI_MODEL_NAME}.onnx.json"
            yield _emit(f"⏳ Đang tải model giọng Việt `{PIPER_VI_MODEL_NAME}.onnx` (~63MB)...")
            try:
                _download_file(PIPER_VI_ONNX_URL, onnx_dst)
                _download_file(PIPER_VI_JSON_URL, json_dst)
                yield _emit(f"✅ Đã tải xong model Piper tiếng Việt vào `{models_dir}`!")
            except Exception as exc:
                yield _emit(f"❌ Lỗi tải model Piper: {exc}")

    yield _emit("🎉 Hoàn tất kiểm tra & cài đặt!")
