"""Auto Review Studio 7.74 R9. Local smoke and production execution are separate."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import coverage774
import free_ai_router774 as router
import movie742
import quick768
import vision774


def probe_video(path: Path) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of", "json", str(path),
        ],
        text=True,
    )
    return json.loads(out)


def _check_tts_available() -> dict:
    available = {}
    for mod, label in (
        ("edge_tts", "edge_tts"),
        ("piper", "piper_offline"),
        ("vieneu", "vieneu_tts"),
        ("kokoro", "kokoro"),
    ):
        try:
            __import__(mod)
            available[label] = True
        except Exception:
            available[label] = False
    return available


def _check_subtitle_streams(path: Path) -> list[dict]:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "s",
                "-show_entries", "stream=index,codec_name:stream_tags=language,title",
                "-of", "json", str(path),
            ],
            text=True,
        )
        return json.loads(out).get("streams", [])
    except Exception:
        return []


def run_8_step_smoke(video: Path, out_dir: Path | None = None) -> dict:
    """Component checks only. Does not certify a review or all eight stages."""
    timings = {}
    report: dict = {"video": str(video), "steps": {}, "honest_notes": []}

    # Probe
    report["mode"]="smoke-test"
    report["production_pass"]=False
    t0 = time.monotonic()
    info = probe_video(video)
    import trim_policy774
    duration = trim_policy774.source_info(video)["duration"]
    vstream = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    astream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    timings["probe"] = round(time.monotonic() - t0, 3)
    report["probe"] = {
        "duration_s": round(duration, 3),
        "width": vstream.get("width"),
        "height": vstream.get("height"),
        "video_codec": vstream.get("codec_name"),
        "audio_ok": bool(astream),
    }

    # Step 1: Subtitle / embedded track discovery + real asr773.status() + batch741.settings()
    import asr773, batch741
    t1 = time.monotonic()
    srt_sidecars = list(video.parent.glob(f"{video.stem}*.srt"))
    sub_streams = _check_subtitle_streams(video)
    prod_opts = batch741.settings({"mode": "review", "writer": "auto", "trim_mode774": "skip"})
    timings["step1_subtitles"] = round(time.monotonic() - t1, 3)
    report["steps"]["step1_subtitles"] = {
        "sidecar_srts": [str(p.name) for p in srt_sidecars],
        "embedded_streams": sub_streams,
        "asr_status": asr773.status(),
        "batch741_stages": batch741.STAGES,
        "default_trim_mode": prod_opts.get("trim_mode774", "skip"),
        "status": "OK" if (srt_sidecars or sub_streams) else "NEEDS_WHISPER_VULKAN",
    }

    # Step 2: Cut safety guard (production enforce_cut_safety)
    t2 = time.monotonic()
    bad_zones = [[0.0, min(239.0, duration * 0.52)], [min(300.0, duration * 0.65), min(395.0, duration * 0.86)]]
    safe_zones, warns = coverage774.enforce_cut_safety(bad_zones, duration)
    timings["step2_cut_safety"] = round(time.monotonic() - t2, 3)
    import trim_policy774 as _trim
    _t_skip = _trim.build_trim_plan("skip", duration)
    _t_man = _trim.build_trim_plan("manual", duration, manual_cfg={"cut_head_s": round(min(2.0, duration * 0.1),3)})
    _t_ai_err = _trim.build_trim_plan("ai", duration, ai_error="simulated AI error")
    report["steps"]["step2_trim_modes"] = {
        "skip_keeps_100pct": _t_skip["zones"] == [],
        "manual_cuts_head": len(_t_man["zones"]) == 1,
        "ai_error_keeps_100pct": _t_ai_err["zones"] == [],
    }
    gap_res = _trim.recover_all_subtitle_gaps(str(video), [], duration, whisper_fn=None, min_gap_s=8.0)
    report["steps"]["step2_gap_vad"] = {
        "vad_backend": gap_res["vad_backend"],
        "is_speech_vad": gap_res["is_speech_vad"],
        "gaps_found": gap_res["gaps_found"],
        "message": gap_res["message"],
    }
    report["steps"]["step2_cut_safety"] = {
        "overcut_test_kept_zones": safe_zones,
        "warnings": [w["code"] for w in warns],
        "status": "PASS" if safe_zones == [] else "FAIL",
    }

    # Step 3: Real frame sampling via quick768.sample (with dark/blur retry)
    t3 = time.monotonic()
    ev_in = min(10.0, max(0.0, duration * 0.1))
    ev_out = min(duration - 0.5, max(ev_in + 3.0, min(40.0, duration * 0.5)))
    events = [{"source_in": ev_in, "source_out": ev_out}]
    labels, images = quick768.sample(video, events, None)
    timings["step3_vision_sample"] = round(time.monotonic() - t3, 3)
    report["steps"]["step3_vision_sample"] = {
        "frames_sampled": len(labels),
        "contact_sheets": len(images),
        "status": "PASS" if len(labels) >= 1 and len(images) >= 1 else "FAIL",
    }

    # Step 4: REAL OCR from frames + cross_verify_movie_identity (NO video.stem fake!)
    t4 = time.monotonic()
    ocr_res = movie742.extract_ocr_texts_from_video(video, max_frames=5)
    ident = movie742.cross_verify_movie_identity(
        video.name,
        ocr_texts=ocr_res.get("texts") or [],
    )
    timings["step4_identity_ocr"] = round(time.monotonic() - t4, 3)
    report["steps"]["step4_identity_ocr"] = {
        "ocr_available": ocr_res.get("ocr_available"),
        "ocr_backend": ocr_res.get("backend"),
        "ocr_texts_count": len(ocr_res.get("texts") or []),
        "ocr_note": ocr_res.get("note", ""),
        "verified_title": ident.get("verified_title"),
        "verified_episode": ident.get("verified_episode"),
        "conflict": ident.get("conflict"),
        "confidence": ident.get("confidence"),
    }
    if not ocr_res.get("ocr_available"):
        report["honest_notes"].append(
            "Chưa cài backend OCR (rapidocr_onnxruntime / pytesseract / easyocr); không giả lập OCR bằng tên file."
        )

    # Step 5: TTS offline availability check
    t5 = time.monotonic()
    tts_avail = _check_tts_available()
    timings["step5_tts_check"] = round(time.monotonic() - t5, 3)
    report["steps"]["step5_tts_check"] = {
        "backends": tts_avail,
        "status": "OK" if any(tts_avail.values()) else "NO_TTS_BACKEND_INSTALLED",
    }

    # Step 6: Timeline coverage guard (strict R4 60% threshold + duplicate check)
    t6 = time.monotonic()
    ref_dur = duration if duration >= 120.0 else 459.314
    cov_bad_14s = coverage774.check_coverage(14.792, 4, ref_dur)
    cov_bad_50 = coverage774.check_coverage(ref_dur * 0.50, max(12, int(ref_dur / 20)), ref_dur)
    cov_ok_62 = coverage774.check_coverage(ref_dur * 0.62, max(12, int(ref_dur / 15)), ref_dur)
    timings["step6_coverage_guard"] = round(time.monotonic() - t6, 3)
    ke_sample = coverage774.build_key_events_from_cues_and_scenes(
        [{"id": 1, "source_in": 0.0, "source_out": min(20.0, ref_dur), "summary": "Trương Tiểu Phàm bước vào Thanh Vân Môn"}],
        [],
    )
    ke_miss = coverage774.evaluate_key_events_coverage(ke_sample, [{"a": 0.0, "b": 20.0, "text": "Cảnh chuyển sang khu rừng tối."}])
    report["steps"]["step6_coverage_guard"] = {
        "reference_duration_s": round(ref_dur, 3),
        "min_ratio": 0.60,
        "rejects_14s_4lines": (not cov_bad_14s["ok"]) and cov_bad_14s["expand_script_needed"],
        "rejects_50pct": (not cov_bad_50["ok"]) and cov_bad_50["expand_script_needed"],
        "accepts_62pct": cov_ok_62["ok"],
        "key_events_text_check_catches_miss": ke_miss["story_coverage_ratio"] == 0.0,
        "status": "PASS" if (not cov_bad_14s["ok"] and not cov_bad_50["ok"] and cov_ok_62["ok"] and ke_miss["story_coverage_ratio"] == 0.0) else "FAIL",
    }

    # Step 7 & 8: Real FFmpeg 16:9 encode of a short preview clip + vision774.inspect_output
    t78 = time.monotonic()
    clip_dur = min(6.0, max(2.0, duration - 1.0))
    work_out = out_dir or Path(tempfile.mkdtemp(prefix="ars774_r2_"))
    work_out.mkdir(parents=True, exist_ok=True)
    out_mp4 = work_out / f"preview_16x9_{time.time_ns()}.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{ev_in:.2f}", "-t", f"{clip_dur:.2f}", "-i", str(video),
            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(out_mp4),
        ],
        check=True,
    )
    qc = vision774.inspect_output(out_mp4, clip_dur, None)
    report["smoke_probe"]=vision774.validate_final(out_mp4,clip_dur,0)
    report["production_pass"]=False
    timings["step7_8_encode_and_qc"] = round(time.monotonic() - t78, 3)
    report["steps"]["step7_8_encode_and_qc"] = {
        "output_file": str(out_mp4),
        "ratio": qc.get("ratio"),
        "samples": qc.get("samples"),
        "status": "PASS" if qc.get("ratio") == "16:9" else "FAIL",
    }

    report["timings_s"] = timings
    report["ai_providers"] = router.provider_summary()
    return report



def production(video, out_dir, args, report):
    import threading, shutil, os
    from fastapi import UploadFile
    import studio_server as host
    import batch741 as batch
    import trim_policy774 as trim
    from uuid import uuid4
    info=trim.source_info(video)
    cfg=trim.confirmed_config(info,args.cut_head,args.cut_tail,True)
    report.update(mode="production",source=video.name,trim=cfg,production_pass=False)
    if args.resume:
        b=batch.load(args.resume)
        if b["running"] or len(b["rows"])!=1: raise ValueError("Chỉ tiếp tục lô một tập đang nghỉ.")
        pid=b["rows"][0]["id"]
        if batch.trim_source(b,pid)["source"]!=info["source"]: raise ValueError("Tệp khác nguồn khi lưu.")
        if b["edits"].get(pid,{}).get("trim774")!=cfg:raise ValueError("Không tự thay mốc khi tiếp tục.")
    else:
        overrides={}
        if args.settings:
            raw=json.loads(Path(args.settings).read_text(encoding="utf-8-sig"))
            overrides=raw.get("opts",raw)
        if args.from_batch:
            overrides=batch.load(args.from_batch)["opts"].copy()
        if args.allow_free_gemini:
            overrides.update(cloud_sub=True,gemini_free_confirmed764=True)
        overrides.update(mode="review",combined=False,gemini_billing_mode="free",gemini_paid_confirmed764=False)
        with video.open("rb") as f:
            project=host.video(UploadFile(f,filename=video.name))
        pid=project["id"]
        sub=video.with_suffix(".srt")
        if sub.is_file():shutil.copyfile(sub,host.folder(pid)/"input.srt")
        b=batch.create(dict(ids=[pid],opts=batch.review_options(overrides)))
        batch.set_trim(b,pid,dict(cfg,rev=b["rev"]))
    report.update(batch_id=b["id"],project_id=pid)
    stop=threading.Event()
    batch.begin(b,dict(end=8,auto764=True,rev=b["rev"]),synchronous=True,stop_event=stop)
    r=b["rows"][0]
    project=host.folder(pid)
    timeline=batch.data(b,project,6)
    report.update(timings_s=b.get("timings"),phase_times_s=b.get("phase_seconds772"),steps=r.get("steps",{}),
        status=b["status"],message=b["message"],checkpoint=r.get("checkpoint9"),subtitles=r.get("subs"),
        model=r.get("gemini_model_used764"),coverage=timeline.get("coverage774"),error=r.get("message"),
        raw_count=r.get("raw_count"),elapsed=b["elapsed"])
    report.update(engine=batch.data(b,project,8).get("stats",{}).get("encoder"),
                  asr_device=r.get("asr_gap_device9"),story=timeline.get("key_events_coverage774"),
                  rights=timeline.get("rights9"),attempt_history=b.get("history",[]))
    if b["status"]!="done" or r.get("done")!=8: raise RuntimeError(b["message"])
    paths=[project/p for p in batch.data(b,project,8).get("artifacts",[])]
    movies=[p for p in paths if p.suffix.lower()==".mp4"]
    if not movies or not timeline.get("parts") or not batch.data(b,project,5).get("rows"):
        raise RuntimeError("Thiếu video, timeline hoặc giọng đọc.")
    movie=max(movies,key=lambda p:p.stat().st_size)
    report["final_probe"]=vision774.validate_final(movie,timeline["duration"],.60*(info["duration"]-cfg["cut_head_s"]-cfg["cut_tail_s"]))
    destination=out_dir/("Review_"+b["id"][:8]+"_"+uuid4().hex[:8])
    destination.mkdir()
    for f in paths:
        if f.is_file():shutil.copy2(f,destination/f.name)
    report.update(output=str(destination/movie.name),production_pass=True)

def main():
    parser=argparse.ArgumentParser(description="Kiểm thử Auto Review Studio 7.74 FINAL R9")
    parser.add_argument("video",type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke-test",action="store_true",help="Chỉ kiểm tra thành phần")
    mode.add_argument("--run-pipeline",action="store_true",help="Chạy sản xuất 1–8 như giao diện")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--cut-head")
    parser.add_argument("--cut-tail")
    parser.add_argument("--allow-free-gemini",action="store_true",help="Xác nhận dự án Free Tier và cho phép gửi phụ đề, bảng ảnh theo cấu hình")
    opts=parser.add_mutually_exclusive_group()
    opts.add_argument("--settings")
    opts.add_argument("--from-batch")
    opts.add_argument("--resume")
    args=parser.parse_args()
    if args.run_pipeline and None in (args.cut_head,args.cut_tail):parser.error("Cần --cut-head và --cut-tail")
    if not args.video.is_file():parser.error("Không tìm thấy phim")
    args.out.mkdir(exist_ok=True,parents=True)
    start=time.monotonic()
    report={"production_pass":False,"mode":"production" if args.run_pipeline else "smoke"}
    rc=0
    try:
        if args.run_pipeline:
            production(args.video.resolve(),args.out.resolve(),args,report)
        else:
            report=run_8_step_smoke(args.video.resolve(),args.out.resolve())
            if any(x.get("status")=="FAIL" for x in report["steps"].values()):rc=1
    except Exception as exc:
        import re
        report["failure"]=re.sub(r"AIza[\w-]+","[redacted]",str(exc))
        rc=1
    report["wall_seconds"]=round(time.monotonic()-start,3)
    try:
        import psutil
        info=psutil.Process().memory_info()
        report["process_memory_bytes"]=dict(rss=info.rss,peak_working_set=getattr(info,"peak_wset",None))
    except (OSError,ImportError):pass
    import re
    text=re.sub(r"AIza[\w-]+|(?i:(?<=key=)[^&\s\"]+)", "[redacted]",json.dumps(report,ensure_ascii=False,indent=2,default=str))
    from uuid import uuid4
    path=args.out/(("pipeline" if args.run_pipeline else "smoke")+"_"+uuid4().hex[:8]+".json")
    path.write_text(text,encoding="utf-8")
    print(text)
    return rc

if __name__=="__main__":
    raise SystemExit(main())

