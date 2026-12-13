"""Local Review Studio UI with cancellable jobs and project-scoped media."""

from __future__ import annotations
import argparse, json, os, secrets, socket, threading, time, re, webbrowser, zipfile, base64
from pathlib import Path
from dataclasses import asdict
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress
from urllib.parse import urlsplit
from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from config import ReviewConfig, VideoOutputConfig, ClipRuleConfig, SubtitleConfig, OmniVoiceConfig, check_cancelled
from scene_extractor import (
    HighlightClip,
    get_video_duration,
    compute_auto_target_duration,
    resolve_auto_crop,
    extract_highlights,
)
from vision_analyzer import analyze_clips_with_vision
from script_generator import (
    generate_review_script,
    ReviewScript,
    ScriptSegment,
    _sanitize_for_tts_and_platform,
    parse_srt_file,
)
from review_timeline import (
    Timeline,
    prepare_timeline,
    change_sentence,
    clip_for_cut,
    preview_cut,
    output_spans,
    export_timeline,
    validate_project,
    verify_narration,
    _phrases,
)
from story_outputs import deliver_documents, existing_documents, prose
from series_export import join_series
from metadata_generator import generate_seo_metadata, generate_thumbnail
from video_assembler import _probe_streams, _cut_normalized_clip
from studio_models import (
    catalog,
    discover,
    safe_error,
    writer,
    voice,
    require_voice,
    piper_install,
    sample,
    check_writer,
)
from tts_omnivoice import voice_report
from review_prompt import LABELS
import shutil
import subprocess
from fastapi.responses import Response

BASE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("REVIEW_PROJECTS", BASE / "du_an")).resolve()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
AUTH = None
POOL = ThreadPoolExecutor(3)
jobs = {}
locked = set()
mutex = threading.RLock()
PUBLIC_SETTINGS = set(
    "writer model vision vision_model genre style characters title duration whisper speed pause voice_provider voice_model voice direction emotion region resize ratio fps color crop top bottom cropfit volume music_volume music lang language export_srt burn intro outro zoom skip ranges worker_count series strict metadata sharp reference_text consent maxclip gap audio blocking".split()
)


@app.middleware("http")
async def protect(req: Request, call_next):
    if AUTH and not secrets.compare_digest(req.headers.get("authorization", "").encode(), AUTH):
        return PlainTextResponse(
            "Đăng nhập bằng tài khoản hiển thị trên PC.",
            401,
            headers={"WWW-Authenticate": 'Basic realm="Review Studio"'},
        )
    host = req.url.hostname
    if host not in ("localhost", "127.0.0.1", "::1"):
        import ipaddress

        try:
            allowed = AUTH and ipaddress.ip_address(host).is_private
        except ValueError:
            allowed = False
        if not allowed:
            return PlainTextResponse("Host không hợp lệ.", 403)
    if req.method == "POST" and (
        req.headers.get("x-studio") != "4"
        or (req.headers.get("origin") and urlsplit(req.headers["origin"]).netloc != req.headers.get("host"))
    ):
        return PlainTextResponse("Yêu cầu không hợp lệ.", 403)
    try:
        r = await call_next(req)
    except Exception as err:
        r = JSONResponse({"detail": safe_error(err)}, status_code=400)
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "SAMEORIGIN"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


def write_json(path, data):
    tmp = path.with_name(uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def folder(pid):
    if not re.fullmatch(r"[a-f0-9]{32}", pid) or not (ROOT / pid / "state.json").is_file():
        raise ValueError("Không tìm thấy dự án.")
    return ROOT / pid


def state(p):
    return read(p / "state.json")


def update(p, **kw):
    with mutex:
        data = state(p)
        data.update(kw, updated=time.time())
        write_json(p / "state.json", data)
        return data


def storage():
    ROOT.mkdir(exist_ok=True, parents=True)
    a = ROOT / "audio"
    a.mkdir(exist_ok=True)
    return a


def audio_file(token):
    if not token:
        return None
    if not re.fullmatch(r"[0-9a-f]{32}\.(wav|mp3|m4a|ogg|flac|webm|aac)", token):
        raise ValueError("Tệp audio không hợp lệ.")
    p = storage() / token
    if not p.is_file():
        raise ValueError("Cần nạp lại tệp âm thanh.")
    return p


def out(p, f):
    return f"/media/{p.name}/{Path(f).relative_to(p).as_posix()}"


def saved(p, files):
    return [{"name": Path(f).name, "url": out(p, Path(f))} for f in files if Path(f).is_file()]


def send(path, download=False):
    if not path.is_file():
        raise HTTPException(404, "Không tìm thấy tệp.")
    return FileResponse(path, filename=path.name if download else None)


@app.get("/")
def index():
    return send(BASE / "web/index.html")


app.mount("/web", StaticFiles(directory=BASE / "web"), name="web")


@app.get("/media/{pid}/{part:path}")
def media(pid: str, part: str, download: bool = False):
    p = folder(pid)
    f = (p / part).resolve()
    if not f.is_relative_to(p) or f.suffix.lower() not in {
        ".mp4",
        ".mkv",
        ".mov",
        ".webm",
        ".avi",
        ".m4v",
        ".wav",
        ".csv",
        ".txt",
        ".srt",
        ".jpg",
        ".zip",
    }:
        raise HTTPException(404)
    return send(f, download)


@app.get("/audio/{filename}")
def audio(filename: str, download: bool = False):
    return send(audio_file(filename), download)


@app.get("/api/init")
def init():
    storage()
    items = [state(p) for p in ROOT.iterdir() if (p / "state.json").is_file()]
    return dict(
        **catalog(),
        genres=LABELS,
        projects=sorted(items, key=lambda a: a.get("updated", 0), reverse=True),
        tools={k: bool(shutil.which(k)) for k in ("ffmpeg", "ffprobe")},
        running=[result(j) for j in jobs.values() if not j["done"]],
    )


def copy_file(upload, dest):
    with dest.open("wb") as f:
        shutil.copyfileobj(upload.file, f, 2**20)
    if not dest.stat().st_size:
        raise ValueError("Tệp trống.")


@app.post("/api/video")
def video(file: UploadFile = File(...)):
    storage()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"):
        raise ValueError("Hãy chọn MP4, MKV, MOV, WebM, AVI hoặc M4V.")
    p = ROOT / uuid4().hex
    p.mkdir()
    try:
        stem = re.sub(r'[\x00-\x1f\\/:*?"<>|#%]', "_", Path(file.filename).stem).strip(". ")[:92] or "Phim"
        src = p / ("Film_" + stem + ext)
        copy_file(file, src)
        duration = get_video_duration(src)
        stream = next((x for x in _probe_streams(src, None) if x["codec_type"] == "video"), None)
        if not stream or duration <= 0:
            raise ValueError("Video không có luồng hình hợp lệ.")
        data = dict(
            id=p.name,
            name=stem,
            original=src.name,
            seconds=duration,
            target=compute_auto_target_duration(duration),
            source=out(p, src),
            size=f"{stream['width']} × {stream['height']}",
            updated=time.time(),
            files=[],
            stage="Đã nhập",
            subs="",
            draft=[],
            settings={},
        )
        write_json(p / "state.json", data)
        return data
    except Exception:
        shutil.rmtree(p, ignore_errors=True)
        raise ValueError("Không mở được phim. Kiểm tra định dạng, dung lượng đĩa và FFmpeg.")


_preview_slots = threading.Semaphore(2)


@app.get("/api/still/{pid}")
def still(pid: str, ms: int):
    p = folder(pid)
    d = state(p)
    t = max(0, min(ms / 1000, d["seconds"] - 0.09))
    with _preview_slots:
        run = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-threads",
                "2",
                "-ss",
                f"{t:.3f}",
                "-i",
                str(p / d["original"]),
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                "-vf",
                "scale=480:-2,setsar=1",
                "-q:v",
                "4",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "pipe:1",
            ],
            capture_output=True,
            timeout=20,
        )
    if run.returncode or not run.stdout:
        raise HTTPException(422, "Chưa đọc được khung hình tại điểm cắt.")
    return Response(content=run.stdout, media_type="image/jpeg")


@app.post("/api/srt/{pid}")
def srt(pid: str, file: UploadFile = File(...)):
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise ValueError("Đợi dự án hoàn thành trước khi đổi phụ đề.")
        if file.size and file.size > 25000000:
            raise ValueError("Tệp SRT quá lớn.")
        tmp = p / "new.srt"
        copy_file(file, tmp)
        if not parse_srt_file(tmp):
            tmp.unlink(missing_ok=True)
            raise ValueError("Không thấy mốc hợp lệ. Dùng SRT mã hóa UTF-8.")
        tmp.replace(p / "input.srt")
        return update(p, subs=file.filename)


@app.post("/api/audio")
def upload_audio(file: UploadFile = File(...), kind: str = "ref"):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm", ".aac"):
        raise ValueError("Chọn WAV, MP3, M4A, AAC, OGG, FLAC hoặc WebM.")
    path = storage() / (uuid4().hex + ext)
    try:
        copy_file(file, path)
        if not any(x["codec_type"] == "audio" for x in _probe_streams(path, None)):
            raise ValueError("Không có âm thanh.")
        if kind == "ref":
            from tts_omnivoice import _reference_stats

            _reference_stats(path)
        return {
            "file": path.name,
            "message": voice_report(path).replace("**", "") if kind == "ref" else file.filename,
        }
    except Exception:
        path.unlink(missing_ok=True)
        raise


@app.post("/api/check/{kind}")
def check(kind: str, s: dict):
    if kind == "writer":
        return check_writer(s)
    if kind == "models":
        return discover(s, "model")
    if kind == "voices":
        return discover(s, "voice")
    if kind == "piper":
        return piper_install()
    if kind == "sample":
        return sample(s, storage(), audio_file(s.get("ref")) if s.get("voice_provider") == "local" else None)
    raise HTTPException(404)


def config(p, s, needs_voice=True):
    d = state(p)
    ref = audio_file(s.get("ref")) if needs_voice and s.get("voice_provider") == "local" else None
    vc = (
        voice(s, ref)
        if needs_voice
        else OmniVoiceConfig(mode="edge_tts", sentence_pause_ms=int(s.get("pause", 80)))
    )
    key = s.get("ratio", "16:9")
    side = int(s.get("resize", 720))
    if side not in (360, 540, 720, 1080, 1440, 2160):
        raise ValueError("Độ phân giải không hợp lệ.")
    w, h = {
        "16:9": (round(side * 16 / 9), side),
        "9:16": (side, round(side * 16 / 9)),
        "1:1": (side, side),
        "4:5": (side, round(side * 1.25)),
    }[key]
    w += w % 2
    h += h % 2
    crop = s.get("crop", "auto")

    def level(k, default=0):
        return min(1, max(0, float(s.get(k, default)) / 100))

    roster = []
    for line in s.get("characters", "").splitlines():
        name, _, role = line.replace("|", ":", 1).partition(":")
        if name.strip():
            roster.append(dict(name=name.strip()[:100], role=role.strip()[:300]))
    duration = int(float(s.get("duration", 0) or 0) * 60)
    lang = s.get("language", "vi")
    bg = audio_file(s.get("music"))
    fps = int(s.get("fps", 30))
    if fps not in (24, 25, 30, 50, 60):
        raise ValueError("FPS chưa được hỗ trợ.")
    return ReviewConfig(
        input_video=p / d["original"],
        output_dir=p,
        movie_title=str(s.get("title") or d["name"]).strip()[:100] or d["name"],
        content_type=s.get("genre", "movie_review"),
        review_style=s.get("style", "storyteller"),
        duration_mode="manual" if duration else "auto",
        target_duration_sec=duration or d["target"],
        source_srt=p / "input.srt" if d["subs"] else None,
        character_roster=roster,
        script_language=lang,
        whisper_model=s.get("whisper", "base"),
        ad_skip_mode=s.get("skip", "auto"),
        ad_skip_ranges=s.get("ranges", ""),
        llm=writer(s),
        omnivoice=vc,
        clips=ClipRuleConfig(max_clip_sec=float(s.get("maxclip", 14)), min_gap_sec=float(s.get("gap", 8))),
        video=VideoOutputConfig(
            width=w,
            height=h,
            fps=fps,
            crop_remove_hardsub=crop in ("auto", "manual"),
            auto_detect_sub_region=crop == "auto",
            crop_bottom_pct=level("bottom") if crop == "manual" else 0,
            crop_top_pct=level("top") if crop == "manual" else 0,
            blur_hardsub=crop == "blur",
            smart_face_reframe=s.get("cropfit") == "face",
            color_grade_anti_cid=s.get("color", "off") != "off",
            color_preset="custom" if s.get("color", "off") == "off" else s.get("color"),
            color_sharpness=float(s.get("sharp", 0.3)),
            intro_title_card=bool(s.get("intro")),
            outro_cta_card=bool(s.get("outro")),
            audio_pitch_shift=1,
            ken_burns=bool(s.get("zoom")),
            orig_audio_volume=level("volume", 4),
            bgm_path=str(bg) if bg else None,
            bgm_volume=level("music_volume", 8),
            audio_enhance_preset=s.get("audio", "clean_speech"),
        ),
        subtitles=SubtitleConfig(
            primary_lang=lang,
            extra_langs=[x for x in s.get("export_srt", []) if x != lang and x in ("vi", "en", "ja", "ko", "zh")],
            burn_in=bool(s.get("burn")),
        ),
    )


def project(p):
    d = state(p)
    data = read(p / "script.json")
    if data:
        sc = ReviewScript.from_dict(data)
        d.update(lines=[seg.narration_text for seg in sc.segments], review=prose(sc))
        report = p / "Loi_doc_du_kien_C_Kiem_tra.txt"
        if report.exists():
            d["report"] = report.read_text(encoding="utf-8")
    if (p / "timeline.json").exists() and data:
        project = Timeline.load(p / "timeline.json")
        d["cuts"] = [
            {
                **asdict(c),
                "text": seg.narration_text,
                "code": seg.editorial.get("sentence_code", str(c.sentence_id)),
                "start": span[0],
                "end": span[1],
                "audio": out(p, Path(seg.audio_path))
                if seg.audio_path and Path(seg.audio_path).is_relative_to(p)
                else "",
            }
            for c, seg, span in zip(project.cuts, project.script.segments, d.get("spans", []))
        ]
        d["candidates"] = [asdict(x) for x in project.candidates]
    return d


@app.get("/api/project/{pid}")
def get_project(pid: str):
    return project(folder(pid))


def manual_script(cfg, text):
    lines = [
        v for line in text.splitlines() for v in _phrases(_sanitize_for_tts_and_platform(line, cfg.script_language))
    ]
    if not lines:
        raise ValueError("Nhập lời dẫn, mỗi câu trên một dòng.")
    dur = get_video_duration(cfg.input_video)
    if dur / len(lines) < 0.5:
        raise ValueError("Có quá nhiều câu so với độ dài video.")
    size = min(cfg.clips.max_clip_sec, dur / len(lines))
    clips = []
    seg = []
    for n, t in enumerate(lines):
        start = (dur - size) * n / max(1, len(lines) - 1)
        clips.append(HighlightClip(n + 1, start, start + size, 1, "Chọn lại trong Timeline"))
        seg.append(ScriptSegment(n + 1, [n + 1], t, len(t.split()) / 3.8, pause_ms=cfg.omnivoice.sentence_pause_ms))
    sc = ReviewScript(
        cfg.movie_title,
        cfg.script_language,
        cfg.target_duration_sec,
        cfg.content_type,
        seg,
        dict(
            source=cfg.input_video.name,
            roster=cfg.character_roster,
            checks=["Kịch bản nhập tay. Các vị trí hình ban đầu phân bổ theo thứ tự câu. Duyệt lại từng đoạn."],
        ),
    )
    write_json(cfg.output_dir / "clips.json", [asdict(c) for c in clips])
    write_json(cfg.output_dir / "skip.json", [])
    write_json(cfg.output_dir / "scene_evidence.json", {})
    return sc


def draft(p, sc):
    docs = deliver_documents(p / "Loi_doc_du_kien.txt", sc, read(p / "scene_evidence.json", {}))
    write_json(p / "script.json", sc.to_dict())
    update(p, draft=saved(p, docs), stage="Có kịch bản", spans=[], files=[], combined=[])


def new_script(p, s, cfg, cb, stop, context):
    if s.get("writer") == "manual":
        sc = manual_script(cfg, s.get("manual", ""))
    else:
        if not cfg.llm.api_key:
            raise ValueError("Nhập khóa ở Kết nối AI hoặc chọn Tự nhập lời.")
        cfg.series_context = context
        cb(0.04, "Tìm cảnh chuyển và phân tích âm thanh")
        clips = extract_highlights(
            cfg.input_video,
            cfg.target_duration_sec,
            cfg.clips,
            cfg.ad_skip_mode,
            cfg.ad_skip_ranges,
            cfg.ad_skip_action,
            stop,
        )
        if not clips:
            raise ValueError("Không tìm thấy cảnh phù hợp. Kiểm tra thời lượng và các mốc bỏ qua.")
        cb(0.16, f"Đọc hình từ {len(clips)} cảnh")
        visuals = analyze_clips_with_vision(
            cfg.input_video, clips, cfg.llm, p / "keyframes", cfg.script_language, cancel_event=stop
        )
        check_cancelled(stop)
        cb(0.27, "Đối chiếu phụ đề và viết lời dẫn")
        sc = generate_review_script(cfg, clips, visual_descriptions=visuals, cancel_event=stop)
    draft(p, sc)
    return sc


def layout(cfg, sc, cb, stop):
    p = cfg.output_dir
    clips = [
        HighlightClip(**{k: x[k] for k in ("index", "start", "end", "score", "reason") if k in x})
        for x in read(p / "clips.json", [])
    ]
    if not clips:
        raise ValueError("Hãy viết kịch bản trước.")
    tl = prepare_timeline(
        cfg,
        sc,
        clips,
        read(p / "scene_evidence.json", {}),
        p / "timeline.json",
        lambda x, msg: cb(0.35 + x * 0.36, msg),
        cancel_event=stop,
    )
    update(p, stage="Đã tạo giọng", spans=output_spans(cfg, tl), files=[], combined=[])
    return tl


def bundle(p, files):
    paths = [Path(x) for x in files if Path(x).is_file()]
    name = "Tron_bo.zip" if p.name == "tron_bo" else "Thanh_pham.zip"
    tmp = p / "Thanh_pham.part"
    with zipfile.ZipFile(tmp, "w", allowZip64=True) as z:
        for f in paths:
            z.write(f, f.name)
    tmp.replace(p / name)
    return saved(p, [*paths, p / name])


def single(p, s, action, cb, stop, context=""):
    check_cancelled(stop)
    d = state(p)
    cfg = config(p, s, action not in ("script", "frame", "lines"))
    if context:
        cfg.video.intro_title_card = cfg.video.outro_cta_card = False
    if action == "frame":
        cb(0.04, "Dò vùng chữ và áp dụng bố cục")
        resolve_auto_crop(cfg, stop)
        dur = min(1, d["seconds"])
        start = max(0, min(float(s.get("at", 0)), d["seconds"] - dur))
        clip = HighlightClip(1, start, start + dur, 1)
        tmp = p / "xem_truoc.mp4"
        tmp_work = p / "xem_truoc_moi.mp4"
        _cut_normalized_clip(cfg.input_video, clip, dur, tmp_work, cfg, 1, stop, False)
        tmp_work.replace(tmp)
        return {
            "preview": out(p, tmp),
            "hint": f"Cắt trên {cfg.video.crop_top_pct * 100:.1f}% · dưới {cfg.video.crop_bottom_pct * 100:.1f}%",
        }
    if (
        action in ("voice", "auto", "revoice")
        and cfg.omnivoice.mode == "edge_tts"
        and not cfg.omnivoice.edge_voice.lower().startswith(cfg.script_language + "-")
    ):
        raise ValueError("Chọn giọng Edge cùng ngôn ngữ lời dẫn trong mục Giọng đọc.")
    if action in ("voice", "auto", "revoice") and cfg.omnivoice.mode == "piper_tts" and cfg.script_language != "vi":
        raise ValueError("VAIS đọc tiếng Việt. Chọn ngôn ngữ tiếng Việt hoặc giọng khác.")
    if action in ("voice", "auto", "revoice"):
        require_voice(cfg.omnivoice)
    if action in ("auto", "script"):
        sc = new_script(p, s, cfg, cb, stop, context)
    else:
        if not (p / "script.json").is_file():
            raise ValueError("Cần viết hoặc nhập lời trước.")
        sc = ReviewScript.from_dict(read(p / "script.json"))
        if sc.language != cfg.script_language:
            raise ValueError("Ngôn ngữ đã đổi. Hãy viết lại lời hoặc chọn ngôn ngữ cũ.")
    if action == "lines":
        lines = s.get("lines", [])
        if len(lines) != len(sc.segments):
            raise ValueError("Số đoạn đã thay đổi. Tải lại dự án.")
        for seg, line in zip(sc.segments, lines):
            t = _sanitize_for_tts_and_platform(line, sc.language)
            if not t:
                raise ValueError("Không để trống đoạn lời.")
            if seg.narration_text != t:
                seg.narration_text = t
                seg.editorial = {}
        draft(p, sc)
    if action in ("script", "lines"):
        return {"hint": f"Đã lưu {len(sc.segments)} đoạn lời."}
    if action in ("voice", "auto"):
        tl = layout(cfg, sc, cb, stop)
    else:
        if not (p / "timeline.json").exists() or not d.get("spans"):
            raise ValueError("Hãy tạo giọng và timeline trước.")
        tl = Timeline.load(p / "timeline.json")
        validate_project(cfg, tl, sc)
    if action == "revoice":
        changed = change_sentence(sc, tl, int(s["sid"]), s["line"])
        tl = layout(cfg, changed, cb, stop)
        draft(p, changed)
        update(p, spans=output_spans(cfg, tl), stage="Đã sửa giọng")
    if action in ("voice", "revoice"):
        return {"hint": f"Đã căn {len(tl.cuts)} đoạn theo âm thanh thật."}
    if action == "audit":
        differences = verify_narration(cfg, tl, cb)
        return {"audit": differences, "hint": f"{len(differences)} câu cần nghe lại."}
    if action in ("preview", "cut"):
        idx = tl.position(int(s["sid"]))
        cut = clip_for_cut(cfg, tl, idx, float(s["cin"]), float(s["cout"]))
        cb(0.35, "Dựng riêng đoạn đang chọn")
        f = preview_cut(cfg, tl, idx, cut)
        if action == "cut":
            tl.cuts[idx] = cut
            tl.save(p / "timeline.json")
            update(p, stage="Đã chỉnh cảnh", files=[], combined=[])
        return {
            "preview": out(p, f),
            "hint": "Đã lưu và dựng lại đoạn." if action == "cut" else "Bản xem thử, chưa thay điểm cắt.",
        }
    if action not in ("auto", "export"):
        raise ValueError("Tác vụ chưa được hỗ trợ.")
    cb(0.72, "Dựng hình, âm thanh và SRT")
    film, tracks = export_timeline(
        cfg, tl, lambda x, msg: cb(0.72 + 0.25 * x, msg), allow_draft=not s.get("strict", False), cancel_event=stop
    )
    files = [film, *(v for k, v in tracks.items() if not k.startswith("_")), *existing_documents(film)]
    warn = []
    if tracks.get("_warnings"):
        files.append(tracks["_warnings"])
        warn.append("Còn bản dịch cần kiểm tra.")
    if s.get("metadata"):
        try:
            if cfg.llm.api_key:
                f, _ = generate_seo_metadata(cfg, tl.script, p)
                files.append(f)
            generate_thumbnail(cfg.input_video, tl.candidates, cfg.movie_title, p / "thumbnail.jpg")
            files.append(p / "thumbnail.jpg")
        except Exception:
            warn.append("Chưa tạo đủ ảnh bìa hoặc mô tả.")
    isdraft = any(not c.approved and not c.match.startswith("AI ·") for c in tl.cuts)
    update(p, files=bundle(p, files), stage="Đã xuất nháp" if isdraft else "Đã xuất", combined=[])
    return {
        "film": film.name,
        "srt": tracks[cfg.subtitles.primary_lang].name,
        "draft": isdraft,
        "hint": f"Đã xuất {get_video_duration(film):.2f} giây. "
        + ("Còn cảnh cần duyệt. " if isdraft else "")
        + " ".join(warn),
    }


def result(j):
    return {k: v for k, v in j.items() if k != "stop"}


def work(j, s):
    ids = j["ids"]
    series = j["series"]
    memory = {"cast": {}}

    def task(i, pid):
        row = j["rows"][i]
        p = folder(pid)

        def cb(n, m):
            check_cancelled(j["stop"])
            row.update(percent=round(100 * n), message=m)

        try:
            cb(0.01, "Chuẩn bị")
            opts = dict(s)
            if len(ids) > 1:
                opts["title"] = state(p)["name"]
            if series:
                opts["intro"] = opts["outro"] = False
            context = (
                json.dumps({"episode": i + 1, "total": len(ids), "previous": memory}, ensure_ascii=False)
                if series
                else ""
            )
            ans = single(p, opts, j["action"], cb, j["stop"], context)
            if series:
                story = ReviewScript.from_dict(read(p / "script.json"))
                memory.update({k: story.notes.get(k) for k in ("question", "last_clip", "episode", "open_threads")})
                memory["tail"] = prose(story)[-1500:]
                for item in story.notes.get("cast", []):
                    memory["cast"][item["name"]] = item
            if j["action"] not in ("frame", "preview", "audit"):
                update(
                    p,
                    settings={
                        k: opts[k] for k in PUBLIC_SETTINGS if k in opts and k not in ("consent", "reference_text")
                    },
                )
            row.update(percent=100, ok=True, message=ans["hint"], data=ans)
        except Exception as exc:
            row.update(ok=False, message="Đã dừng." if j["stop"].is_set() else safe_error(exc))

    try:
        if series:
            for i, pid in enumerate(ids):
                task(i, pid)
                if not j["rows"][i].get("ok"):
                    for item in j["rows"][i + 1 :]:
                        item.update(message="Chờ sửa tập trước.", ok=False)
                    break
            if all(row.get("ok") for row in j["rows"]) and not j["stop"].is_set():
                j["message"] = "Đang ghép bộ và cộng dồn thời gian phụ đề"
                episodes = [
                    (folder(pid) / r["data"]["film"], folder(pid) / r["data"]["srt"])
                    for pid, r in zip(ids, j["rows"])
                ]
                p = folder(ids[0])
                outdir = p / "tron_bo"
                outdir.mkdir(exist_ok=True)
                files = join_series(episodes, outdir, draft=any(r["data"]["draft"] for r in j["rows"]))
                bundle(outdir, files)
                files = saved(p, [*map(Path, files), outdir / "Tron_bo.zip"])
                j["combined"] = files
                update(p, combined=files)
                j["message"] = "Đã ghép trọn bộ. Tệp nằm trong dự án tập đầu tiên."
        else:
            with ThreadPoolExecutor(max_workers=max(1, min(len(ids), 20, int(s.get("worker_count", 2))))) as pool:
                futures = [pool.submit(task, i, pid) for i, pid in enumerate(ids)]
                for f in as_completed(futures):
                    f.result()
    except Exception as e:
        j["error"] = safe_error(e)
    finally:
        with mutex:
            locked.difference_update(ids)
            j["done"] = True


@app.post("/api/run/{action}")
def run(action: str, s: dict):
    ids = s.pop("ids", [])
    if action not in ("script", "lines", "voice", "export", "auto", "preview", "cut", "revoice", "audit", "frame"):
        raise ValueError("Chọn tác vụ hợp lệ.")
    if not isinstance(ids, list) or not 1 <= len(ids) <= 20 or len(set(ids)) != len(ids):
        raise ValueError("Chọn từ 1 đến 20 phim khác nhau.")
    if len(ids) > 1 and (action != "auto" or s.get("writer") == "manual"):
        raise ValueError("Chọn AI viết kịch bản khi chạy nhiều phim.")
    series = bool(len(ids) > 1 and s.get("series"))
    if series:
        ids.sort(
            key=lambda x: [
                int(v) if v.isdigit() else v.casefold() for v in re.split(r"(\d+)", state(folder(x))["name"])
            ]
        )
    rows = [dict(name=state(folder(pid))["name"], message="Đang chờ", percent=0) for pid in ids]
    with mutex:
        if set(ids) & locked:
            raise ValueError("Dự án đang chạy. Đợi hoàn tất hoặc dừng tác vụ hiện tại.")
        for key in list(jobs):
            if len(jobs) > 50 and jobs[key]["done"]:
                del jobs[key]
        jid = uuid4().hex
        locked.update(ids)
        j = jobs[jid] = dict(
            id=jid, action=action, ids=ids, series=series, stop=threading.Event(), rows=rows, done=False
        )
        POOL.submit(work, j, s)
    return {"id": jid}


@app.get("/api/job/{jid}")
def get_job(jid: str):
    if jid not in jobs:
        raise HTTPException(404, "Không còn tiến trình. Mở lại dự án.")
    return result(jobs[jid])


@app.post("/api/cancel/{jid}")
def cancel(jid: str):
    if jid in jobs:
        jobs[jid]["stop"].set()
    return {"message": "Đã yêu cầu dừng. Chờ bước đang chạy kết thúc."}


def launch():
    import uvicorn

    global AUTH
    parser = argparse.ArgumentParser()
    parser.add_argument("--lan", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=7860)
    a = parser.parse_args()
    address = "0.0.0.0" if a.lan else "127.0.0.1"
    port = a.port
    for port in range(a.port, a.port + 20):
        try:
            with socket.socket() as probe:
                probe.bind((address, port))
            break
        except OSError:
            continue
    else:
        raise SystemExit("Không có cổng trống. Hãy chọn --port khác.")
    if a.lan:
        user = os.getenv("REVIEW_LAN_USER", "studio")
        pw = os.getenv("REVIEW_LAN_PASSWORD") or secrets.token_urlsafe(12)
        AUTH = b"Basic " + base64.b64encode((user + ":" + pw).encode())
        print("Mạng Wi-Fi riêng. Tài khoản", user, "· Mật khẩu", pw)
        with suppress(OSError):
            for ip in set(socket.gethostbyname_ex(socket.gethostname())[2]):
                if not ip.startswith("127."):
                    print(f"Trên điện thoại mở http://{ip}:{port}")
    url = f"http://127.0.0.1:{port}"
    print("Review Studio 4 ·", url)
    if not a.no_browser:
        threading.Timer(1.3, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=address, port=port, log_level="warning", access_log=False)


if __name__ == "__main__":
    launch()
