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
    target = float(old.actual_audio_sec or new.actual_audio_sec or 1.0)
    import numpy as np

    if 0.72 <= new.actual_audio_sec / max(0.1, target) <= 1.42:
        retime_segment_audio(
            new, target, out_wav=folder / (uuid4().hex + ".wav"), cancel_event=stop
        )
        wave, sr = sf.read(new.audio_path, dtype="float32")
        frames = round(target * sr)
        if abs(len(wave) - frames) > 0.05 * sr:
            raise ValueError("Không căn được câu vừa đọc. Bản cũ được giữ nguyên.")
        dest = folder / (uuid4().hex + ".wav")
        sf.write(dest, np.pad(wave[:frames], (0, max(0, frames - len(wave)))), sr)
        new.audio_path, new.actual_audio_sec = str(dest), frames / sr
    else:
        wave, sr = sf.read(new.audio_path, dtype="float32")
        if wave.ndim > 1:
            wave = wave.mean(axis=1)
        dest = folder / (uuid4().hex + ".wav")
        sf.write(dest, wave, sr)
        new_sec = len(wave) / sr
        new.audio_path, new.actual_audio_sec = str(dest), new_sec
        cut = tl.cuts[idx]
        new_source_in, new_source_out = cut.source_in, cut.source_out
        max_dur = float(tl.source_duration or 0.0)
        if cfg.edit_profile == "lucia_story_v1":
            span = max(0.2, new_sec)
            new_source_out = round(new_source_in + span, 3)
            if max_dur > 0 and new_source_out > max_dur:
                new_source_out = round(max_dur, 3)
                new_source_in = round(max(0.0, new_source_out - span), 3)
        tl.cuts[idx] = replace(
            cut,
            source_in=new_source_in,
            source_out=new_source_out,
            shots=[],
        )
        prev_end = new_source_out
        for j in range(idx + 1, len(tl.cuts)):
            c_next = tl.cuts[j]
            if c_next.source_in < prev_end - 0.001:
                shift = prev_end - c_next.source_in
                n_in = round(c_next.source_in + shift, 3)
                n_out = round(c_next.source_out + shift, 3)
                if max_dur > 0 and n_out > max_dur:
                    dur_j = max(0.1, c_next.source_out - c_next.source_in)
                    n_out = round(max_dur, 3)
                    n_in = round(max(0.0, n_out - dur_j), 3)
                tl.cuts[j] = replace(c_next, source_in=n_in, source_out=n_out, shots=[])
                prev_end = n_out
            else:
                break
    for cue in new.sub_timings:
        cue["end_offset"] = min(new.actual_audio_sec, cue["end_offset"])
    tl.script.segments[idx] = new
    tl.script.notes = script.notes
    tl.narration_signature = "edited-" + uuid4().hex
    tl.recording[str(sid)] = digest(dest)
    verify(cfg, tl, script, stop=stop)
    tl.save(cfg.output_dir / "timeline.json")
    return tl
