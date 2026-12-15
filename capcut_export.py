from __future__ import annotations

import json
import time
import uuid
import zipfile
from pathlib import Path

from config import ReviewConfig
from review_timeline import Timeline, output_spans, cut_ranges
from subtitle_engine import SubtitleCue, write_srt


def _us(seconds: float) -> int:
    return max(0, int(round(float(seconds) * 1_000_000)))


def export_capcut_draft(
    cfg: ReviewConfig,
    timeline: Timeline,
    out_zip: Path,
    scale: float = 1.05,
) -> Path:
    """
    Export timeline (video cuts, narration audio tracks, and SRT subtitles)
    to a CapCut / JianYing compatible draft archive (.zip), applying optional
    105% framing scale to push corner watermarks outside the canvas.
    """
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    spans = output_spans(cfg, timeline)
    total_sec = spans[-1][1] if spans else 0.0
    total_us = _us(total_sec)
    draft_id = str(uuid.uuid4()).upper()
    now_us = int(time.time() * 1_000_000)

    video_materials = []
    audio_materials = []
    text_materials = []
    video_segments = []
    audio_segments = []
    text_segments = []
    srt_cues: list[SubtitleCue] = []

    src_video_path = str(cfg.input_video.resolve())
    src_video_dur_us = _us(timeline.source_duration)

    for idx, (cut, seg, (t_start, t_end)) in enumerate(
        zip(timeline.cuts, timeline.script.segments, spans), 1
    ):
        t_dur = max(0.2, t_end - t_start)
        s_in = max(0.0, float(cut.source_in))
        s_out = max(s_in + 0.2, float(cut.source_out))
        s_dur = min(s_out - s_in, t_dur) if (s_out - s_in) > t_dur else (s_out - s_in)
        speed = 1.0

        v_mat_id = f"vid_mat_{idx}_{uuid.uuid4().hex[:8]}"
        v_seg_id = f"vid_seg_{idx}_{uuid.uuid4().hex[:8]}"
        video_materials.append(
            {
                "id": v_mat_id,
                "type": "video",
                "path": src_video_path,
                "material_name": cfg.input_video.name,
                "duration": src_video_dur_us,
                "width": cfg.video.width,
                "height": cfg.video.height,
            }
        )
        at=t_start
        ranges=cut_ranges(cut)
        for angle,(a,b) in enumerate(ranges):
            seg_len=(t_end-at) if angle+1==len(ranges) else round((b-a)*cfg.video.fps)/cfg.video.fps
            video_segments.append(
            {
                "id": v_seg_id + f"_{angle}",
                "material_id": v_mat_id,
                "source_timerange": {"start": _us(a), "duration": _us(seg_len if cut.shots else s_dur)},
                "target_timerange": {"start": _us(at), "duration": _us(seg_len)},
                "speed": speed,
                "volume": float(cfg.video.orig_audio_volume),
                "clip": {
                    "scale": {"x": float(scale), "y": float(scale)},
                    "transform": {"x": 0.0, "y": 0.0},
                    "rotation": 0.0,
                },
            }
            )
            at+=seg_len

        audio_path = str(Path(seg.audio_path).resolve()) if seg.audio_path else ""
        a_mat_id = f"aud_mat_{idx}_{uuid.uuid4().hex[:8]}"
        a_seg_id = f"aud_seg_{idx}_{uuid.uuid4().hex[:8]}"
        audio_materials.append(
            {
                "id": a_mat_id,
                "type": "extract_music",
                "path": audio_path,
                "name": Path(audio_path).name if audio_path else f"seg_{idx}.wav",
                "duration": _us(seg.actual_audio_sec or t_dur),
            }
        )
        audio_segments.append(
            {
                "id": a_seg_id,
                "material_id": a_mat_id,
                "source_timerange": {"start": 0, "duration": _us(seg.actual_audio_sec or t_dur)},
                "target_timerange": {"start": _us(t_start), "duration": _us(t_dur)},
                "speed": 1.0,
                "volume": 1.0,
            }
        )

        txt_clean = (seg.narration_text or "").strip()
        if txt_clean:
            srt_cues.append(SubtitleCue(len(srt_cues) + 1, t_start, t_end, txt_clean))
            t_mat_id = f"txt_mat_{idx}_{uuid.uuid4().hex[:8]}"
            t_seg_id = f"txt_seg_{idx}_{uuid.uuid4().hex[:8]}"
            text_materials.append(
                {
                    "id": t_mat_id,
                    "type": "subtitle",
                    "content": json.dumps({"text": txt_clean}, ensure_ascii=False),
                    "font_size": 7.0,
                }
            )
            text_segments.append(
                {
                    "id": t_seg_id,
                    "material_id": t_mat_id,
                    "target_timerange": {"start": _us(t_start), "duration": _us(t_dur)},
                }
            )

    ratio = "16:9" if cfg.video.width >= cfg.video.height else "9:16"
    draft_content = {
        "id": draft_id,
        "version": 360000,
        "fps": float(cfg.video.fps),
        "duration": total_us,
        "canvas_config": {
            "width": cfg.video.width,
            "height": cfg.video.height,
            "ratio": ratio,
        },
        "materials": {
            "videos": video_materials,
            "audios": audio_materials,
            "texts": text_materials,
        },
        "tracks": [
            {"id": f"trk_vid_{uuid.uuid4().hex[:8]}", "type": "video", "segments": video_segments},
            {"id": f"trk_aud_{uuid.uuid4().hex[:8]}", "type": "audio", "segments": audio_segments},
            {"id": f"trk_txt_{uuid.uuid4().hex[:8]}", "type": "text", "segments": text_segments},
        ],
    }

    draft_meta_info = {
        "draft_id": draft_id,
        "draft_name": cfg.movie_title or "Auto_Review_CapCut",
        "draft_fold_path": "",
        "tm_draft_create": now_us,
        "tm_draft_modified": now_us,
        "tm_duration": total_us,
    }

    tmp_srt = out_zip.with_suffix(".srt.tmp")
    write_srt(srt_cues, tmp_srt)
    try:
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "capcut_draft/draft_content.json",
                json.dumps(draft_content, ensure_ascii=False, indent=2),
            )
            zf.writestr(
                "capcut_draft/draft_meta_info.json",
                json.dumps(draft_meta_info, ensure_ascii=False, indent=2),
            )
            zf.write(tmp_srt, "capcut_draft/subtitles.srt")
    finally:
        tmp_srt.unlink(missing_ok=True)
    return out_zip
