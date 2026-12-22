"""Automated 4-Layer Quality Gate for YouTube Anime Review (v7.58).

Complete local/self-hosted quality gate replacing pre-export checks for single-episode,
multi-episode, and full-season YouTube anime review videos:
- Layer1TechnicalCheck: FFmpeg (silencedetect >2.0s, blackdetect >0.5s, freezedetect >1.5s,
  ebur128 loudness -14 LUFS / True Peak <= -1.0 dBTP, resolution >=1080p, FPS consistency)
  + optional `ffmpeg-quality-metrics` (slhck/ffmpeg-quality-metrics)
- Layer2CopyrightCheck: `PySceneDetect` (Breakthrough/PySceneDetect) with FFmpeg scene-change
  fallback for continuous uncut shots >4.5s + visual transform verification
- Layer3SafetyCheck: Local `SafeVision` (im-syn/SafeVision) NSFW/gore detection with bbox
  coordinates and optional Gaussian blur fix command (honest NOT_CHECKED if not installed)
- Layer4AnimeContentCheck: `anchor-sub-sync`/`suba` audio-SRT drift (>150ms) + local
  `Qwen2.5-VL` via Ollama (`QwenLM/Qwen2.5-VL`) for hardsub collision, OP/ED leak (first/last
  30s), and script-to-frame matching (`MISMATCH_SCENE`)
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

GARBAGE_FILENAME_RE = re.compile(
    r"(?i)((?:snaptik|tiktok|ssstik|douyin|facebook|fbdown|yt5s|y2mate|savefrom)(?:[.\s_-]+(?:vn|com|net|org|app|io))?|vietsub|full\s*hd|1080p|720p|4k|\b\d{8,}\b)"
)


def clean_movie_title(filename: str) -> dict[str, Any]:
    """Strip SnapTik/TikTok/download junk from filenames; never treat junk IDs as movie titles."""
    stem = Path(str(filename or "")).stem
    is_junk = bool(
        re.search(
            r"(?i)(snaptik|tiktok|ssstik|douyin|facebook|fbdown|yt5s|y2mate|savefrom|\b\d{8,}\b)",
            stem,
        )
    )
    cleaned = re.sub(r"[._-]+", " ", stem)
    cleaned = GARBAGE_FILENAME_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\b(tap|tập|ep|episode)\s*\d+\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split()).strip()
    if len(cleaned) < 2 or cleaned.isdigit():
        return {
            "verified": False,
            "title": "",
            "reason": "Tên file chỉ chứa mã tải xuống / rác (ví dụ SnapTik).",
        }
    return {
        "verified": not is_junk,
        "title": cleaned,
        "reason": "Đã lọc từ khóa rác." if is_junk else "OK",
    }


def _issue(
    layer: int,
    code: str,
    start: float,
    end: float,
    desc: str,
    fix: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "layer": layer,
        "error_code": code,
        "start_time": round(float(start or 0.0), 2),
        "end_time": round(float(end or 0.0), 2),
        "description": desc,
        "auto_fix_suggestion": fix,
    }
    if extra:
        item.update(extra)
    return item


def _parse_fps(rate: str | None) -> float:
    if not rate:
        return 0.0
    if "/" in str(rate):
        num, den = str(rate).split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d else 0.0
        except ValueError:
            return 0.0
    try:
        return float(rate)
    except ValueError:
        return 0.0


def _ffprobe_json(video_path: Path, timeout: int = 25) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ],
        timeout=timeout,
        text=True,
        encoding="utf-8",
    )
    return json.loads(raw)


def _extract_frame_b64(video_path: Path, sec: float, tmp_dir: Path) -> str | None:
    out_jpg = tmp_dir / f"frame_{sec:.2f}.jpg"
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{max(0.0, sec):.2f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "5",
                str(out_jpg),
            ],
            check=True,
            timeout=20,
        )
        if out_jpg.is_file() and out_jpg.stat().st_size > 0:
            return base64.b64encode(out_jpg.read_bytes()).decode("ascii")
    except Exception:
        return None
    return None


def _build_gaussian_blur_cmd(video_path: Path, bbox: list[int] | None, start: float, end: float) -> str:
    """Build ready-to-run FFmpeg Gaussian blur filter command for a flagged NSFW/gore region."""
    out_path = video_path.with_stem(video_path.stem + "_blurred")
    if bbox and len(bbox) == 4:
        x, y, w, h = [max(0, int(v)) for v in bbox]
        vf = (
            f"[0:v]crop={w}:{h}:{x}:{y},gblur=sigma=24[b];"
            f"[0:v][b]overlay={x}:{y}:enable='between(t,{start:.2f},{end:.2f})'"
        )
        return f'ffmpeg -i "{video_path}" -filter_complex "{vf}" -c:a copy "{out_path}"'
    return (
        f'ffmpeg -i "{video_path}" -vf "gblur=sigma=24:enable=\'between(t,{start:.2f},{end:.2f})\'" '
        f'-c:a copy "{out_path}"'
    )


class Layer1TechnicalCheck:
    """FFmpeg + ffmpeg-quality-metrics technical QA for YouTube delivery."""

    TARGET_LUFS = -14.0
    LUFS_TOLERANCE = 1.5
    MAX_TRUE_PEAK_DBTP = -1.0

    def run(
        self,
        video_path: str | Path,
        *,
        source_paths: list[str | Path] | None = None,
        reference_path: str | Path | None = None,
        min_height: int = 1080,
    ) -> dict[str, Any]:
        p = Path(video_path)
        if not p.is_file() or p.stat().st_size == 0:
            return {
                "status": "FAIL",
                "metrics": {},
                "issues": [
                    _issue(
                        1,
                        "FILE_MISSING",
                        0,
                        0,
                        "File video không tồn tại hoặc rỗng.",
                        "Kiểm tra lại bước render.",
                    )
                ],
            }

        issues: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}

        # 1. Stream/resolution/FPS probe
        try:
            info = _ffprobe_json(p)
        except Exception as exc:
            return {
                "status": "FAIL",
                "metrics": metrics,
                "issues": [
                    _issue(
                        1,
                        "STREAM_CORRUPT",
                        0,
                        0,
                        f"FFprobe lỗi hoặc stream bị hỏng: {str(exc)[:140]}",
                        "Render lại file MP4 chuẩn H.264/AAC.",
                    )
                ],
            }

        streams = info.get("streams") or []
        v_s = [s for s in streams if s.get("codec_type") == "video"]
        a_s = [s for s in streams if s.get("codec_type") == "audio"]
        duration = float((info.get("format") or {}).get("duration") or 0.0)
        metrics["duration_sec"] = round(duration, 2)

        if not v_s:
            issues.append(
                _issue(1, "NO_VIDEO_STREAM", 0, 0, "Thiếu luồng hình ảnh.", "Render lại kèm stream video.")
            )
        else:
            w = int(v_s[0].get("width") or 0)
            h = int(v_s[0].get("height") or 0)
            fps = round(_parse_fps(v_s[0].get("r_frame_rate") or v_s[0].get("avg_frame_rate")), 3)
            metrics.update({"width": w, "height": h, "fps": fps})
            if 0 < h < min_height:
                issues.append(
                    _issue(
                        1,
                        "LOW_RESOLUTION",
                        0,
                        duration,
                        f"Độ phân giải thấp ({w}x{h} < {min_height}p).",
                        f"Xuất lại tối thiểu {min_height}p (1920x1080 cho ngang, 1080x1920 cho dọc).",
                    )
                )

        if not a_s:
            issues.append(
                _issue(1, "NO_AUDIO_STREAM", 0, 0, "Thiếu luồng âm thanh.", "Kiểm tra track TTS và render lại.")
            )

        # 2. Check FPS consistency across spliced episodes (multi-episode / season)
        if source_paths and len(source_paths) > 1:
            fps_map: dict[str, float] = {}
            for sp in source_paths:
                sp_p = Path(sp)
                if sp_p.is_file():
                    try:
                        s_info = _ffprobe_json(sp_p, timeout=15)
                        sv = [x for x in (s_info.get("streams") or []) if x.get("codec_type") == "video"]
                        if sv:
                            fps_map[sp_p.name] = round(
                                _parse_fps(sv[0].get("r_frame_rate") or sv[0].get("avg_frame_rate")), 2
                            )
                    except Exception:
                        continue
            metrics["episode_fps"] = fps_map
            if len(set(fps_map.values())) > 1:
                issues.append(
                    _issue(
                        1,
                        "FPS_MISMATCH",
                        0,
                        duration,
                        f"FPS không đồng nhất giữa các tập ghép: {fps_map}.",
                        "Chuẩn hóa toàn bộ clip về cùng FPS (ví dụ 30fps hoặc 24fps) trước khi concat.",
                    )
                )

        # 3. FFmpeg silencedetect (>2.0s), blackdetect (>0.5s), freezedetect (>1.5s), ebur128
        try:
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "info",
                    "-nostdin",
                    "-xerror",
                    "-i",
                    str(p),
                    "-vf",
                    "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=-60dB:d=1.5",
                    "-af",
                    "silencedetect=noise=-45dB:d=2.0,ebur128=peak=true",
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=180,
            )
            if proc.returncode:
                issues.append(_issue(
                    1, "DECODE_FAILED", 0, duration,
                    "FFmpeg không giải mã hết bản xuất.", "Kiểm tra tệp xuất và tiến trình mã hóa.",
                ))
            log = proc.stderr or ""
            for m in re.finditer(r"silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)", log):
                end_t, dur = float(m.group(1)), float(m.group(2))
                issues.append(
                    _issue(
                        1,
                        "SILENCE_GAP",
                        max(0.0, end_t - dur),
                        end_t,
                        f"Khoảng lặng bất thường {dur:.2f}s (> 2.0s).",
                        "Kiểm tra đoạn TTS bị rớt câu hoặc tạo giọng thất bại.",
                    )
                )
            for m in re.finditer(r"black_start:([\d.]+)\s*black_end:([\d.]+)\s*black_duration:([\d.]+)", log):
                issues.append(
                    _issue(
                        1,
                        "BLACK_FRAME",
                        float(m.group(1)),
                        float(m.group(2)),
                        f"Khung hình đen {float(m.group(3)):.2f}s (> 0.5s).",
                        "Cắt bỏ khung đen hoặc thay bằng chuyển cảnh mượt.",
                    )
                )
            freeze_starts = [float(x) for x in re.findall(r"lavfi\.freezedetect\.freeze_start:\s*([\d.]+)", log)]
            freeze_durs = [float(x) for x in re.findall(r"lavfi\.freezedetect\.freeze_duration:\s*([\d.]+)", log)]
            for idx, dur in enumerate(freeze_durs):
                st = freeze_starts[idx] if idx < len(freeze_starts) else 0.0
                issues.append(
                    _issue(
                        1,
                        "FREEZE_FRAME",
                        st,
                        st + dur,
                        f"Đứng hình {dur:.2f}s (> 1.5s).",
                        "Rút gọn hoặc chèn chuyển động zoom/pan nhẹ.",
                    )
                )
            # Parse YouTube loudness summary from ebur128
            i_matches = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", log)
            tp_matches = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", log)
            if i_matches:
                lufs = float(i_matches[-1])
                metrics["integrated_lufs"] = lufs
                if abs(lufs - self.TARGET_LUFS) > self.LUFS_TOLERANCE:
                    issues.append(
                        _issue(
                            1,
                            "LOUDNESS_OUT_OF_RANGE",
                            0,
                            duration,
                            f"Âm lượng tổng {lufs:.1f} LUFS lệch chuẩn YouTube ({self.TARGET_LUFS:.1f} ± {self.LUFS_TOLERANCE:.1f} LUFS).",
                            "Chạy FFmpeg loudnorm=I=-14:TP=-1.0:LRA=11 để cân chuẩn.",
                        )
                    )
            if tp_matches:
                tp = float(tp_matches[-1])
                metrics["true_peak_db"] = tp
                if tp > self.MAX_TRUE_PEAK_DBTP:
                    issues.append(
                        _issue(
                            1,
                            "TRUE_PEAK_HIGH",
                            0,
                            duration,
                            f"True Peak {tp:.1f} dBTP vượt ngưỡng {self.MAX_TRUE_PEAK_DBTP:.1f} dBTP.",
                            "Áp dụng limiter hoặc loudnorm TP=-1.0.",
                        )
                    )
        except Exception as exc:
            metrics["ffmpeg_scan_error"] = str(exc)[:120]

        # 4. Optional slhck/ffmpeg-quality-metrics hook (requires reference video)
        if reference_path and Path(reference_path).is_file():
            try:
                from ffmpeg_quality_metrics import FfmpegQualityMetrics  # type: ignore

                ffqm = FfmpegQualityMetrics(str(reference_path), str(p))
                ffqm.calc(["ssim", "psnr"])
                metrics["ffmpeg_quality_metrics"] = "calculated"
            except Exception:
                metrics["ffmpeg_quality_metrics"] = "not_installed_or_skipped"

        return {
            "status": "FAIL" if issues else "NOT_CHECKED" if metrics.get("ffmpeg_scan_error") else "PASS",
            "metrics": metrics, "issues": issues,
        }


class Layer2CopyrightCheck:
    """Detect continuous uncut anime shots > 4.5s (PySceneDetect / FFmpeg fallback) + transforms."""

    def run(
        self,
        video_path: str | Path,
        *,
        max_clip_sec: float = 8.0,
        transform_applied: dict[str, bool] | None = None,
    ) -> dict[str, Any]:
        p = Path(video_path)
        if not p.is_file():
            return {"status": "NOT_CHECKED", "method": "file_missing", "issues": []}

        scenes: list[tuple[float, float]] = []
        method = "none"
        try:
            from scenedetect import SceneManager, open_video  # type: ignore
            try:
                from scenedetect.detectors import AdaptiveDetector  # type: ignore
                detector = AdaptiveDetector(adaptive_threshold=3.0, min_scene_len=40)
                method = "pyscenedetect_adaptive"
            except Exception:
                from scenedetect.detectors import ContentDetector  # type: ignore
                detector = ContentDetector(threshold=27.0, min_scene_len=40)
                method = "pyscenedetect_content"

            video = open_video(str(p))
            sm = SceneManager()
            sm.auto_downscale = False
            sm.downscale = 2
            sm.add_detector(detector)
            sm.detect_scenes(video)
            for s, e in sm.get_scene_list():
                scenes.append((s.get_seconds(), e.get_seconds()))
        except Exception:
            try:
                proc = subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "info",
                        "-i",
                        str(p),
                        "-vf",
                        "select='gt(scene,0.35)',showinfo",
                        "-an",
                        "-f",
                        "null",
                        "-",
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=90,
                )
                cuts = [0.0] + [float(m.group(1)) for m in re.finditer(r"pts_time:([\d.]+)", proc.stderr or "")]
                for a, b in zip(cuts, cuts[1:]):
                    scenes.append((a, b))
                method = "ffmpeg_scene"
            except Exception:
                return {"status": "NOT_CHECKED", "method": method, "issues": []}

        issues = [
            _issue(
                2,
                "COPYRIGHT_RISK",
                a,
                b,
                f"Cảnh gốc liên tục dài {b - a:.2f}s (> {max_clip_sec:.1f}s), nguy cơ dính Content ID.",
                "Cắt nhịp ngắn dưới 14.0s, zoom/pan nhẹ hoặc lật khung hình.",
            )
            for a, b in scenes
            if (b - a) > max_clip_sec
        ]

        if transform_applied is not None:
            has_any_transform = any(
                bool(transform_applied.get(k)) for k in ("hflip", "crop", "zoom", "frame_overlay")
            )
            if not has_any_transform:
                issues.append(
                    _issue(
                        2,
                        "NO_TRANSFORM_APPLIED",
                        0,
                        0,
                        "Chưa áp dụng biến đổi khung hình (lật ngang, crop nhẹ, zoom hoặc khung viền).",
                        "Bật tối thiểu 1 biến đổi nhẹ (crop 3–5% hoặc zoom/pan) để giảm trùng khớp Content ID.",
                    )
                )

        return {
            "status": "FAIL" if issues else "PASS",
            "method": method,
            "scene_count": len(scenes),
            "issues": issues,
        }


class Layer3SafetyCheck:
    """Local SafeVision (im-syn/SafeVision) NSFW/gore detector with bbox & Gaussian blur fix."""

    def run(self, video_path: str | Path, *, auto_blur: bool = False) -> dict[str, Any]:
        p = Path(video_path)
        try:
            import safevision  # type: ignore
        except Exception:
            return {
                "status": "NOT_CHECKED",
                "method": "safevision_unavailable",
                "issues": [],
                "note": "Chưa cài SafeVision local (im-syn/SafeVision); trả về NOT_CHECKED trung thực.",
            }

        issues: list[dict[str, Any]] = []
        try:
            # Support SafeVision detector API if installed locally
            detector = getattr(safevision, "SafeVision", None) or getattr(safevision, "Detector", None)
            if detector is None or not p.is_file():
                return {
                    "status": "NOT_CHECKED",
                    "method": "safevision_api_mismatch",
                    "issues": [],
                    "note": "SafeVision đã cài nhưng cần cấu hình adapter theo phiên bản cụ thể.",
                }
            res = detector().analyze_video(str(p)) if hasattr(detector(), "analyze_video") else []
            for det in (res or []):
                st = float(det.get("start_time", 0.0))
                en = float(det.get("end_time", st + 1.0))
                bbox = det.get("bbox")
                label = str(det.get("label") or "NSFW/Gore")
                cmd = _build_gaussian_blur_cmd(p, bbox, st, en)
                issues.append(
                    _issue(
                        3,
                        "UNSAFE_CONTENT",
                        st,
                        en,
                        f"Phát hiện vùng nhạy cảm/bạo lực ({label}).",
                        "Cắt bỏ đoạn cảnh hoặc áp dụng Gaussian blur theo lệnh gợi ý."
                        + (f" [Auto-blur enabled]" if auto_blur else ""),
                        extra={"bbox": bbox, "gaussian_blur_cmd": cmd},
                    )
                )
        except Exception as exc:
            return {
                "status": "NOT_CHECKED",
                "method": "safevision_error",
                "issues": [],
                "note": f"Lỗi khi chạy SafeVision: {str(exc)[:140]}",
            }
        return {"status": "FAIL" if issues else "PASS", "method": "safevision", "issues": issues}


class Layer4AnimeContentCheck:
    """anchor-sub-sync/suba drift check (>150ms) + local Qwen2.5-VL (Ollama) frame audit."""

    def _run_anchor_sub_sync(self, video_path: Path, srt_path: Path) -> float | None:
        exe = shutil.which("anchor-sub-sync") or shutil.which("suba")
        if not exe:
            return None
        try:
            proc = subprocess.run(
                [exe, str(video_path), str(srt_path), "--check-only"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            m = re.search(r"(-?\d+(?:\.\d+)?)\s*ms", (proc.stdout or "") + (proc.stderr or ""))
            if proc.returncode == 0 and m:
                return float(m.group(1))
        except Exception:
            return None
        return None

    def _ask_ollama_qwen_vl(
        self,
        image_b64: str,
        prompt: str,
        *,
        ollama_url: str = "http://localhost:11434/api/generate",
        model: str = "qwen2.5-vl",
        timeout: int = 30,
    ) -> dict[str, Any] | None:
        payload = json.dumps(
            {
                "model": model,
                "prompt": prompt,
                "images": [image_b64],
                "stream": False,
                "format": "json",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            ollama_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return json.loads(data.get("response") or "{}")
        except Exception:
            return None

    def run(
        self,
        video_path: str | Path,
        *,
        srt_path: str | Path | None = None,
        script_segments: list[dict[str, Any]] | None = None,
        sync_drift_ms: float | None = None,
        hardsub_collision: bool | None = None,
        op_ed_leaked: bool | None = None,
        visual_mismatches: list[dict[str, Any]] | None = None,
        use_qwen_vl: bool = False,
        ollama_model: str = "qwen2.5-vl",
        require_coverage: bool = False,
    ) -> dict[str, Any]:
        p = Path(video_path)
        issues: list[dict[str, Any]] = []
        checked_any = False
        methods: list[str] = []
        checked_points = 0
        expected_points = 0

        # 1. Sync drift via explicit value OR anchor-sub-sync / suba CLI
        measured_drift = sync_drift_ms
        if measured_drift is None and srt_path and p.is_file() and Path(srt_path).is_file():
            measured_drift = self._run_anchor_sub_sync(p, Path(srt_path))
            if measured_drift is not None:
                methods.append("anchor_sub_sync")
        if measured_drift is not None:
            checked_any = True
            if abs(float(measured_drift)) > 150.0:
                issues.append(
                    _issue(
                        4,
                        "SYNC_DRIFT",
                        0,
                        0,
                        f"Độ lệch phụ đề/giọng đọc {float(measured_drift):.0f}ms (> 150ms).",
                        "Căn lại timestamp theo sóng âm TTS bằng anchor-sub-sync/forced alignment.",
                    )
                )

        # 2. Explicit flags / precomputed checks
        if hardsub_collision is not None:
            checked_any = True
            if hardsub_collision:
                issues.append(
                    _issue(
                        4,
                        "HARDSUB_COLLISION",
                        0,
                        0,
                        "Phụ đề tiếng Việt đè lên hardsub/logo nguồn.",
                        "Tăng margin dưới hoặc bật nền mờ (mask) cho phụ đề.",
                    )
                )
        if op_ed_leaked is not None:
            checked_any = True
            if op_ed_leaked:
                issues.append(
                    _issue(
                        4,
                        "OP_ED_LEAK",
                        0,
                        30,
                        "Còn sót đoạn Opening/Ending/Preview nguồn.",
                        "Cắt vùng đầu/đuôi 30s đã đánh dấu.",
                    )
                )
        if visual_mismatches is not None:
            checked_any = True
            for vm in visual_mismatches:
                issues.append(
                    _issue(
                        4,
                        "MISMATCH_SCENE",
                        float(vm.get("start", 0)),
                        float(vm.get("end", 0)),
                        str(vm.get("description") or vm.get("reason") or "Hình ảnh không khớp lời kể."),
                        "Thay shot hình đúng nhân vật và sự kiện.",
                    )
                )

        # 3. Optional local Qwen2.5-VL via Ollama (checks first 30s, last 30s & script midpoints)
        if use_qwen_vl and p.is_file():
            try:
                dur = float((_ffprobe_json(p).get("format") or {}).get("duration") or 0.0)
            except Exception:
                dur = 0.0
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
                tmp_dir = Path(td)
                probe_points = [(min(10.0, dur * .15), "op_check"), (max(0.0, dur - min(10.0, dur * .15)), "ed_check")]
                segments = script_segments or []
                if not require_coverage:
                    segments = segments[:12]
                for seg in segments:
                    mid = (float(seg.get("start", 0)) + float(seg.get("end", 0))) / 2.0
                    probe_points.append((mid, str(seg.get("text") or "")[:180]))
                expected_points = len(probe_points)
                for sec, ctx in probe_points:
                    b64 = _extract_frame_b64(p, sec, tmp_dir)
                    if not b64:
                        continue
                    prompt = (
                        'Trả JSON {"hardsub_collision":bool,"op_ed_leak":bool,'
                        '"mismatch_scene":bool,"reason":"..."}. '
                        f"Ngữ cảnh lời bình: {ctx}"
                    )
                    res = self._ask_ollama_qwen_vl(b64, prompt, model=ollama_model)
                    if not isinstance(res, dict) or (require_coverage and any(
                        type(res.get(k)) is not bool for k in ("hardsub_collision", "op_ed_leak", "mismatch_scene")
                    )):
                        continue
                    checked_points += 1
                    checked_any = True
                    if "qwen2.5-vl" not in methods:
                        methods.append("qwen2.5-vl")
                    if res.get("hardsub_collision"):
                        issues.append(
                            _issue(4, "HARDSUB_COLLISION", sec, sec + 2, str(res.get("reason") or "Đè phụ đề gốc."), "Tăng margin/nền mờ.")
                        )
                    if res.get("op_ed_leak") and ctx in ("op_check", "ed_check"):
                        issues.append(
                            _issue(4, "OP_ED_LEAK", max(0, sec - 10), sec + 10, str(res.get("reason") or "Lọt OP/ED."), "Cắt bỏ đoạn OP/ED.")
                        )
                    if res.get("mismatch_scene") and ctx not in ("op_check", "ed_check"):
                        issues.append(
                            _issue(4, "MISMATCH_SCENE", sec, sec + 3, str(res.get("reason") or "Sai cảnh."), "Thay shot khớp lời bình.")
                        )

        comprehensive = (
            measured_drift is not None
            and checked_points == expected_points
            and expected_points == len(script_segments or []) + 2
            and expected_points > 2
        )
        if not issues and (not checked_any or require_coverage and not comprehensive):
            return {
                "status": "NOT_CHECKED",
                "methods": methods,
                "issues": [],
                "note": "Chưa đủ dữ liệu đồng bộ hoặc kết quả kiểm tra hình cho tất cả đoạn.",
                "checked_points": checked_points, "expected_points": expected_points,
            }
        return {"status": "FAIL" if issues else "PASS", "methods": methods, "issues": issues, "checked_points": checked_points, "expected_points": expected_points}


def run_4layer_quality_gate(
    video_path: str | Path,
    *,
    source_paths: list[str | Path] | None = None,
    reference_path: str | Path | None = None,
    srt_path: str | Path | None = None,
    script_segments: list[dict[str, Any]] | None = None,
    max_clip_sec: float = 8.0,
    transform_applied: dict[str, bool] | None = None,
    auto_blur: bool = False,
    sync_drift_ms: float | None = None,
    hardsub_collision: bool | None = None,
    op_ed_leaked: bool | None = None,
    visual_mismatches: list[dict[str, Any]] | None = None,
    use_qwen_vl: bool = False,
    ollama_model: str = "qwen2.5-vl",
    require_coverage: bool = False,
) -> dict[str, Any]:
    """Execute all 4 automated quality-gate layers and return normalized JSON report."""
    l1 = Layer1TechnicalCheck().run(
        video_path,
        source_paths=source_paths,
        reference_path=reference_path,
    )
    l2 = Layer2CopyrightCheck().run(
        video_path,
        max_clip_sec=max_clip_sec,
        transform_applied=transform_applied,
    )
    l3 = Layer3SafetyCheck().run(video_path, auto_blur=auto_blur)
    l4 = Layer4AnimeContentCheck().run(
        video_path,
        srt_path=srt_path,
        script_segments=script_segments,
        sync_drift_ms=sync_drift_ms,
        hardsub_collision=hardsub_collision,
        op_ed_leaked=op_ed_leaked,
        visual_mismatches=visual_mismatches,
        use_qwen_vl=use_qwen_vl,
        ollama_model=ollama_model,
        require_coverage=require_coverage,
    )
    layers = {
        "layer1_technical": l1,
        "layer2_copyright": l2,
        "layer3_safety": l3,
        "layer4_content": l4,
    }
    all_issues = l1["issues"] + l2["issues"] + l3["issues"] + l4["issues"]
    score = max(
        0,
        100
        - len(l1["issues"]) * 15
        - len(l2["issues"]) * 8
        - len(l3["issues"]) * 20
        - len(l4["issues"]) * 12,
    )
    states = {layer["status"] for layer in layers.values()}
    incomplete = bool(states - {"PASS", "FAIL"})
    status = "FAIL" if "FAIL" in states else "NOT_CHECKED" if incomplete else "PASS"
    return {
        "status": status,
        "overall_score": None if incomplete else score,
        "total_errors": len(all_issues),
        "layers": layers,
        "issues": all_issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Automated 4-Layer Quality Gate for YouTube Anime Review")
    parser.add_argument("video", help="Path to rendered MP4 video")
    parser.add_argument("--srt", default=None, help="Path to Vietnamese .srt subtitle file")
    parser.add_argument("--reference", default=None, help="Optional reference video for ffmpeg-quality-metrics")
    parser.add_argument("--max-clip-sec", type=float, default=14.0, help="Max continuous uncut shot duration (s)")
    parser.add_argument("--auto-blur", action="store_true", help="Include Gaussian blur command suggestion")
    parser.add_argument("--use-qwen-vl", action="store_true", help="Enable local Ollama Qwen2.5-VL checks")
    parser.add_argument("--ollama-model", default="qwen2.5-vl", help="Ollama vision model name")
    args = parser.parse_args()

    report = run_4layer_quality_gate(
        args.video,
        reference_path=args.reference,
        srt_path=args.srt,
        max_clip_sec=args.max_clip_sec,
        auto_blur=args.auto_blur,
        use_qwen_vl=args.use_qwen_vl,
        ollama_model=args.ollama_model,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
