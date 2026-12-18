"""Narration with measured audio timing; no ASR or estimated word alignment."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

from config import check_cancelled, run_cancellable_subprocess

VOICE_KEYS = ("voice_provider", "voice_model", "voice", "speed", "pause", "language",
              "emotion", "direction", "region", "ref", "reference_text", "consent", "cit_threads",
              "take", "take_srt")


def signature(script, settings):
    public = {k: settings.get(k) for k in VOICE_KEYS if k in settings}
    return hashlib.sha256(json.dumps([script.strip(), public], ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()


def _file_fingerprint(path, stop=None):
    """Hash file contents, rejecting a file changed while it was being read."""
    path = Path(path)
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as src:
        while True:
            check_cancelled(stop)
            chunk = src.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    after = path.stat()
    fields = ("st_size", "st_mtime_ns", "st_ctime_ns", "st_ino")
    if any(getattr(before, key) != getattr(after, key) for key in fields):
        raise ValueError("Tệp giọng đang thay đổi. Đợi ghi xong và tạo lại giọng.")
    if after.st_size <= 0:
        raise ValueError("Tệp giọng hoặc SRT trống. Tạo lại giọng.")
    return {"sha256": digest.hexdigest(), "size": after.st_size}


def artifact_fingerprints(directory, stop=None):
    """Fingerprint the final artifacts; this verifies identity, not pronunciation."""
    import soundfile as sf
    directory = Path(directory)
    try:
        wav = directory / "Thuyet_minh.wav"
        before = wav.stat()
        info = sf.info(str(wav))
        audio = _file_fingerprint(wav, stop)
        after = wav.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_ino) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_ino):
            raise ValueError("Bản WAV đang thay đổi. Tạo lại giọng.")
        if info.frames <= 0 or info.channels != 1 or info.samplerate != 24000:
            raise ValueError("Bản WAV cuối phải là mono 24 kHz và có dữ liệu. Tạo lại giọng.")
        audio.update(frames=int(info.frames), samplerate=int(info.samplerate), channels=int(info.channels))
        return {"Thuyet_minh.wav": audio,
                "Thuyet_minh.srt": _file_fingerprint(directory / "Thuyet_minh.srt", stop)}
    except (OSError, RuntimeError) as exc:
        raise ValueError("Không đọc được bản WAV/SRT đã tạo. Tạo lại giọng.") from exc


def _input_fingerprints(host, settings, stop=None):
    """Uploads have immutable UUID names; also bind their actual recorded bytes."""
    if settings.get("voice_provider") != "external":
        return {}
    result = {}
    for key in ("take", "take_srt"):
        token = settings.get(key)
        if not token:
            if key == "take":
                raise ValueError("Thiếu bản thu ngoài. Nạp bản thu và tạo lại giọng.")
            continue
        if not isinstance(token, str):
            raise ValueError("Tệp bản thu ngoài không hợp lệ. Nạp lại và tạo lại giọng.")
        try:
            if key == "take":
                path = host.audio_file(token)
            else:
                if not re.fullmatch(r"[a-f0-9]{32}[.]srt", token):
                    raise ValueError("SRT bản thu ngoài không hợp lệ. Nạp lại và tạo lại giọng.")
                path = host.storage() / token
            if path is None:
                raise ValueError("Thiếu bản thu ngoài. Nạp lại và tạo lại giọng.")
            result[key] = dict(_file_fingerprint(path, stop), token=token)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError("Không đọc được bản thu ngoài hoặc SRT. Nạp lại và tạo lại giọng.") from exc
    return result


def sentences(text):
    text = str(text).strip()
    if not text or len(text) > 200_000:
        raise ValueError("Nhập lời thuyết minh từ 1 đến 200.000 ký tự.")
    rows = [x.strip() for x in re.split(r"(?<=[.!?…。！？])\s+|\n+", text) if x.strip()]
    # Split at punctuation only. Arbitrary word splitting damages pronunciation.
    if any(len(x) > 1600 for x in rows):
        raise ValueError("Có câu dài hơn 1.600 ký tự. Thêm dấu câu hoặc xuống dòng để chia lời đọc.")
    if len(rows) > 4000:
        raise ValueError("Tối đa 4.000 câu cho một lượt tạo giọng.")
    return rows


def measured_cues(segments, destination, stop=None):
    """Stream final WAVs in exact sample order and retain each sentence's text."""
    import soundfile as sf
    from subtitle_engine import SubtitleCue, write_srt
    destination = Path(destination)
    wav = destination / "Thuyet_minh.wav"
    rows = []
    frames = 0
    rate = 24000
    with sf.SoundFile(str(wav), "w", samplerate=rate, channels=1, subtype="PCM_16") as out:
        for seg in segments:
            check_cancelled(stop)
            src = Path(seg.audio_path or "")
            info = sf.info(str(src))
            if info.frames <= 0 or info.channels != 1 or info.samplerate != rate:
                raise ValueError(f"WAV câu {seg.segment_id} không hợp lệ; chưa xuất SRT.")
            start = frames / rate
            with sf.SoundFile(str(src)) as sound:
                for block in sound.blocks(blocksize=65536, dtype="int16"):
                    check_cancelled(stop)
                    out.write(block)
            frames += info.frames
            rows.append({"id": str(seg.segment_id), "start": start, "end": frames / rate,
                         "source": seg.narration_text, "text": seg.narration_text,
                         "timing": "measured_sentence_wav", "reviewed": False})
    if not rows:
        raise ValueError("Không có câu đọc hợp lệ.")
    if sf.info(str(wav)).frames != frames:
        raise ValueError("Tổng mẫu âm thanh không khớp; chưa xuất SRT.")
    srt = destination / "Thuyet_minh.srt"
    write_srt([SubtitleCue(i, r["start"], r["end"], r["text"]) for i, r in enumerate(rows, 1)], srt)
    return wav, srt, rows, frames / rate


def generate(host, p, settings, script, cb, stop):
    from script_generator import ReviewScript, ScriptSegment
    from tts_omnivoice import synthesize_script_audio
    from offline736 import check_voice, normalize
    import studio_quota as quota
    s = normalize(dict(settings, writer="manual"), voice_job=True)
    # Configuration is automatic duration: no audio compression to an estimated target.
    s.update(duration=0, language=s.get("language", "vi"), edit_profile="legacy")
    cfg = host.config(p, s, True)
    check_voice(cfg.omnivoice)
    cfg.omnivoice.device = "cpu"
    inputs = _input_fingerprints(host, s, stop)
    text_rows = sentences(script)
    pause = max(0, min(1000, int(s.get("pause", 200))))
    sc = ReviewScript(host.state(p)["name"], s["language"], 0,
                      segments=[ScriptSegment(i, [], t, max(0.1, len(t.split()) / 3.8),
                                              pause_ms=pause if i < len(text_rows) else 0)
                                for i, t in enumerate(text_rows, 1)])
    cache = p / "_narration_cache739"
    if inputs:
        # The existing external-voice cache also uses mtimes. Keep an independent
        # content key so replacing an upload in place cannot reuse stale segments.
        input_key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        cache = cache / ("recorded_" + input_key)
    cb(0.03, f"Tạo giọng CPU · {len(text_rows)} câu")
    with quota.session(s, p, stop, lambda msg: cb(.05, msg)):
        synthesize_script_audio(sc, cfg.omnivoice, cache,
                                lambda n, total, _: cb(.05+.75*n/max(1, total), f"Tạo giọng {n}/{total}"),
                                stop, output_name_prefix="narration_")
    check_cancelled(stop)
    if _input_fingerprints(host, s, stop) != inputs:
        raise ValueError("Bản thu ngoài hoặc SRT đã đổi trong khi tạo giọng. Tạo lại giọng.")
    with TemporaryDirectory(dir=p, prefix="_voice739_") as temp:
        td = Path(temp)
        cb(.84, "Ghép giọng và lấy mốc SRT từ WAV thực tế")
        wav, srt, cues, duration = measured_cues(sc.segments, td, stop)
        (td / "Loi_thuyet_minh.txt").write_text(script.strip()+"\n", encoding="utf-8")
        manifest = {"schema": 1, "signature": signature(script, settings), "seconds": duration,
                    "timing": "measured_sentence_wav", "cues": cues,
                    "fingerprints": artifact_fingerprints(td, stop), "input_fingerprints": inputs,
                    "language": s["language"], "voice_provider": s.get("voice_provider"),
                    "note": "Mốc theo WAV cuối của từng câu; chưa xác nhận từng từ được phát âm đúng."}
        host.write_json(td / "narration.json", manifest)
        final = p / ("narration739_" + uuid4().hex[:12])
        check_cancelled(stop)
        td.rename(final)
        files = host.saved(p, [final / x for x in ("Thuyet_minh.wav", "Thuyet_minh.srt", "Loi_thuyet_minh.txt")])
        host.update(p, narration739={"directory": final.name, "signature": manifest["signature"],
                                     "seconds": duration, "files": files}, workbench_files=files)
    return {"files": files, "seconds": duration, "cues": len(cues),
            "message": "Đã tạo WAV và SRT theo thời lượng giọng thực tế."}


def saved_narration(host, p, settings=None, script=None, stop=None):
    value = host.state(p).get("narration739") or {}
    name = value.get("directory", "")
    if not re.fullmatch(r"narration739_[a-f0-9]{12}", name):
        raise ValueError("Tạo giọng thuyết minh trước khi xuất.")
    directory = p / name
    manifest = host.read(directory / "narration.json", {})
    if not isinstance(manifest, dict):
        raise ValueError("Hồ sơ bản giọng không hợp lệ. Tạo lại giọng.")
    if script is not None and settings is not None and manifest.get("signature") != signature(script, settings):
        raise ValueError("Lời hoặc thiết lập giọng đã đổi. Tạo lại giọng để SRT khớp bản mới.")
    if not (directory / "Thuyet_minh.wav").is_file() or not (directory / "Thuyet_minh.srt").is_file():
        raise ValueError("Thiếu bản giọng đã tạo. Tạo lại giọng.")
    fingerprints = manifest.get("fingerprints")
    if not isinstance(fingerprints, dict) or set(fingerprints) != {"Thuyet_minh.wav", "Thuyet_minh.srt"}:
        raise ValueError("Thiếu dấu vân tay của bản WAV/SRT. Tạo lại giọng để xác nhận đúng bản.")
    for name, fingerprint in fingerprints.items():
        if (not isinstance(fingerprint, dict)
                or not isinstance(fingerprint.get("sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", fingerprint["sha256"])
                or type(fingerprint.get("size")) is not int or fingerprint["size"] <= 0):
            raise ValueError("Dấu vân tay WAV/SRT không hợp lệ. Tạo lại giọng.")
        if name.endswith(".wav") and any(type(fingerprint.get(k)) is not int or fingerprint[k] <= 0
                                        for k in ("frames", "samplerate", "channels")):
            raise ValueError("Thiếu thông số mẫu của bản WAV. Tạo lại giọng.")
    current = artifact_fingerprints(directory, stop)
    if current != fingerprints:
        raise ValueError("Bản WAV hoặc SRT đã thay đổi sau khi tạo. Tạo lại giọng để giữ đúng lời và mốc.")
    audio = current["Thuyet_minh.wav"]
    duration = manifest.get("seconds")
    if (isinstance(duration, bool) or not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or not math.isclose(duration, audio["frames"] / audio["samplerate"], rel_tol=0, abs_tol=1e-7)):
        raise ValueError("Thời lượng lưu không khớp bản WAV. Tạo lại giọng.")
    input_fingerprints = manifest.get("input_fingerprints", {})
    if not isinstance(input_fingerprints, dict):
        raise ValueError("Dấu vân tay bản thu ngoài không hợp lệ. Tạo lại giọng.")
    if manifest.get("voice_provider") == "external" and "take" not in input_fingerprints:
        raise ValueError("Thiếu dấu vân tay bản thu ngoài. Tạo lại giọng.")
    input_settings = settings
    if input_settings is None:
        input_settings = {"voice_provider": manifest.get("voice_provider")}
        for key in ("take", "take_srt"):
            item = input_fingerprints.get(key)
            if item is not None:
                if not isinstance(item, dict):
                    raise ValueError("Dấu vân tay bản thu ngoài không hợp lệ. Tạo lại giọng.")
                input_settings[key] = item.get("token")
    if _input_fingerprints(host, input_settings, stop) != input_fingerprints:
        raise ValueError("Bản thu ngoài hoặc SRT nguồn đã thay đổi. Tạo lại giọng.")
    return directory, manifest


def export_srt(host, p, settings, script, cb, stop):
    if host.state(p).get("narration739"):
        d, m = saved_narration(host, p, settings, script, stop=stop)
        check_cancelled(stop)
        return {"files": host.saved(p, [d / "Thuyet_minh.srt"]),
                "message": "SRT lấy trực tiếp từ bản giọng đã tạo; không chạy lại nhận dạng."}
    # Existing review projects keep their own final-timeline captions.
    from review_timeline import Timeline, output_spans
    from subtitle_engine import SubtitleCue, write_srt
    from studio_recording import verify
    tlpath = p / "timeline.json"
    if not tlpath.is_file():
        raise ValueError("Chưa có giọng đã tạo. Dùng Giọng → SRT cho video/bản thu có sẵn.")
    tl = Timeline.load(tlpath)
    cfg = host.config(p, dict(settings, writer="manual"), False)
    original = host.ReviewScript.from_dict(host.read(p / "script.json"))
    verify(cfg, tl, original, stop=stop)
    spans = output_spans(cfg, tl)
    rows = [SubtitleCue(i, a, b, seg.narration_text) for i, (seg, (a, b)) in enumerate(zip(tl.script.segments, spans), 1)]
    check_cancelled(stop)
    path = p / "Giong_timeline.srt"
    write_srt(rows, path)
    return {"files": host.saved(p, [path]), "message": "Đã xuất SRT theo giọng và timeline hiện có."}


def render_video(host, p, settings, script, cb, stop):
    from source738 import ensure
    from media733 import inspect_media, diagnose
    from cpu738 import slot
    d = host.state(p)
    source = p / d["original"]
    voice_dir, manifest = saved_narration(host, p, settings, script, stop=stop)
    seconds = float(d["seconds"])
    if manifest["seconds"] > seconds + .025:
        raise ValueError(f"Giọng dài {manifest['seconds']:.2f}s, phim dài {seconds:.2f}s. Rút gọn lời hoặc chọn phim đủ dài; không cắt mất lời.")
    mix = float(settings.get("narration_mix", 0))
    if not math.isfinite(mix) or not 0 <= mix <= 1:
        raise ValueError("Âm lượng phim gốc phải từ 0 đến 1.")
    with slot(stop):
        ensure(source, p, "video", 0, stop)
        info = inspect_media(source, stop)
        if mix:
            ensure(source, p, "audio", 0, stop)
        cb(.08, "Ghép giọng · giữ nguyên luồng hình")
        video_codec = info["video"][0]["codec_name"]
        ext = ".mp4" if video_codec in ("h264", "hevc", "av1", "mpeg4") else ".mkv"
        with TemporaryDirectory(dir=p, prefix="_dub739_") as temp:
            dst = Path(temp) / ("Thuyet_minh"+ext)
            filters = f"[1:a]apad,atrim=duration={seconds:.6f}[voice]"
            if mix:
                filters += f";[0:a:0]volume={mix}[original];[voice][original]amix=inputs=2:duration=first:normalize=0[a]"
                out_audio = "[a]"
            else:
                out_audio = "[voice]"
            cmd = ["ffmpeg", "-y", "-hide_banner", "-v", "error", "-nostdin", "-err_detect", "ignore_err",
                   "-i", str(source), "-i", str(voice_dir / "Thuyet_minh.wav"),
                   "-filter_complex", filters, "-map", "0:v:0", "-map", out_audio,
                   "-map_metadata", "0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
            if ext == ".mp4":
                cmd += ["-movflags", "+faststart"]
            cmd += [str(dst)]
            run_cancellable_subprocess(cmd, cancel_event=stop, timeout=max(120, seconds*3))
            cb(.75, "Kiểm tra giải mã toàn bộ bản xuất")
            report = diagnose(dst, full=True, stop=stop)
            if report.get("probe_error") or not report.get("video") or any(not r["ok"] for r in report.get("checks", [])):
                raise ValueError("Bản xuất không qua kiểm tra giải mã. Nguồn và bản giọng được giữ nguyên.")
            dur = float(report.get("duration") or 0)
            if abs(dur - seconds) > .3:
                raise ValueError("Thời lượng bản xuất khác nguồn. Chưa chấp nhận bản xuất.")
            target = voice_dir / dst.name
            check_cancelled(stop)
            dst.replace(target)
    files = host.saved(p, [target, voice_dir / "Thuyet_minh.srt"])
    host.update(p, workbench_files=files)
    return {"files": files, "message": "Đã ghép giọng; hình được sao chép nguyên luồng."}
