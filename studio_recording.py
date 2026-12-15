"""Validation independent of the currently selected speech service."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4
import hashlib
import math
import soundfile as sf
from config import check_cancelled, review_body_duration
from story_outputs import units


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(cfg, tl, script, manual=False, stop=None):
    if script.language != tl.script.language or any(
        script.notes.get(k) != tl.script.notes.get(k)
        for k in ("evidence_digest", "takes")
    ):
        raise ValueError(
            "Ngôn ngữ, bản đọc hoặc dữ liệu cảnh đã thay đổi. Bấm Tạo giọng và timeline."
        )
    expected = [
        (p.segment_id, text, list(ids))
        for p in script.segments
        for text, ids, _, _ in units(p, script.language)
    ]
    if (
        not expected
        or len(expected) != len(tl.cuts)
        or len(tl.cuts) != len(tl.script.segments)
    ):
        raise ValueError("Số câu đã thay đổi. Bấm Tạo giọng và timeline.")
    root = (cfg.output_dir / "timeline_audio").resolve()
    total = 0
    for i, (cut, seg, item) in enumerate(zip(tl.cuts, tl.script.segments, expected), 1):
        check_cancelled(stop)
        if (
            cut.sentence_id != seg.segment_id
            or seg.segment_id != i
            or item != (cut.parent_id, seg.narration_text, seg.clip_indices)
        ):
            raise ValueError(
                f"Câu {i} đã đổi lời hoặc cảnh. Bấm Tạo giọng và timeline."
            )
        path = Path(seg.audio_path or "").resolve()
        if (
            not path.is_relative_to(root)
            or not path.is_file()
            or path.suffix.lower() != ".wav"
        ):
            raise ValueError(
                f"Câu {i} thiếu WAV trong timeline_audio. Khôi phục tệp hoặc thay bản thu câu này."
            )
        try:
            audio = sf.info(str(path))
            ok = (
                audio.channels == 1
                and audio.samplerate == 24000
                and audio.frames > 0
                and math.isclose(
                    audio.duration, float(seg.actual_audio_sec), abs_tol=0.005
                )
            )
            if tl.recording.get(str(i)):
                ok = ok and tl.recording[str(i)] == digest(path)
        except (OSError, RuntimeError, ValueError, TypeError):
            ok = False
        if not ok:
            raise ValueError(
                f"Câu {i} có WAV hỏng hoặc đã thay đổi. Hãy tải lại bản thu câu này."
            )
        total += audio.duration
    if (
        manual
        and cfg.duration_mode == "manual"
        and abs(total - review_body_duration(cfg)) > 0.15
    ):
        raise ValueError(
            f"Bản thu dài {total:.1f} giây, khác mục tiêu. Chọn Xuất theo bản thu để giữ lời."
        )


def reread(cfg, tl, script, sid, stop):
    from review_timeline import synthesize_script_audio, retime_segment_audio

    idx = tl.position(sid)
    old = tl.script.segments[idx]
    parts = [
        (t, list(ids), meta)
        for p in script.segments
        for t, ids, meta, _ in units(p, script.language)
    ]
    if len(parts) != len(tl.cuts) or any(
        ids != s.clip_indices or (j != idx and text != s.narration_text)
        for j, ((text, ids, meta), s) in enumerate(zip(parts, tl.script.segments))
    ):
        raise ValueError(
            "Sửa một câu đã làm thay đổi cách chia đoạn. Hãy sửa trong Lời bình."
        )
    text, ids, meta = parts[idx]
    new = replace(
        old,
        narration_text=text,
        editorial=meta,
        audio_path=None,
        actual_audio_sec=None,
        estimated_duration_sec=max(0.1, len(text.split()) / 3.8),
        sub_timings=[],
    )
    one = replace(script, segments=[new])
    folder = cfg.output_dir / "timeline_audio"
    synthesize_script_audio(
        one,
        cfg.omnivoice,
        folder,
        cancel_event=stop,
        review_cfg=cfg.model_copy(update={"duration_mode": "auto"}),
        output_name_prefix=uuid4().hex + "_",
    )
    target = old.actual_audio_sec
    if not 0.72 <= new.actual_audio_sec / target <= 1.42:
        raise ValueError(
            f"Câu mới dài {new.actual_audio_sec:.1f}s, mốc cũ {target:.1f}s. Hãy chỉnh lời gần hơn."
        )
    retime_segment_audio(
        new, target, out_wav=folder / (uuid4().hex + ".wav"), cancel_event=stop
    )
    import numpy as np

    wave, sr = sf.read(new.audio_path, dtype="float32")
    frames = round(target * sr)
    if abs(len(wave) - frames) > 0.05 * sr:
        raise ValueError("Không căn được câu vừa đọc. Bản cũ được giữ nguyên.")
    dest = folder / (uuid4().hex + ".wav")
    sf.write(dest, np.pad(wave[:frames], (0, max(0, frames - len(wave)))), sr)
    new.audio_path, new.actual_audio_sec = str(dest), frames / sr
    for cue in new.sub_timings:
        cue["end_offset"] = min(new.actual_audio_sec, cue["end_offset"])
    tl.script.segments[idx] = new
    tl.script.notes = script.notes
    tl.narration_signature = "edited-" + uuid4().hex
    tl.recording[str(sid)] = digest(dest)
    verify(cfg, tl, script, stop=stop)
    tl.save(cfg.output_dir / "timeline.json")
    return tl
