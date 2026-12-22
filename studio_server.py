"""Local Review Studio UI with cancellable jobs and project-scoped media."""

from __future__ import annotations
import sys
import studio_quota as quota
import argparse, json, os, secrets, shutil, socket, threading, time, traceback, re, webbrowser, zipfile, base64
from studio_log import log_event, recent_logs, reset_job_sink, set_job_sink
from pathlib import Path
from dataclasses import asdict, replace
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress, contextmanager
from urllib.parse import urlsplit
from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from config import (
    ReviewConfig,
    VideoOutputConfig,
    ClipRuleConfig,
    SubtitleConfig,
    OmniVoiceConfig,
    RenderCancelledError,
    check_cancelled,
)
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
    load_source_dialogue,
    extract_accurate_source_srt,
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
    _narration_signature,
    _phrases,
)
from story_outputs import deliver_documents, existing_documents, prose
from series_export import join_series
from metadata_generator import generate_seo_metadata, generate_thumbnail
from video_assembler import _probe_streams, _cut_normalized_clip
from studio_models import (
    PIPER,
    catalog,
    WRITERS,
    VOICES,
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
import subprocess
from fastapi.responses import Response

BASE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("REVIEW_PROJECTS", BASE / "du_an")).resolve()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
AUTH = None
POOL = ThreadPoolExecutor(5)
MAX_CONCURRENT_JOBS = 5
JOBS_HISTORY_PATH = Path(__file__).resolve().parent / "jobs_history.json"


def _serialize_job(job: dict) -> dict:
    data = {k: v for k, v in job.items() if k not in ("stop", "rows")}
    data["rows"] = []
    for r in job.get("rows") or []:
        row = {k: v for k, v in r.items() if k != "_clock"}
        if "logs" in row:
            row["logs"] = list(row["logs"])
        data["rows"].append(row)
    return data


def _save_jobs_history():
    try:
        with mutex:
            recent = sorted(jobs.values(), key=lambda x: float(x.get("started_at") or 0), reverse=True)[:30]
            payload = [_serialize_job(j) for j in recent]
        write_json(JOBS_HISTORY_PATH, payload)
    except Exception:
        pass


def _load_jobs_history():
    try:
        if not JOBS_HISTORY_PATH.is_file():
            return
        rows = read(JOBS_HISTORY_PATH, [])
        if not isinstance(rows, list):
            return
        for item in rows:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            item = dict(item)
            if not item.get("done"):
                item["done"] = True
                if not item.get("error") and not item.get("cancelled"):
                    item["error"] = "Phiên chạy trước bị ngắt khi máy chủ tắt. Bấm Tiếp tục / Chạy lại để xử lý tiếp."
                    item["message"] = "Cần chạy tiếp"
            item["stop"] = threading.Event()
            jobs.setdefault(item["id"], item)
    except Exception:
        pass


_load_jobs_history()
jobs = {}
locked = set()
mutex = threading.RLock()
PUBLIC_SETTINGS = set(
    "clean740 music740 head740 head_owner740 plan740 fast740 gpu740 yt_title740 yt_hook740 yt_frame740 yt_description740 yt_tags740 offline_pipeline local_vision_model local_vision_policy edit_profile review_policy review_policy_version perspective focus audio_track subtitle_force subtitle_mode subtitle_ocr subtitle_quality subtitle_screen_lang subtitle_region subtitle_audio_track yt_ai writer model_policy billing_mode free_project_confirmed model vision vision_model backup_model search_names name_map ai_audit translation_writer dialogue_lang cit_threads take take_srt genre style characters story_context story_url grounded source_audio title duration whisper speed pause voice_provider voice_model voice direction emotion region resize ratio fps color crop top bottom cropfit music_volume music lang language export_srt burn intro outro zoom skip ranges worker_count series series_mode series_order series_title strict metadata sharp reference_text consent maxclip gap audio blocking economy ai_rpm tts_rpm retries".split()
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
    if req.method in ("POST", "DELETE") and (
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
    data = read(p / "state.json")
    if data:
        for key in ("settings", "recovery"):
            if isinstance(data.get(key), dict):
                data[key].pop("cit_api_key", None)
    return data


def update(p, **kw):
    with mutex:
        data = state(p)
        data.update(kw, updated=time.time())
        write_json(p / "state.json", data)
        return data


def display_state(p):
    """Expose compilation outputs/recovery without overwriting the episode's own state."""
    d = state(p)
    if d.get("compilation_recovery"):
        d["recovery"] = d["compilation_recovery"]
    if d.get("compilation_files"):
        d["combined"] = list({x["url"]: x for x in [*(d.get("combined") or []), *d["compilation_files"]]}.values())
    return d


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
    mtype = "video/mp4" if path.suffix.lower() == ".mp4" else None
    return FileResponse(path, media_type=mtype, filename=path.name if download else None)


@app.get("/")
def index():
    return FileResponse(
        BASE / "web/app741.html",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
    )


app.mount("/web", StaticFiles(directory=BASE / "web"), name="web")


@app.get("/media/{pid}/{part:path}")
def media(pid: str, part: str, download: bool = False):
    p = folder(pid)
    f = (p / part).resolve()
    if any(x.startswith(".pending765_") for x in f.parts) or (f.name.startswith(("Tap_", "Tong_hop"))
            and f.suffix.lower() in {".mp4",".mkv",".zip"} and "_741" in f.parts and not f.parent.name.startswith("out_")):
        raise HTTPException(404)
    if not f.is_relative_to(p) or f.suffix.lower() not in {
        ".mp4",
        ".mkv",
        ".mov",
        ".webm",
        ".avi",
        ".m4v",
        ".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac",
        ".csv",
        ".txt",
        ".srt", ".vtt", ".ass", ".json",
        ".jpg",
        ".zip",
    }:
        raise HTTPException(404)
    published_qc = re.fullmatch(r"_741/[a-f0-9]{32}/out_[a-f0-9]{10}/(?:Tap_\d{2}|Tong_hop)\.qc4layer\.json",
                                f.relative_to(p).as_posix())
    if f.suffix.lower() == ".json" and not published_qc and (f.parent != p or f.name not in {
        "Kiem_tra_SRT.json", "subtitle_report732.json", "media_check733.json", "source_health738.json", "performance737.json"
    }):
        raise HTTPException(404)
    return send(f, download)


@app.get("/audio/{filename}")
def audio(filename: str, download: bool = False):
    return send(audio_file(filename), download)


def default_voice_path():
    return ROOT / "default_voice.json"


def load_default_voice():
    p = default_voice_path()
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        token = str(data.get("ref") or "").strip()
        ref_text = str(data.get("reference_text") or "").strip()
        consent = bool(data.get("consent"))
        clone = data.get("voice_provider") == "vieneu_clone"
        if not token or (not ref_text and not clone) or not consent:
            return None
        if not audio_file(token):
            return None
        return {
            "ref": token,
            "reference_text": ref_text,
            "consent": True,
            "message": str(data.get("message") or "").strip(),
            "voice_provider": "vieneu_clone" if clone else "local",
            "voice_model": data.get("voice_model"),
        }
    except Exception:
        return None


def defaults():
    # Read only public, registered names. Never return connection secrets or private URLs.
    writer_kind = {"gemini": "gemini", "openai": "openai", "openai_compatible": "custom"}.get(
        os.getenv("LLM_PROVIDER"), "gemini"
    )
    models = WRITERS[writer_kind][3]

    def public_model(variable, fallback):
        value = (os.getenv(variable) or "").strip().removeprefix("models/")
        if (
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,99}", value)
            and not re.search(r"://|sk-|AIza|AQ\.|^hf_|token|key=", value, re.I)
            and (
                value == "auto"
                or value in models
                or writer_kind == "custom"
                or value.startswith(("gemini-", "gpt-", "o1-", "o3-", "o4-"))
            )
        ):
            return value
        return fallback

    selected = public_model("LLM_MODEL", models[0])
    dv = load_default_voice()
    mode = dv["voice_provider"] if dv else os.getenv("OMNIVOICE_MODE", "edge_tts")
    if mode == "cit_tts":
        mode = "vieneu_tts"
    from offline736 import LOCAL_VOICES
    if mode not in LOCAL_VOICES:
        mode = "vieneu_tts"
    table = VOICES[mode][2]
    var = {"gemini_tts": "GEMINI_TTS", "openai_tts": "OPENAI_TTS", "elevenlabs_tts": "ELEVENLABS"}.get(mode, "")
    model = os.getenv(var + "_MODEL") if var else None
    if dv:
        model = dv.get("voice_model")
    model = model if model in table else next(iter(table))
    name = os.getenv(var + "_VOICE" if var else "EDGE_TTS_VOICE")
    if mode == "vieneu_tts":
        name = os.getenv("VIENEU_TTS_VOICE", "Thiện Minh")
    return dict(
        writer=writer_kind,
        offline_pipeline=True, local_vision_model="qwen2.5vl:3b", local_vision_policy="auto",
        model_policy="latest" if writer_kind in ("gemini", "openai", "openrouter") else "manual",
        billing_mode=__import__("model_access").default_mode(writer_kind),
        free_project_confirmed=False,
        model="auto" if writer_kind in ("gemini", "openai") else selected,
        vision_model="" if writer_kind in ("gemini", "openai") else public_model("LLM_VISION_MODEL", ""),
        voice_provider=mode,
        voice_model=model,
        voice=name if name in table[model] else next(iter(table[model]), ""),
        ai_rpm=limit(os.getenv("REVIEW_AI_RPM"), 30),
        tts_rpm=limit(os.getenv("REVIEW_TTS_RPM"), 24),
        retries=limit(os.getenv("REVIEW_RETRIES"), 2, 4),
        default_voice=dv,
    )


def limit(n, default, maximum=600):
    try:
        return min(maximum, max(0, int(n)))
    except (TypeError, ValueError, OverflowError):
        return default


# PC preferences are separate from project/media state. Never persist raw API keys.
PREFERENCE_FIELDS = PUBLIC_SETTINGS - set("head_owner740 head740 yt_title740 yt_tags740 yt_description740 yt_frame740 yt_hook740 title characters story_context story_url name_map focus skip ranges take take_srt music reference_text consent free_project_confirmed subtitle_force series_title".split())


def read_preferences():
    try:
        data = read(ROOT / "studio_preferences735.json", {}) or {}
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def free_key_signature(s):
    from config import split_api_keys
    import hashlib
    # Only the primary Gemini key set is allowed in Free mode (no paid fallback).
    if s.get("writer") != "gemini" or s.get("billing_mode") != "free":
        return ""
    keys = sorted(set(split_api_keys(str(s.get("writer_key") or "").strip() or os.getenv(WRITERS["gemini"][1], ""))))
    if not keys:
        return ""
    return hashlib.sha256(json.dumps(keys, ensure_ascii=False).encode("utf-8")).hexdigest()


@app.post("/api/preferences/confirmation")
def preference_confirmation(s: dict):
    sig = free_key_signature(s)
    return {"confirmed": bool(sig and secrets.compare_digest(sig, str(read_preferences().get("confirmed_free_keys") or "")))}


@app.post("/api/preferences/save")
def save_preferences(s: dict):
    # All reusable options; project-specific notes remain in the active project.
    raw = s.get("settings") or {}
    if not isinstance(raw, dict):
        raise ValueError("Thiết lập không hợp lệ.")
    clean = {k: raw[k] for k in PREFERENCE_FIELDS if k in raw and isinstance(raw[k], (str, int, float, bool, list))}
    # The existing model ceiling and cost filter still validate every actual call.
    if clean.get("writer") not in WRITERS and clean.get("writer") != "manual":
        clean.pop("writer", None)
    if clean.get("model_policy") not in ("latest", "manual"):
        clean["model_policy"] = "latest"
    with mutex:
        storage()
        old = read_preferences()
        sig = free_key_signature({**raw, "writer": s.get("writer", raw.get("writer")), "writer_key": s.get("writer_key", "")})
        confirmed = str(old.get("confirmed_free_keys") or "")
        if sig:
            if s.get("free_project_confirmed") is True:
                confirmed = sig
            elif confirmed == sig:
                confirmed = ""
        # No API keys, secret tokens or voice reference consent in preferences.
        layout = s.get("layout") if s.get("layout") in ("normal", "preview", "wide") else "normal"
        write_json(ROOT / "studio_preferences735.json", {"settings": clean, "confirmed_free_keys": confirmed, "layout": layout, "updated": time.time()})
    return {"message": "Đã lưu thiết lập mặc định trên PC.", "confirmed": bool(sig and sig == confirmed)}


@app.get("/api/init")
def init():
    storage()
    items = [display_state(p) for p in ROOT.iterdir() if (p / "state.json").is_file()]
    from offline736 import LOCAL_VOICES
    public=catalog()
    public["voices"]={k:v for k,v in public["voices"].items() if k in LOCAL_VOICES}
    return dict(
        version="7.74",
        asr773=__import__("asr773").status(),
        installed_whisper743=__import__("setup743").installed_models(),
        cpu_info=__import__("cpu738").info(),
        **public,
        defaults=defaults(),
        preferences=read_preferences().get("settings", {}),
        desktop_layout=read_preferences().get("layout", "normal"),
        genres=LABELS,
        reference_genres=__import__("reference_profile").REFERENCE["genre_profiles"],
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


@app.post("/api/project/{pid}/replace-source")
def replace_project_source(pid: str, file: UploadFile = File(...)):
    from source738 import ensure, REPORT
    from tempfile import TemporaryDirectory
    p=folder(pid)
    ext=Path(file.filename or "").suffix.lower()
    if ext not in (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"):
        raise ValueError("Chọn tệp phim thay thế hợp lệ.")
    with mutex:
        if pid in locked:raise HTTPException(409,"Dự án đang chạy. Dừng trước khi thay nguồn.")
        locked.add(pid)
    try:
        d=state(p)
        with TemporaryDirectory(dir=p,prefix="_incoming738_") as td:
            tmp=Path(td);src=tmp/("Film_"+uuid4().hex[:10]+ext)
            copy_file(file,src)
            ensure(src,tmp,'video',0,force=True)
            duration=get_video_duration(src)
            stream=next((x for x in _probe_streams(src,None) if x['codec_type']=='video'),None)
            if not stream or duration<=0:raise ValueError("Video thay thế không có hình hợp lệ.")
            # Atomic directory renames; retain old source, SRT, WAV and timeline together.
            archive=p/("_archive738_"+uuid4().hex[:12]);archive.mkdir()
            moved=[];newsrc=p/src.name
            try:
                for old in list(p.iterdir()):
                    if old in (tmp,archive,p/'state.json') or old.name.startswith('_archive738_'):continue
                    target=archive/old.name;old.replace(target);moved.append((old,target))
                shutil.copyfile(p/'state.json',archive/'state.json')
                src.replace(newsrc)
                clean={k:v for k,v in (d.get('settings') or {}).items() if k in PUBLIC_SETTINGS}
                data=dict(id=pid,name=d['name'],original=newsrc.name,seconds=duration,
                          target=compute_auto_target_duration(duration),source=out(p,newsrc),
                          size=f"{stream['width']} × {stream['height']}",updated=time.time(),files=[],stage="Đã thay nguồn",
                          subs="",draft=[],settings=clean,source_changed=True,archives=[*(d.get('archives') or []),archive.name])
                data.update({k: d[k] for k in ("workflow", "workspaces739", "season", "episode", "series_group739", "workbench_script") if k in d})
                data["media_kind"] = "video"
                write_json(p/'state.json',data)
            except Exception:
                newsrc.unlink(missing_ok=True)
                for old,target in reversed(moved):target.replace(old)
                shutil.rmtree(archive,ignore_errors=True)
                raise
        return {"message":"Đã thay phim nguồn. Bản cũ và mọi phụ đề/giọng/timeline được lưu trong "+archive.name+". Nạp SRT đúng bản mới.","project":project(p)}
    finally:
        with mutex:locked.discard(pid)


_preview_slots = threading.Semaphore(2)


@app.get("/api/still/{pid}")
def still(pid: str, ms: int, frame: int | None = None):
    p = folder(pid)
    d = state(p)
    t = max(0, min(ms / 1000, d["seconds"] - 0.001))
    if frame is not None:
        from trim_policy774 import source_info
        info=source_info(p/d["original"])
        if not 0<=frame<len(info["pts"]):raise HTTPException(422,"Số khung hình ngoài video.")
        t=info["pts"][frame]+info.get("offset",0)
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
                f"{t:.6f}",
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
        from batch731 import valid_cues, atomic_copy, plain_text
        tmp = p / (uuid4().hex + ".part")
        try:
            copy_file(file, tmp)
            if tmp.stat().st_size > 25000000:
                raise ValueError("Tệp phụ đề quá lớn.")
            d = state(p)
            cues = valid_cues(tmp, d["seconds"])
            changed = not (p / "input.srt").is_file() or (p / "input.srt").read_bytes() != tmp.read_bytes()
            atomic_copy(tmp, p / "input.srt")
            plain_text(cues, p / "loi_phu_de.txt")
            cur_draft = [x for x in (d.get("draft") or []) if x.get("name") not in ("input.srt", "loi_phu_de.txt")]
            return update(p, subs=file.filename, draft=[*cur_draft, *saved(p, [p / "input.srt", p / "loi_phu_de.txt"])],
                **(dict(recovery=None, completed=None, source_changed=bool(d.get("source_changed") or ((p / "script.json").exists() and d.get("settings", {}).get("writer") != "manual"))) if changed else {}))
        finally:
            tmp.unlink(missing_ok=True)



@app.post("/api/audio")
def upload_audio(file: UploadFile = File(...), kind: str = "ref"):
    ext = Path(file.filename or "").suffix.lower()
    if kind == "take_srt":
        from script_generator import parse_srt_file

        content = file.file.read(4000001)
        if ext != ".srt" or len(content) > 4000000:
            raise ValueError("Chọn SRT lời kể dưới 4 MB.")
        path = storage() / (uuid4().hex + ".srt")
        try:
            path.write_bytes(content)
            cues = parse_srt_file(path)
            if not cues:
                raise ValueError("SRT thiếu mốc thời gian.")
            return dict(file=path.name, message=f"{file.filename} · {len(cues)} mốc")
        except Exception:
            path.unlink(missing_ok=True)
            raise
    if ext not in (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm", ".aac"):
        raise ValueError("Chọn WAV, MP3, M4A, AAC, OGG, FLAC hoặc WebM.")
    path = storage() / (uuid4().hex + ext)
    try:
        copy_file(file, path)
        if not any(x["codec_type"] == "audio" for x in _probe_streams(path, None)):
            raise ValueError("Không có âm thanh.")
        transcript = ""
        if kind == "clone":
            from tts_omnivoice import _reference_stats

            sec, *_ = _reference_stats(path)
            if not 2.5 <= sec <= 30.0:
                raise ValueError("Chọn mẫu 2,5–30 giây (tốt nhất 5–15 giây giọng rõ, trọn câu, không nhạc nền).")
        if kind == "ref":
            from tts_omnivoice import _reference_stats

            _reference_stats(path)
            try:
                from script_generator import transcribe_reference_audio

                transcript = transcribe_reference_audio(path)
            except Exception:
                transcript = ""
        return {
            "file": path.name,
            "transcript": transcript,
            "message": voice_report(path).replace("**", "") if kind in ("ref", "clone") else file.filename,
        }
    except Exception:
        path.unlink(missing_ok=True)
        raise


@app.post("/api/default-voice")
async def save_default_voice(req: Request):
    body = await req.json()
    if not isinstance(body, dict):
        raise ValueError("Dữ liệu không hợp lệ.")
    token = str(body.get("ref") or "").strip()
    path = audio_file(token)
    if not path:
        raise ValueError("Hãy tải lên hoặc thu âm giọng mẫu trước.")
    ref_text = str(body.get("reference_text") or "").strip()
    clone = body.get("voice_provider") == "vieneu_clone"
    if not clone and not ref_text:
        raise ValueError("Hãy nhập hoặc lấy nguyên văn lời trong bản thu trước khi lưu mặc định.")
    if body.get("consent") is not True:
        raise ValueError("Hãy tích xác nhận quyền dùng giọng này trước khi lưu mặc định.")
    msg = voice_report(path).replace("**", "")
    payload = {
        "ref": token,
        "reference_text": ref_text,
        "consent": True,
        "message": msg,
        "voice_provider": "vieneu_clone" if clone else "local",
        "voice_model": body.get("voice_model"),
        "updated": time.time(),
    }
    write_json(default_voice_path(), payload)
    return {"message": "Đã lưu giọng mẫu làm mặc định.", "default_voice": load_default_voice()}


@app.delete("/api/default-voice")
def delete_default_voice():
    default_voice_path().unlink(missing_ok=True)
    return {"message": "Đã xóa giọng mẫu mặc định."}


@app.post("/api/check/{kind}")
def check(kind: str, s: dict):
    from offline736 import normalize
    s = normalize(s)
    with quota.session(s):
        return check_service(kind, s)


def check_service(kind, s):
    if kind == "writer":
        return check_writer(s)
    if kind == "models":
        return discover(s, "model")
    if kind == "voices":
        if s.get("offline_pipeline"):
            from offline736 import LOCAL_VOICES
            if s.get("voice_provider") not in LOCAL_VOICES:
                raise ValueError("Chọn bộ giọng Offline.")
        return discover(s, "voice")
    if kind == "local_vision":
        from offline736 import installed,model_name
        model=model_name(s.get("local_vision_model"))
        if installed(model):
            return {"message": f"{model} đã tải cục bộ."}
        from offline736 import MODELS as _OF_MODELS
        avail = [m for m in _OF_MODELS if m != model and installed(m)]
        if avail:
            return {"message": f"Đã có {', '.join(avail)} cục bộ; chưa có {model}. Chọn {avail[0]} ở Mô hình Ollama hoặc chạy: CAI_OFFLINE_736.bat {model}"}
        return {"message": f"Chưa có {model}. Chạy CAI_OFFLINE_736.bat."}
    if kind == "piper":
        return piper_install()
    if kind == "sample":
        return sample(
            s,
            storage(),
            audio_file(s.get("ref")) if s.get("voice_provider") in ("local", "vieneu_clone") else None,
        )
    if kind == "transcribe_ref":
        path = audio_file(s.get("ref"))
        if not path:
            raise ValueError("Hãy tải lên hoặc thu âm bản mẫu trước.")
        from script_generator import transcribe_reference_audio

        text = transcribe_reference_audio(
            path,
            whisper_model=str(s.get("whisper") or "large-v3-turbo"),
            language=str(s.get("language") or "vi"),
        )
        if not text:
            raise ValueError(
                "Chưa nhận dạng được lời thoại từ bản thu. Kiểm tra faster-whisper và chất lượng âm thanh."
            )
        return {"transcript": text, "message": "Đã lấy nguyên văn lời bản thu."}
    raise HTTPException(404)


def config(p, s, needs_voice=True):
    d = state(p)
    mode = s.get("voice_provider")
    is_reference = s.get("edit_profile") == "lucia_story_v1"
    if is_reference:
        s = dict(s, pause=s.get("pause", 120))
    ref = (
        audio_file(s.get("take" if mode == "external" else "ref"))
        if needs_voice and mode in ("local", "vieneu_clone", "external")
        else None
    )
    vc = (
        voice(s, ref)
        if needs_voice
        else OmniVoiceConfig(
            mode="piper_tts" if s.get("voice_provider") == "piper_tts" else "edge_tts",
            speed=float(s.get("speed", 1.08)),
            sentence_pause_ms=int(s.get("pause", 80)),
        )
    )
    from cpu738 import enabled
    if enabled():
        vc.device="cpu"
    if needs_voice and mode == "external" and s.get("take_srt"):
        token = str(s["take_srt"])
        if not re.fullmatch(r"[a-f0-9]{32}[.]srt", token) or not (storage() / token).is_file():
            raise ValueError("Nạp lại SRT của bản thu.")
        vc.external_srt = str(storage() / token)
    key = s.get("ratio", "16:9")
    if key in ("auto","source",None,""): key="16:9"
    if key not in ("16:9","9:16","1:1","4:5"):raise ValueError("Tỉ lệ khung hình chưa được hỗ trợ.")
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
    from script_quality import lexicon

    roster.extend(lexicon(s.get("name_map", ""))[0])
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
        ai_audit=s.get("ai_audit") is True,
        dialogue_lang=s.get("dialogue_lang") or "auto",
        subtitle_local=True,
        source_mode740=s.get("subtitle_mode") or "auto",
        subtitle_quality=s.get("subtitle_quality", "balanced"),
        subtitle_ocr="auto" if s.get("offline_pipeline") and s.get("subtitle_ocr")=="gemini" else s.get("subtitle_ocr", "auto"),
        subtitle_screen_lang=s.get("subtitle_screen_lang", "vi"),
        subtitle_region=s.get("subtitle_region", "bottom"),
        subtitle_audio_track=int(s.get("subtitle_audio_track", s.get("audio_track", 0))),
        perspective=str(s.get("perspective") or "story"),
        focus=str(s.get("focus") or "")[:90],
        story_context=str(s.get("story_context") or "").strip(),
        story_url=str(s.get("story_url") or "").strip(),
        edit_profile=s.get("edit_profile", "legacy"),
        grounded=(is_reference or bool(s.get("grounded"))) and s.get("writer") != "manual",
        script_language=lang,
        whisper_model=s.get("whisper") or "large-v3-turbo",
        ad_skip_mode=s.get("skip", "auto"),
        ad_skip_ranges=s.get("ranges", ""),
        llm=writer(s),
        omnivoice=vc,
        clips=ClipRuleConfig(min_clip_sec=float(s.get("minclip", 6)), max_clip_sec=float(s.get("maxclip", 8)), min_gap_sec=0 if is_reference else float(s.get("gap", 0))),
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
            orig_audio_volume=0.0,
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


def _review_lines(p, sc):
    """Stable sentence IDs and evidence for pending review, not list offsets."""
    evidence = read(p / "scene_evidence.json", {}) or {}
    pending = {int(x["id"]) for x in sc.notes.get("audit", []) if x.get("status") == "Chờ duyệt"}
    rows = []
    for seg in sc.segments:
        if seg.segment_id not in pending:
            continue
        parts = []
        for cid in seg.clip_indices:
            shot = evidence.get(str(cid), {})
            if not shot:
                continue
            parts.append(f"Cảnh {cid} · {shot.get('time_range') or str(shot.get('source_in', '')) + ' – ' + str(shot.get('source_out', ''))}\nHình: {shot.get('visual_description', '')}\nThoại: {shot.get('dialogue_context', '')}")
        rows.append(dict(sid=seg.segment_id, text=seg.narration_text, evidence="\n\n".join(parts)[:12000]))
    return rows


def project(p):
    d = display_state(p)
    data = read(p / "script.json")
    if data:
        sc = ReviewScript.from_dict(data)
        d.update(
            lines=[seg.narration_text for seg in sc.segments],
            review_lines=_review_lines(p, sc),
            review=prose(sc),
            imported=bool(sc.notes.get("imported")),
            missing=sc.notes.get("incomplete_vision", []),
            audit_rows=sc.notes.get("audit", []),
            script_review_pending=any(x.get("status") == "Chờ duyệt" for x in sc.notes.get("audit", [])),
            cast=sc.notes.get("cast", []),
            gaps=sc.notes.get("gaps", []),
        )
        report = p / "Loi_doc_du_kien_C_Kiem_tra.txt"
        if report.exists():
            d["report"] = report.read_text(encoding="utf-8")
    if (p / "timeline.json").exists() and data and d.get("spans"):
        project = Timeline.load(p / "timeline.json")
        evidence = read(p / "scene_evidence.json", {})
        d["source_kind"] = sc.notes.get("source_kind", "")
        d["cuts"] = [
            {
                **asdict(c),
                "text": seg.narration_text,
                "proof": seg.editorial.get("evidence", "") if c.clip_id in seg.clip_indices else "",
                "observations": evidence.get(str(c.clip_id), {}).get("visual_description", ""),
                "dialogue": evidence.get(str(c.clip_id), {}).get("dialogue_context", ""),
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
    assets = [p/x for x in ("loi_thoai_goc.srt", "loi_thoai_goc.txt", "loi_phu_de.txt", "source_screen.srt", "source_screen.txt", "source_embedded.srt", "source_embedded.txt", "subtitle_report732.json", "media_check733.json", "source_health738.json", "performance737.json")]
    if data and (p/"YouTube.txt").exists() and (p/"YouTube.txt").stat().st_mtime_ns >= (p/"script.json").stat().st_mtime_ns:
        assets.extend(p/x for x in ("YouTube.txt", "Bia_A.jpg", "Bia_B.jpg", "Bia_C.jpg"))
    d["extras"] = saved(p, assets)
    existing_names = {x.get("name") for x in (d.get("draft") or [])}
    extra_srts = [
        p / fn for fn in ("source_accurate.srt", "source_partial.srt", "input.srt") if (p / fn).is_file() and fn not in existing_names
    ]
    if extra_srts:
        d["draft"] = [*(d.get("draft") or []), *saved(p, extra_srts)]
    return d


@app.get("/api/project/{pid}/media-check")
def check_project_media(pid: str):
    from media733 import inspect_media, MediaReadError
    from subtitle732 import atomic_json, local_status
    p = folder(pid)
    d = state(p)
    video = p / d["original"]
    try:
        data = inspect_media(video)
    except MediaReadError as e:
        data = {"file":video.name,"probe_error":str(e)}
    data["ocr_installed"] = local_status()
    from source738 import load as load_health, REPORT
    try:data["health738"]=load_health(video,p)
    except OSError:pass
    data["scope"] = "metadata_only"
    path = p / "media_check733.json"
    atomic_json(path,data)
    return {"media":data,"files":saved(p,[path])}


@app.get("/api/project/{pid}")
def get_project(pid: str):
    return project(folder(pid))


@app.post("/api/project/{pid}/save")
async def save_project(pid: str, req: Request):
    p = folder(pid)
    body = await req.json()
    raw_settings = body.get("settings") if isinstance(body, dict) else {}
    if not isinstance(raw_settings, dict):
        raw_settings = {}
    clean = {
        k: raw_settings[k] for k in PUBLIC_SETTINGS if k in raw_settings and k not in ("consent", "reference_text", "free_project_confirmed")
    }
    if pid in locked:
        raise HTTPException(409, "Dự án đang xử lý. Hãy dừng trước khi lưu thiết lập.")
    fields = {"settings": clean}
    title = str(clean.get("title") or "").strip()[:100]
    if title:
        fields["name"] = title
    update(p, **fields)
    return {"message": "Đã lưu dự án.", "project": project(p)}


@app.delete("/api/project/{pid}")
def delete_project(pid: str):
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang xử lý, hãy dừng trước khi xóa.")
        locked.add(pid)
    try:
        shutil.rmtree(p)
    finally:
        with mutex:
            locked.discard(pid)
    return {"message": "Đã xóa dự án."}


def manual_script(cfg, text):
    from script_quality import canonical

    text = canonical(text, cfg.character_roster)
    lines = [
        v
        for line in text.splitlines()
        for v in _phrases(_sanitize_for_tts_and_platform(line, cfg.script_language))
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
        seg.append(
            ScriptSegment(n + 1, [n + 1], t, len(t.split()) / 3.8, pause_ms=cfg.omnivoice.sentence_pause_ms)
        )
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
    from script_generator import export_detailed_script_txt

    docs.append(export_detailed_script_txt(sc, p / "kich_ban_chi_tiet.txt"))
    for srt_name in ("SRT_da_loc.srt","Kiem_tra_SRT.json","source_accurate.srt", "input.srt"):
        sp_file = p / srt_name
        if sp_file.is_file() and sp_file not in docs:
            docs.append(sp_file)
    write_json(p / "script.json", sc.to_dict())
    update(p, draft=saved(p, docs), stage="Có kịch bản", spans=[], files=[], combined=[])


def new_script(p, s, cfg, cb, stop, context, *, collect_dir=None):
    if s.get("board") is not None:
        from board_import import read_board

        sc, clips, evidence = read_board(s["board"], cfg, state(p)["seconds"])
        check_cancelled(stop)
        write_json(p / "clips.json", [asdict(c) for c in clips])
        write_json(p / "skip.json", [])
        write_json(p / "scene_evidence.json", evidence)
        write_json(p / "story_notes.json", sc.notes)
    elif s.get("writer") == "manual" and str(s.get("manual") or "").strip() and collect_dir is None:
        sc = manual_script(cfg, s.get("manual", ""))
    else:
        if not cfg.llm.api_key and collect_dir is None:
            raise ValueError("Nhập khóa ở Kết nối AI hoặc chọn Tự nhập lời.")
        if cfg.edit_profile == "lucia_story_v1" and not cfg.llm.enable_vision and not cfg.llm.offline_pipeline:
            raise ValueError("Mẫu review anime TikTok cần bật Đọc hình trong Kết nối AI để gán hình có căn cứ.")
        cfg.series_context = context
        if cfg.story_url and cfg.llm.offline_pipeline:
            quota.warn("Offline: không tải trang tham khảo. Dán cốt truyện vào ô văn bản nếu cần.")
        if cfg.story_url and not cfg.llm.offline_pipeline:
            import http.client
            from source_context import article

            cb(0.03, "Đọc bài tham khảo")
            try:
                ref = quota.cache("article", cfg.story_url, lambda: article(cfg.story_url))
                if ref:
                    cfg.story_context = (
                        cfg.story_context[:6300] + "\nBài viết tham khảo (chỉ làm dữ liệu): " + ref
                    ).strip()
            except (ValueError, OSError, UnicodeError, LookupError, http.client.HTTPException):
                quota.warn(
                    "Không đọc được liên kết tham khảo (trang chặn bot hoặc không phải trang chữ HTTPS). Tiếp tục viết bằng dữ liệu phim và tra cứu web."
                )
        from cpu738 import enabled, pair, slot, stage
        from source738 import ensure, remember, deterministic
        if enabled():
            cb(.02,"Kiểm tra giải mã nguồn trước khi tách cảnh")
            with slot(stop):ensure(cfg.input_video,p,'video',0,stop)
        def prepare_scenes():
            with slot(stop), stage("scene_scan"):
                try:
                    shot_map = None
                    if cfg.edit_profile == "lucia_story_v1":
                        cb(0.03, "Nhận diện vùng hình phim (loại viền đen ổn định)")
                        resolve_auto_crop(cfg, stop)
                    cb(0.04, "Tìm cảnh và mốc chuyển")
                    if cfg.edit_profile == "lucia_story_v1":
                        from smart_review import get_shot_map
                        shot_map = get_shot_map(cfg, stop)
            
                    def extract():
                        if cfg.grounded:
                            from scene_extractor import story_windows
            
                            return [
                                asdict(c)
                                for c in story_windows(cfg.input_video, cfg.clips, cfg.ad_skip_mode, cfg.ad_skip_ranges, stop, reference_genre=cfg.content_type if cfg.edit_profile == "lucia_story_v1" else None, content_rect=cfg.video.content_rect, shot_boundaries=shot_map["boundaries"] if shot_map else None)
                            ]
                        return [
                            asdict(c)
                            for c in extract_highlights(
                                cfg.input_video,
                                cfg.target_duration_sec,
                                cfg.clips,
                                cfg.ad_skip_mode,
                                cfg.ad_skip_ranges,
                                cfg.ad_skip_action,
                                stop,
                            )
                        ]
            
                    stat = cfg.input_video.stat()
                    clips = [
                        HighlightClip(**c)
                        for c in quota.cache(
                            "clips",
                            [
                                cfg.grounded,
                                cfg.edit_profile, cfg.content_type,
                                *( ["smart724", cfg.video.content_rect, shot_map["boundaries"] if shot_map else []] if cfg.edit_profile == "lucia_story_v1" else []),
                                stat.st_size,
                                stat.st_mtime_ns,
                                cfg.target_duration_sec,
                                cfg.clips.model_dump(),
                                cfg.ad_skip_mode,
                                cfg.ad_skip_ranges,
                                cfg.ad_skip_action,
                            ],
                            extract,
                            reuse=enabled(),
                        )
                    ]
                    if not clips:
                        raise ValueError("Không tìm thấy cảnh phù hợp. Kiểm tra thời lượng và các mốc bỏ qua.")
                    return shot_map,clips
                except subprocess.CalledProcessError as exc:
                    if enabled():
                        remember(cfg.input_video,p,'video',0,exc)
                        from media733 import stderr_text, MediaReadError
                        if deterministic(stderr_text(exc)):
                            raise MediaReadError('Phim nguồn lỗi giải mã hình; thay nguồn. '+stderr_text(exc,2000)) from exc
                    raise
        def prepare_dialogue():
            cb(0.09, "Đọc SRT, phụ đề nhúng hoặc nhận dạng thoại bằng Whisper")
            if s.get('_source741') is not None:
                return s['_source741'], 'Bản phụ đề đã kiểm tra theo tập'
            from cleanup740 import edited_source
            edited=edited_source(sys.modules[__name__],p)
            if edited:return edited, "SRT đã lưu trong trình biên tập"
            source_choice = s.get("source_audio", "auto")
            draft_track = source_choice == "dubbed" or (
                source_choice == "auto"
                and cfg.grounded
                and re.search(r"(?i)[_ .-](nhap|nháp|draft)(?:[_ .-]?\d+)?$", cfg.input_video.stem)
            )
            if draft_track and not cfg.source_srt:
                from script_generator import embedded_subtitles
    
                transcript = embedded_subtitles(cfg.input_video, p, stop, cfg.dialogue_lang)
                source_kind = "Phụ đề nhúng" if transcript else "Chỉ hình ảnh · nguồn đã lồng tiếng"
                if not transcript and not cfg.llm.enable_vision:
                    raise ValueError(
                        "Nguồn đã lồng tiếng và chưa có SRT. Bật đọc hình hoặc tải SRT khớp bản cắt này. Nếu là phim gốc, chọn Lời thoại gốc."
                    )
                if not transcript:
                    quota.warn("Đã bỏ qua giọng kể cũ, chỉ dùng hình của bản đã lồng tiếng.")
            else:
                try:
                    transcript, source_kind = load_source_dialogue(cfg, stop)
                except RenderCancelledError:
                    raise
                except Exception as exc:
                    if not cfg.llm.offline_pipeline or not cfg.llm.enable_vision:
                        raise
                    from offline736 import installed
                    if not installed(cfg.llm.local_vision_model):
                        raise
                    transcript, source_kind = [], "Chỉ hình cục bộ · thoại chưa đọc được"
                    quota.warn("Không lấy được lời thoại: " + safe_error(exc) + ". Chỉ dùng hình thật; xem lại nội dung bản nháp.")
            return transcript,source_kind
        (shot_map,clips),(transcript,source_kind)=pair(prepare_scenes,prepare_dialogue,stop)
        from cleanup740 import process
        transcript,clips,skip740=process(sys.modules[__name__],p,cfg,s,transcript,clips,stop,collect_dir or p,cb)
        if not transcript and not cfg.llm.enable_vision:
            raise ValueError("Không có thoại để viết. Tải SRT cùng tập hoặc bật model đọc ảnh.")
        if cfg.llm.enable_vision:
            quota.units("vision", 0, len(clips))
        cb(0.16, f"{source_kind} · Đọc hình từ {len(clips)} cảnh")
        shot_times = None
        if shot_map:
            from smart_review import sample_times
            shot_times = {c.index:sample_times(c.start,c.end,shot_map["boundaries"]) for c in clips}
        vision_started = time.monotonic()
        from cpu738 import stage
        with stage("vision"):
            visuals = analyze_clips_with_vision(
                cfg.input_video,
                clips,
                cfg.llm,
                p / "keyframes",
                cfg.script_language,
                cancel_event=stop,
                transcript=transcript,
                require_all=cfg.grounded,
                **({"content_rect": cfg.video.content_rect} if cfg.video.content_rect else {}),
                **({"shot_times":shot_times} if shot_times else {}),
            )
        quota.progress(f"Đọc hình hoàn tất trong {time.monotonic()-vision_started:.1f}s · {len(clips)} nhóm cảnh (gồm dữ liệu đã lưu).")
        check_cancelled(stop)
        quota.units("context", 0, 1)
        cb(0.27, "Đối chiếu phụ đề và viết lời dẫn")
        from tempfile import TemporaryDirectory

        # Keep the prior draft, clip map and evidence consistent if a rewrite stops mid-way.
        with TemporaryDirectory(dir=p) as scratch:
            temp = Path(scratch)
            if shot_map:
                from smart_review import source_analysis
                diagnosis = source_analysis(transcript,visuals,source_kind,cfg.input_video.name,cfg.video.content_rect)
                write_json(temp / "shot_map724.json",shot_map)
                write_json(temp / "source_analysis724.json",diagnosis)
                cb(0.28, "Phân loại nguồn: " + diagnosis["kind"] + " · " + diagnosis["instruction"])
            source_window_count = len(clips)
            from cpu738 import stage
            with stage("script"):
                sc = generate_review_script(
                    cfg.model_copy(update={"output_dir": temp}),
                    clips,
                    transcript=transcript,
                    visual_descriptions=visuals,
                    cancel_event=stop,
                    reviewed_zones=skip740,
                    **({"catalog_only": True} if collect_dir is not None else {}),
                )
            if collect_dir is not None:
                check_cancelled(stop)
                collect_dir.mkdir(parents=True, exist_ok=True)
                for file in temp.glob("*.json"):
                    file.replace(collect_dir / file.name)
                return {**sc, "source_kind": source_kind}
            import hashlib

            sc.notes["source_kind"] = source_kind
            if cfg.llm.offline_pipeline:
                sc.notes["offline736"] = {"visual_policy":cfg.llm.local_vision_policy,"visual_model":cfg.llm.local_vision_model if visuals else None,"sampled_visuals":sum(bool(v) and not v.startswith("[NO_VISUAL]") for v in visuals.values()),"source_windows":source_window_count,"note":"Mô tả ảnh lấy mẫu cục bộ, không phải xác minh nội dung hoàn chỉnh."}
                if sc.notes["offline736"]["sampled_visuals"] < source_window_count or not transcript:
                    sc.notes["offline736"]["incomplete"] = True
                    sc.notes.setdefault("checks",[]).append("Thiếu một nguồn dẫn chứng hình/thoại; kiểm tra lại nội dung trước khi đăng.")
            if shot_map:
                sc.notes["source_analysis"] = diagnosis
                if diagnosis["kind"] in ("probable_review","declared_dubbed"):
                    sc.notes.setdefault("checks",[]).append(diagnosis["instruction"])
            sc.notes["evidence_digest"] = hashlib.sha256((temp / "scene_evidence.json").read_bytes()).hexdigest()
            write_json(temp / "story_notes.json", sc.notes)
            check_cancelled(stop)
            for file in (*temp.glob("*.json"), *temp.glob("*.txt")):
                file.replace(p / file.name)
    sc.notes["edit_profile"] = cfg.edit_profile
    draft(p, sc)
    (p / "timeline.json").unlink(missing_ok=True)
    update(p, source_changed=False, review_pending=False,
           script_review_pending=any(x.get("status") == "Chờ duyệt" for x in sc.notes.get("audit", [])))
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


def review_strict(s, cfg):
    if cfg.edit_profile == "lucia_story_v1":
        # Older releases forced strict=true even when the user wanted Auto.
        return s.get("review_policy") == "manual" and s.get("review_policy_version") == 29
    return bool(s.get("strict"))


def single(p, s, action, cb, stop, context=""):
    check_cancelled(stop)
    d = state(p)
    base = s
    if action == "voice_srt" or (action=="extract_srt" and s.get("subtitle_ocr","auto")!="gemini") or (action=="youtube" and not s.get("yt_ai")):
        base = dict(s, writer="manual", music="")
    cfg = config(p, base, action in ("auto", "voice", "revoice", "regen_cut", "regen_all_flagged"))
    from cpu738 import enabled, slot
    if enabled() and (action=="export" or (action in ("auto","script") and s.get("writer")=="manual")):
        from source738 import ensure
        with slot(stop):ensure(cfg.input_video,p,"video",0,stop)
    strict_review = review_strict(s, cfg)
    reference_auto = cfg.edit_profile == "lucia_story_v1" and not strict_review
    if s.get("offline_pipeline") and s.get("_offline_voice_migrated"):
        quota.progress("Giọng mạng cũ đã chuyển sang VieNeu Turbo Offline cho lượt tạo giọng mới.")
    if cfg.edit_profile == "lucia_story_v1":
        quota.progress("Preset anime TikTok · " + ("Duyệt thủ công (đã chọn)" if strict_review else "Auto · không bắt duyệt từng mục"))
        s["review_policy_version"] = 29
        s["review_policy"] = "manual" if strict_review else "automatic"
        s["strict"] = strict_review
    if action == "voice_srt" and "subtitle_mode" in s:
        from subtitle732 import extract
        from script_generator import embedded_subtitles
        opts=dict(s,subtitle_mode="speech",whisper_model=cfg.whisper_model,dialogue_lang=cfg.dialogue_lang,audio_track=cfg.subtitle_audio_track,
                  names=[x["name"] for x in cfg.character_roster])
        result=extract(cfg.input_video,p,d["seconds"],opts,speech_fn=extract_accurate_source_srt,
                       embedded_fn=embedded_subtitles,stop=stop,cb=cb)
        speech=result["tracks"]["speech"]
        return dict(srt=speech["srt"],text=speech["text"],report=result["report"],hint=f"Đã nghe {speech['count']} dòng. Giữ SRT dự án.")
    if action == "voice_srt":
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(dir=p) as tmp:
            res = extract_accurate_source_srt(cfg.input_video, Path(tmp), whisper_model=cfg.whisper_model,
                language=None if cfg.dialogue_lang=="auto" else cfg.dialogue_lang, progress_cb=cb,
                cancel_event=stop, speech_only=True, track=int(s.get("audio_track") or 0),
                names=[x["name"] for x in cfg.character_roster])
            check_cancelled(stop)
            name = "loi_thoai_goc.srt"
            from batch731 import atomic_copy, plain_text, valid_cues
            cues = valid_cues(res["srt_path"], d["seconds"])
            atomic_copy(res["srt_path"], p/name)
            plain_text(cues,p/"loi_thoai_goc.txt")
        return {"srt":name, "text":"loi_thoai_goc.txt", "hint":f"Đã chép {res['cues']} dòng từ âm thanh gốc. Giữ nguyên SRT dự án."}
    if d.get("source_changed") and action not in ("frame", "auto", "script", "extract_srt", "voice_srt"):
        raise ValueError("Bạn vừa thay SRT. Hãy tạo lại kịch bản để đối chiếu với phụ đề mới.")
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
    if action == "extract_srt":
        from batch731 import valid_cues, atomic_copy, plain_text
        from subtitle732 import extract, REPORT, read_json, fingerprint
        existing = p / "input.srt"
        opts = dict(s, whisper_model=cfg.whisper_model, dialogue_lang=cfg.dialogue_lang, audio_track=cfg.subtitle_audio_track,
                    names=[x["name"] for x in cfg.character_roster], title=d["original"] if s.get("_prefer_screen742") else d["name"])
        # Reuse existing valid SRT without loading ASR/OCR. Explicit Both/Screen/Speech
        # still captures the requested tracks, leaving imported SRT as primary.
        prev_sub=read_json(p/REPORT,{}) or {}
        missing_auto=(prev_sub.get("mode")=="auto" and prev_sub.get("source")==fingerprint(cfg.input_video)
                      and not prev_sub.get("complete",True)) if prev_sub else False
        if s.get("subtitle_mode", "auto")=="auto" and d.get("subs") and existing.is_file() and not s.get("subtitle_force") and not missing_auto and not s.get("_prefer_screen742"):
            try:
                cues=valid_cues(existing,d["seconds"])
                result=dict(primary=existing,primary_kind="existing",complete=True,tracks={},errors={},report=None)
                cb(.9,"Dùng phụ đề đã có, xuất TXT")
            except ValueError:
                result=None
        else:
            result=None
        if result is None:
            from script_generator import embedded_subtitles
            result=extract(cfg.input_video,p,d["seconds"],opts,speech_fn=extract_accurate_source_srt,
                           embedded_fn=embedded_subtitles,llm_cfg=cfg.llm,existing=existing if d.get("subs") else None,stop=stop,cb=cb)
        check_cancelled(stop)
        primary=result["primary"]
        cues=valid_cues(primary,d["seconds"])
        changed=not existing.is_file() or existing.read_bytes()!=primary.read_bytes()
        # Incomplete dual extraction must not replace a previously valid primary.
        if not result["complete"] and existing.is_file():
            try:
                cues=valid_cues(existing,d["seconds"]);primary=existing;changed=False
            except ValueError:pass
        atomic_copy(primary,existing)
        text=plain_text(cues,p/"loi_phu_de.txt");named=p/("source_accurate.srt" if result["complete"] else "source_partial.srt");atomic_copy(existing,named)
        extras=[p/x[k] for x in result["tracks"].values() for k in ("srt","text")]
        if result.get("report"):extras.append(p/REPORT)
        files=[existing,named,text,*extras];names={f.name for f in files}
        previous=[x for x in d.get("draft",[]) if x.get("name") not in names]
        updates=dict(subs=(d.get("subs") or "input.srt") if not changed else "input.srt",draft=[*previous,*saved(p,files)])
        if changed:
            updates.update(source_changed=bool(d.get("source_changed") or ((p/"script.json").exists() and d.get("settings",{}).get("writer")!="manual")),recovery=None,completed=None)
        update(p,**updates)
        label={"existing":"SRT đã nhập","screen":"chữ màn hình","speech":"thoại gốc","embedded":"phụ đề nhúng"}.get(result["primary_kind"],"phụ đề nguồn")
        hint=f"Đã lưu {len(cues)} dòng ({label})"
        if result["tracks"]:hint+=" · "+"; ".join(f"{k}: {v['count']} dòng ({v['engine']})" for k,v in result["tracks"].items())
        if not result["complete"]:hint+=" · Chưa đủ nguồn: "+"; ".join(f"{k}: {v}" for k,v in result["errors"].items())
        return dict(srt=named.name,text=text.name,cues=len(cues),hint=hint,tracks=result["tracks"],report=result.get("report"),partial=not result["complete"])

    if (
        action in ("voice", "auto", "revoice", "regen_cut", "regen_all_flagged")
        and cfg.omnivoice.mode == "edge_tts"
        and not cfg.omnivoice.edge_voice.lower().startswith(cfg.script_language + "-")
    ):
        raise ValueError("Chọn giọng Edge cùng ngôn ngữ lời dẫn trong mục Giọng đọc.")
    if (
        action in ("voice", "auto", "revoice", "regen_cut", "regen_all_flagged")
        and cfg.omnivoice.mode == "piper_tts"
        and cfg.script_language != "vi"
    ):
        raise ValueError("VAIS đọc tiếng Việt. Chọn ngôn ngữ tiếng Việt hoặc giọng khác.")
    recovery = d.get("recovery") or {}
    # A resumed reference timeline with exact settings and verified WAVs does not
    # require an installed speech engine. If any signature differs, use normal TTS.
    cached_audio = False
    if (reference_auto and action == "auto" and s.get("resume") and not d.get("source_changed")
        and recovery.get("action") == "auto" and recovery.get("group") == s.get("_group")
        and recovery.get("stage") in ("Duyệt hình", "Căn hình") and recovery.get("audio")
        and (p / "script.json").is_file() and (p / "timeline.json").is_file()):
        try:
            cached_script = ReviewScript.from_dict(read(p / "script.json"))
            cached_timeline = Timeline.load(p / "timeline.json")
            cached_clips = [HighlightClip(**{k: x[k] for k in ("index", "start", "end", "score", "reason") if k in x})
                            for x in read(p / "clips.json", [])]
            if (cached_timeline.narration_signature == _narration_signature(cfg, cached_script)
                and cached_timeline.candidates == cached_clips):
                validate_project(cfg, cached_timeline, cached_script, saved_audio=True, stop=stop)
                cached_audio = True
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
            if isinstance(exc, RenderCancelledError):
                raise
    if action in ("voice", "auto", "revoice", "regen_cut", "regen_all_flagged") and not cached_audio:
        require_voice(cfg.omnivoice)
    use_saved = (
        action == "auto"
        and s.get("resume")
        and recovery.get("audio")
        and not d.get("source_changed")
        and recovery.get("action") == "auto"
        and recovery.get("group") == s.get("_group")
    )
    s["_ready"] = bool(use_saved or action == "voice")
    if (action == "auto" and s.get("resume") and not d.get("source_changed")
        and recovery.get("action") == "auto" and recovery.get("group") == s.get("_group")
        and recovery.get("stage") in ("Duyệt lời", "Duyệt hình", "Căn hình") and (p / "script.json").is_file()):
        use_saved = True
        s["_ready"] = True
    if action in ("auto", "script") and not use_saved:
        sc = new_script(p, s, cfg, cb, stop, context)
        s["_ready"] = True
    else:
        if not (p / "script.json").is_file():
            raise ValueError("Cần viết hoặc nhập lời trước.")
        sc = ReviewScript.from_dict(read(p / "script.json"))
        if sc.language != cfg.script_language:
            raise ValueError("Ngôn ngữ đã đổi. Hãy viết lại lời hoặc chọn ngôn ngữ cũ.")
    if action == "youtube":
        from studio_publish import build
        docs, hint = build(cfg, sc, read(p / "clips.json", []), s, cb, stop)
        update(p,extras=saved(p,docs))
        return {"hint":hint}
    if action in ("auto", "voice"):
        pending_audit = [x for x in sc.notes.get("audit", []) if x.get("status") == "Chờ duyệt"]
        if pending_audit:
            cb(0.55, f"Còn {len(pending_audit)} câu chưa được xác nhận")
            update(p, script_review_pending=True)
            if strict_review:
                raise quota.ScriptPause("Duyệt lời", "Còn câu cần duyệt. Mở kịch bản, sửa hoặc xác nhận từng câu rồi tiếp tục.")
            quota.warn(f"Tự động tiếp tục: {len(pending_audit)} câu chưa xác minh nội dung; thành phẩm là bản nháp, không tự đánh dấu đạt.")
    if action == "review_saved":
        if not cfg.llm.api_key or s.get("writer") == "manual":
            raise ValueError("Chọn AI biên tập và kiểm tra kết nối trước khi duyệt.")
        from script_generator import _critic_and_rewrite_segments

        shots = {int(k): v for k, v in read(p / "scene_evidence.json", {}).items()}
        if not shots or any(k not in shots for seg in sc.segments for k in seg.clip_indices):
            raise ValueError("Bản lưu thiếu dữ liệu hình và thoại. Hãy dùng Viết kịch bản để phân tích lại.")
        cfg.grounded = bool(sc.notes.get("grounded"))
        if cfg.character_roster:
            sc.notes["roster"] = cfg.character_roster
        else:
            cfg.character_roster = sc.notes.get("roster", [])
        cb(0.12, "Đối chiếu bản đã lưu với hình và thoại")
        prior = (p / "script.json").read_bytes()
        sc.notes["checks"] = [a for a in sc.notes.get("checks", []) if " cần duyệt · " not in a]
        _critic_and_rewrite_segments(cfg, sc.segments, shots, cancel_event=stop, notes=sc.notes)
        check_cancelled(stop)
        for seg in sc.segments:
            if seg.editorial.get("original") != seg.narration_text:
                seg.editorial.pop("parts", None)
                seg.editorial.pop("pivot", None)
                seg.editorial["original"] = seg.narration_text
                seg.estimated_duration_sec = round(len(seg.narration_text.split()) / 3.8, 3)
        archive = p / "lich_su"
        archive.mkdir(exist_ok=True)
        (archive / (uuid4().hex + ".json")).write_bytes(prior)
        draft(p, sc)
        update(p, script_review_pending=any(x.get("status") == "Chờ duyệt" for x in sc.notes.get("audit", [])))
        return dict(hint="Đã rà lại bản lưu. Xem các câu đã sửa hoặc chờ duyệt trước khi tạo giọng.")
    if action == "lines":
        from script_quality import canonical

        lines = [str(x or "").strip() for x in (s.get("lines") or [])]
        if not lines:
            raise ValueError("Kịch bản cần giữ lại ít nhất 1 đoạn.")
        cleaned = []
        for line in lines:
            t = _sanitize_for_tts_and_platform(canonical(line, cfg.character_roster), sc.language)
            if not t:
                raise ValueError("Không để trống đoạn lời.")
            cleaned.append(t)
        if len(cleaned) == len(sc.segments):
            for seg, t in zip(sc.segments, cleaned):
                if seg.narration_text != t:
                    seg.narration_text = t
                    seg.editorial = {}
                    for item in sc.notes.get("audit", []):
                        if item["id"] == seg.segment_id:
                            item.update(status="Đã sửa tay", after=t, reason="Đã sửa sau lần duyệt AI.")
        else:
            # User added or deleted lines in the editor; align kept segments by text in order.
            old_segs = list(sc.segments)
            used = set()
            new_segs = []
            id_map = {}
            search_from = 0
            for new_idx, t in enumerate(cleaned, 1):
                matched = None
                for k in range(search_from, len(old_segs)):
                    if k not in used and old_segs[k].narration_text.strip() == t.strip():
                        matched = old_segs[k]
                        used.add(k)
                        search_from = k + 1
                        break
                if matched is None:
                    for k, cand in enumerate(old_segs):
                        if k not in used:
                            matched = cand
                            used.add(k)
                            break
                if matched is not None:
                    old_id = matched.segment_id
                    seg_copy = replace(
                        matched,
                        segment_id=new_idx,
                        narration_text=t,
                        estimated_duration_sec=round(max(0.5, len(t.split()) / 3.8), 3),
                        audio_path=None if matched.narration_text != t else matched.audio_path,
                        actual_audio_sec=None if matched.narration_text != t else matched.actual_audio_sec,
                        editorial={} if matched.narration_text != t else dict(matched.editorial),
                    )
                    id_map[old_id] = new_idx
                    new_segs.append(seg_copy)
                else:
                    fallback_clips = list(old_segs[-1].clip_indices) if old_segs else [1]
                    new_segs.append(
                        ScriptSegment(
                            segment_id=new_idx,
                            clip_indices=fallback_clips,
                            narration_text=t,
                            estimated_duration_sec=round(max(0.5, len(t.split()) / 3.8), 3),
                        )
                    )
            sc.segments = new_segs
            sc.notes["audit"] = [
                {**row, "id": id_map[int(row["id"])]}
                for row in (sc.notes.get("audit") or [])
                if int(row.get("id", 0)) in id_map
            ]
            (p / "timeline.json").unlink(missing_ok=True)
            update(p, spans=[], stage="Đã cập nhật kịch bản")
        draft(p, sc)
    if action in ("script", "lines"):
        return {
            "hint": f"Đã lưu {len(sc.segments)} đoạn lời."
            + (" Đã giữ mốc nguồn. Bấm Tạo giọng để căn lại theo âm thanh." if sc.notes.get("imported") else "")
        }
    if cached_audio:
        tl = cached_timeline
        cb(0.70, "Giữ nguyên kịch bản, WAV và timeline đã kiểm tra")
    elif action in ("voice", "auto"):
        quota.units("speech", 0, len(sc.segments))
        initial = cfg.omnivoice.mode
        options = [initial]
        if not cfg.llm.offline_pipeline and cfg.edit_profile != "lucia_story_v1" and initial in (
            "gemini_tts",
            "openai_tts",
            "elevenlabs_tts",
            "azure_tts",
            "api",
        ) and cfg.script_language in {"vi", "en"}:
            options.append("edge_tts")
        if cfg.edit_profile != "lucia_story_v1" and initial != "edge_tts" and options[-1] == "edge_tts" and cfg.script_language == "vi" and catalog()["piper"]:
            options.append("piper_tts")
        for idx, mode in enumerate(options):
            check_cancelled(stop)
            if idx:
                selected = "vi-VN-NamMinhNeural" if cfg.script_language == "vi" else "en-US-AndrewNeural"
                s.update(
                    voice_provider=mode,
                    voice_model=next(iter(VOICES[mode][2])),
                    voice=PIPER if mode == "piper_tts" else selected,
                )
                cfg = cfg.model_copy(update={"omnivoice": voice(s)})
                message = f"Giọng trước chưa hoàn tất. Chuyển toàn bài sang {s['voice']}."
                quota.warn(message)
                cb(0.33, message)
            s["_voice_failed"] = True
            try:
                tl = layout(cfg, sc, cb, stop)
                s["_voice_failed"] = False
                break
            except (RenderCancelledError, quota.ScriptPause):
                raise
            except (RuntimeError, TimeoutError, ConnectionError) as exc:
                if isinstance(exc, quota.QuotaStop) and exc.stage != "Giọng đọc":
                    raise
                if idx + 1 == len(options):
                    raise
                log_event("Giọng đọc", f"{mode} · {safe_error(exc)}", level="WARN")
    else:
        if not (p / "timeline.json").exists() or not d.get("spans"):
            raise ValueError("Hãy tạo giọng và timeline trước.")
        tl = Timeline.load(p / "timeline.json")
        if action == "export" and s.get("use_saved_timing"):
            cfg.duration_mode = "auto"
        if tl.script.notes.get("edit_profile", "legacy") != cfg.edit_profile:
            raise ValueError("Preset dựng đã đổi. Bấm Tạo giọng và timeline để áp dụng cấu hình mới.")
        validate_project(cfg, tl, sc, saved_audio=True, manual=action=="export", stop=stop)
    if action == "regen_all_flagged":
        if cfg.omnivoice.mode == "external":
            raise ValueError("Dùng nút tải bản thu riêng hoặc thay cả bài.")
        flagged = [c for c in tl.cuts if not c.approved and (not c.match.startswith("AI ·") or c.match.startswith("Cần"))]
        if not flagged:
            return {"hint": "Không còn đoạn lỗi nào cần tạo lại."}
        from studio_recording import reread
        changed = sc
        total_f = len(flagged)
        for idx_f, cut_f in enumerate(flagged, 1):
            check_cancelled(stop)
            sid = cut_f.sentence_id
            pos = tl.position(sid)
            seg = tl.script.segments[pos]
            old = seg.narration_text
            target_line = old
            cb(0.1 + 0.75 * (idx_f - 1) / total_f, f"Tạo lại đoạn lỗi {idx_f}/{total_f} (câu {sid})")
            if cfg.llm.api_key and cfg.llm.provider != "manual" and s.get("writer") != "manual":
                try:
                    from script_generator import _call_llm_json
                    clip_span = max(1.2, cut_f.source_out - cut_f.source_in)
                    ev_map = (changed.notes.get("evidence") or {}) if isinstance(changed.notes, dict) else {}
                    if not ev_map:
                        raw_ev = read(p / "scene_evidence.json", {})
                        if isinstance(raw_ev, dict):
                            ev_map = raw_ev.get("evidence") if isinstance(raw_ev.get("evidence"), dict) else raw_ev
                    ev = ev_map.get(str(cut_f.clip_id)) or {}
                    prev_line = tl.script.segments[pos - 1].narration_text if pos > 0 else ""
                    next_line = tl.script.segments[pos + 1].narration_text if pos + 1 < len(tl.script.segments) else ""
                    prev_ev = ev_map.get(str(tl.cuts[pos - 1].clip_id)) or {} if pos > 0 else {}
                    next_ev = ev_map.get(str(tl.cuts[pos + 1].clip_id)) or {} if pos + 1 < len(tl.script.segments) else {}
                    sys_p = (
                        "Bạn là biên tập viên kịch bản review phim. Hãy viết lại lời thuyết minh cho đoạn cắt đang chọn sao cho "
                        "tự nhiên, đời thường, có nhịp nối mượt mà với câu trước (previous_line) và dẫn tự nhiên sang câu sau (next_line), "
                        "không lặp ý, không bị đứt mạch, độ dài vừa khớp clip_duration_sec (khoảng 3 đến 3.5 từ mỗi giây). "
                        'Chỉ trả về JSON {"narration_text": "..."}.'
                    )
                    usr_p = json.dumps(
                        {
                            "sentence_id": sid,
                            "previous_line": prev_line,
                            "current_line": target_line,
                            "next_line": next_line,
                            "clip_duration_sec": round(clip_span, 2),
                            "dialogue_context": ev.get("dialogue_context", ""),
                            "visual_description": ev.get("visual_description", ""),
                            "previous_dialogue": prev_ev.get("dialogue_context", ""),
                            "next_dialogue": next_ev.get("dialogue_context", ""),
                            "language": cfg.script_language,
                        },
                        ensure_ascii=False,
                    )
                    res_j = _call_llm_json(cfg.llm, sys_p, usr_p)
                    cand_line = str((res_j or {}).get("narration_text") or "").strip()
                    if cand_line:
                        target_line = cand_line
                except RenderCancelledError:
                    raise
                except Exception as exc:
                    log_event("Tạo lại đoạn lỗi", f"Đoạn {sid} dùng lời hiện tại ({safe_error(exc)})", level="WARN")
            changed = changed if target_line == old else change_sentence(changed, tl, sid, target_line)
            changed.notes.setdefault("takes", {})[str(sid)] = uuid4().hex
            tl = reread(cfg, tl, changed, sid, stop)
            pos = tl.position(sid)
            tl.cuts[pos] = replace(tl.cuts[pos], approved=(cfg.edit_profile != "lucia_story_v1"), match=("Tự đọc lại · chưa xác minh hình" if cfg.edit_profile == "lucia_story_v1" else "AI · Đã tạo lại đoạn lỗi"))
        tl.save(p / "timeline.json")
        draft(p, changed)
        update(p, spans=output_spans(cfg, tl), stage="Đã tạo lại đoạn lỗi", review_pending=False)
        return {"hint": f"Đã tạo lại {total_f} đoạn lỗi bằng giọng mẫu hiện tại."}
    if action in ("revoice", "regen_cut"):
        if cfg.omnivoice.mode == "external":
            raise ValueError("Dùng nút tải bản thu riêng hoặc thay cả bài.")
        sid = int(s["sid"])
        pos = tl.position(sid)
        seg = tl.script.segments[pos]
        old = seg.narration_text
        target_line = str(s.get("line") or "").strip() or old
        if action == "regen_cut":
            cb(0.18, f"Tạo lại nhanh đoạn {sid}")
            if cfg.llm.api_key and cfg.llm.provider != "manual" and s.get("writer") != "manual":
                try:
                    from script_generator import _call_llm_json
                    clip_span = max(1.2, tl.cuts[pos].source_out - tl.cuts[pos].source_in)
                    ev_map = (sc.notes.get("evidence") or {}) if isinstance(sc.notes, dict) else {}
                    if not ev_map:
                        raw_ev = read(p / "scene_evidence.json", {})
                        if isinstance(raw_ev, dict):
                            ev_map = raw_ev.get("evidence") if isinstance(raw_ev.get("evidence"), dict) else raw_ev
                    ev = ev_map.get(str(tl.cuts[pos].clip_id)) or {}
                    prev_line = tl.script.segments[pos - 1].narration_text if pos > 0 else ""
                    next_line = tl.script.segments[pos + 1].narration_text if pos + 1 < len(tl.script.segments) else ""
                    prev_ev = ev_map.get(str(tl.cuts[pos - 1].clip_id)) or {} if pos > 0 else {}
                    next_ev = ev_map.get(str(tl.cuts[pos + 1].clip_id)) or {} if pos + 1 < len(tl.script.segments) else {}
                    user_edited = bool(s.get("line") and str(s.get("line")).strip() != old)
                    sys_p = (
                        "Bạn là biên tập viên kịch bản review phim. Hãy viết lại lời thuyết minh cho đoạn cắt đang chọn sao cho "
                        "tự nhiên, đời thường, có nhịp nối mượt mà với câu trước (previous_line) và dẫn tự nhiên sang câu sau (next_line), "
                        "không lặp ý, không bị đứt mạch, độ dài vừa khớp clip_duration_sec (khoảng 3 đến 3.5 từ mỗi giây). "
                        "Nếu user_edited=true thì giữ ý chính người dùng đã sửa và chỉ trau chuốt để khớp mạch với câu trước/sau. "
                        'Chỉ trả về JSON {"narration_text": "..."}.'
                    )
                    usr_p = json.dumps(
                        {
                            "sentence_id": sid,
                            "previous_line": prev_line,
                            "current_line": target_line,
                            "next_line": next_line,
                            "user_edited": user_edited,
                            "clip_duration_sec": round(clip_span, 2),
                            "dialogue_context": ev.get("dialogue_context", ""),
                            "visual_description": ev.get("visual_description", ""),
                            "previous_dialogue": prev_ev.get("dialogue_context", ""),
                            "next_dialogue": next_ev.get("dialogue_context", ""),
                            "language": cfg.script_language,
                        },
                        ensure_ascii=False,
                    )
                    res_j = _call_llm_json(cfg.llm, sys_p, usr_p)
                    cand_line = str((res_j or {}).get("narration_text") or "").strip()
                    if cand_line:
                        target_line = cand_line
                except RenderCancelledError:
                    raise
                except Exception as exc:
                    log_event("Tạo lại đoạn", f"Đoạn {sid} dùng lời hiện tại ({safe_error(exc)})", level="WARN")
        changed = sc if target_line == old else change_sentence(sc, tl, sid, target_line)
        changed.notes.setdefault("takes", {})[str(sid)] = uuid4().hex
        if target_line != old:
            for row in changed.notes.get("audit", []):
                if row["id"] == tl.cuts[pos].parent_id:
                    row.update(
                        status="Đã tạo lại" if action == "regen_cut" else "Đã sửa tay",
                        reason="Đã tạo lại nhanh đoạn trên timeline." if action == "regen_cut" else "Đã thay câu trên timeline.",
                        after=target_line,
                    )
        from studio_recording import reread
        cb(0.45, f"Đọc lại riêng đoạn {sid}")
        tl = reread(cfg, tl, changed, sid, stop)
        pos = tl.position(sid)
        tl.cuts[pos] = replace(
            tl.cuts[pos],
            approved=False,
            match=("Cần duyệt · Đã tạo lại đoạn" if action == "regen_cut" else "Cần duyệt · Đã đọc lại lời"),
        )
        tl.save(p / "timeline.json")
        draft(p, changed)
        update(
            p,
            spans=output_spans(cfg, tl),
            stage="Chờ duyệt đoạn" if action == "regen_cut" else "Đã sửa giọng",
            review_pending=True if action == "regen_cut" else state(p).get("review_pending", False),
        )
        if action == "regen_cut":
            return {
                "hint": f"Đã tạo lại nhanh đoạn {sid}. Kiểm tra và bấm Duyệt để tiếp tục.",
                "sid": sid,
                "needs_review": True,
            }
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
    if action == "capcut":
        from capcut_export import export_capcut_draft
        cb(0.55, "Đang tạo file nháp CapCut")
        capcut_zip = p / "capcut_draft.zip"
        if cfg.edit_profile == "lucia_story_v1":
            from review_timeline import validate_reference_cuts
            validate_reference_cuts(cfg, tl)
        export_capcut_draft(cfg, tl, capcut_zip, scale=1.0 if cfg.edit_profile == "lucia_story_v1" else 1.05)
        old_files = [p / f["path"] for f in (state(p).get("files") or []) if f.get("path") and (p / f["path"]).is_file()]
        if capcut_zip not in old_files:
            old_files.append(capcut_zip)
        update(p, files=bundle(p, old_files), stage="Đã xuất nháp CapCut")
        return {
            "capcut": capcut_zip.name,
            "hint": "Đã xuất nháp CapCut. Giải nén và kiểm tra đường dẫn media trong CapCut.",
        }
    if action not in ("auto", "export"):
        raise ValueError("Tác vụ chưa được hỗ trợ.")
    if action == "auto" and strict_review:
        pending = [c for c in tl.cuts if not c.approved and not c.match.startswith("AI ·")]
        if pending:
            update(p, review_pending=True)
            raise quota.ScriptPause("Duyệt hình", f"Còn {len(pending)} cảnh cần duyệt. Kiểm tra timeline, lưu điểm cắt và tiếp tục hoặc xuất theo bản thu.")
    if reference_auto:
        from review_timeline import fit_reference_cuts, reference_pending
        # Reuse existing WAVs and cut assignments. Only repair geometry inside assigned scenes.
        # Explicit export-by-recording never alters the saved timing.
        try:
            if not s.get("use_saved_timing"):
                fixed = fit_reference_cuts(cfg, tl, cancel_event=stop, allow_audio_fit=action == "auto" and cfg.omnivoice.mode != "external")
                if fixed:
                    tl.save(p / "timeline.json")
                    update(p, spans=output_spans(cfg, tl))
                    cb(0.71, f"Tự căn {fixed} đoạn trong đúng cảnh nguồn")
            else:
                from review_timeline import validate_reference_cuts
                validate_reference_cuts(cfg, tl)
        except ValueError as exc:
            update(p, review_pending=True)
            if action == "auto":
                raise quota.ScriptPause("Căn hình", str(exc)) from exc
            raise
        remaining = reference_pending(tl)
        if remaining:
            cb(0.72, f"Tự xuất bản nháp · {len(remaining)} mục chưa xác minh nội dung (không cần duyệt từng cảnh)")
        update(p, review_pending=False)
    if cfg.edit_profile == "lucia_story_v1" and action in ("auto", "export"):
        from speech_audit724 import auto_audit
        # Reuse previously checked recording; never reread an existing/imported take.
        from cpu738 import stage
        with stage("voice_audit"):
            speech_report = auto_audit(cfg, tl, lambda x,m: cb(.70+.02*x,m), stop,
                allow_retake=action=="auto" and not cached_audio and not use_saved and not s.get("use_saved_timing"))
        if speech_report.get("retaken") or speech_report.get("aligned_ids"):
            tl.save(p / "timeline.json")
            update(p, spans=output_spans(cfg,tl))
        if speech_report.get("status") == "unavailable":
            cb(.71,"Whisper kiểm tra WAV chưa sẵn sàng; tiếp tục xuất, ghi báo cáo")
        elif speech_report.get("differences"):
            cb(.71,f"Nghe lại: {len(speech_report['differences'])} câu có khác biệt ASR; giữ lời gốc, xem báo cáo")
    if cfg.edit_profile == "lucia_story_v1" and action in ("auto","export"):
        from story_engine729 import acoustic_report
        write_json(p / "audio_qa729.json", acoustic_report(tl))
    if not cfg.llm.offline_pipeline and cfg.subtitles.extra_langs and s.get("writer") == "manual" and s.get("translation_writer"):
        cfg.llm = writer(dict(s, writer=s["translation_writer"]))
    quota.units("render", 0, len(tl.cuts), span=3)
    cb(0.72, "Dựng hình, âm thanh và SRT")
    from cpu738 import stage
    with stage("render_export"):
        film, tracks = export_timeline(
            cfg, tl, lambda x, msg: cb(0.72 + 0.25 * x, msg), allow_draft=not strict_review, cancel_event=stop
        )
    from script_generator import export_detailed_script_txt

    txt_script = export_detailed_script_txt(tl.script, p / "kich_ban_chi_tiet.txt", tl, output_spans(cfg, tl))
    files = [
        film,
        *(v for k, v in tracks.items() if not k.startswith("_")),
        *existing_documents(film),
        *([txt_script] if txt_script.is_file() else []),
        *([p / x for x in ("video_qa724.json","speech_audit724.json","source_analysis724.json","shot_map724.json","audio_qa729.json","event_map729.json","story_qa729.json","speech_check.json","vision_report737.json") if (p/x).is_file()] if cfg.edit_profile=="lucia_story_v1" else []),
    ]
    warn = []
    if tracks.get("_warnings"):
        files.append(tracks["_warnings"])
        warn.append("Còn bản dịch cần kiểm tra.")
    if s.get("metadata"):
        try:
            from studio_publish import build
            docs, hint = build(cfg, tl.script, [asdict(c) for c in tl.candidates], s,
                                lambda x,m: cb(.97+.02*x,m), stop)
            files.extend(docs)
            warn.append(hint)
        except RenderCancelledError:
            raise
        except Exception as err:
            warn.append("Chưa tạo gói YouTube. "+safe_error(err))
    from review_timeline import reference_pending
    pending_count = len(reference_pending(tl)) if cfg.edit_profile == "lucia_story_v1" else sum(not c.approved and not c.match.startswith("AI ·") for c in tl.cuts)
    isdraft = bool(pending_count or film.stem.endswith("_nhap"))
    if isdraft and not pending_count:warn.append("Missing source evidence; see vision_report737.json and story notes.")
    measured = get_video_duration(film)
    files.extend(f for f in (p/"Kiem_tra_SRT.json",p/"SRT_da_loc.srt") if f.is_file() and f not in files and s.get("writer")!="manual")
    update(p, files=bundle(p, files), stage="Đã xuất nháp" if isdraft else "Đã xuất", combined=[], render_seconds=measured, review_pending=False)
    return {
        "film": film.name,
        "srt": tracks[cfg.subtitles.primary_lang].name,
        "draft": isdraft,
        "pending_count": pending_count,
        "automatic_review": reference_auto,
        "hint": f"Đã xuất {measured:.2f} giây. "
        + (f"Bản nháp · {pending_count} mục chưa xác minh nội dung; video đã xuất, không cần duyệt từng mục để tải xuống. " if isdraft and reference_auto else "Còn cảnh cần duyệt. " if isdraft else "")
        + " ".join(warn),
    }


def result(j):
    data = {k: v for k, v in j.items() if k not in ("stop", "rows")}
    data["rows"] = []
    for original in j["rows"]:
        row = original.copy()
        clock = row.pop("_clock", None)
        if clock and row.get("ok") is None and not j.get("done"):
            row.update(clock.snapshot())
        if "logs" in row:
            row["logs"] = list(row["logs"])
        data["rows"].append(row)
    return data


def work(j, s):
    if j.get("series_mode") in ("season", "full"):
        from season_review730 import run_compilation
        try:
            run_compilation(j, s)
        except Exception as exc:
            j["error"] = safe_error(exc)
        finally:
            with mutex:
                locked.difference_update(j["ids"])
                j["done"] = True
        return
    ids = j["ids"]
    series = j["series"]
    memory = {"cast": {}}
    blocked = {}
    active_group = j["group"]

    def public(opts):
        return {k: opts[k] for k in PUBLIC_SETTINGS if k in opts and k not in ("consent", "reference_text", "free_project_confirmed")}

    def task(i, pid):
        started = time.monotonic()
        opts = {}
        row = j["rows"][i]
        p = folder(pid)
        logs_buf = row.setdefault("logs", [])
        detail_log = p / "render_detail.log"

        def push_log(line: str):
            logs_buf.append(line)
            if len(logs_buf) > 250:
                del logs_buf[: len(logs_buf) - 250]
            try:
                with detail_log.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            except OSError:
                pass

        last_cb_msg = [None]
        cb_guard=threading.RLock()
        from studio_eta import JobClock

        clock = row["_clock"] = JobClock(j["action"], s, state(p))
        sink_tok = set_job_sink(push_log)
        from cpu738 import StageBook, _book, info
        book=StageBook();book_token=_book.set(book)

        def cb(n, m):
            with cb_guard:
                check_cancelled(j["stop"])
                if j["action"] in ("extract_srt", "voice_srt", "youtube", "audit"):
                    clock.units("other", round(100 * n), 100)
                if row.get("ok") is None:
                    row.update(step=m or row.get("step", ""), message=m, **clock.snapshot())
                if m and m != last_cb_msg[0]:
                    last_cb_msg[0] = m
                    log_event(f"{row.get('name', pid)}", f"{row.get('percent', 0)}% · {m}")
        try:
            cb(0.01, "Chuẩn bị")
            opts = dict(s, _group=active_group)
            opts.pop("_ready", None)
            opts.pop("_voice_failed", None)
            if len(ids) > 1:
                opts["title"] = state(p)["name"]
            if series:
                opts["intro"] = opts["outro"] = False
            context = (
                json.dumps({"episode": i + 1, "total": len(ids), "previous": memory}, ensure_ascii=False)
                if series
                else ""
            )
            before = state(p)
            saved_result = before.get("completed") or {}
            if (
                bool(s.get("resume"))
                and j["action"] == "auto"
                and saved_result.get("group") == active_group
                and all((p / saved_result["answer"][which]).is_file() for which in ("film", "srt"))
            ):
                ans = dict(saved_result["answer"], hint="Giữ bản đã xuất trong lượt này.")
            else:
                with quota.session(
                    opts, p / "_ai_cache", j["stop"], lambda text: row.update(message=text), blocked
                ) as runtime:
                    runtime.meter = clock
                    from cpu738 import info
                    hw=info()
                    quota.progress(f"Studio 7.74 · CPU · {hw['logical_cores']} logical cores · {hw['heavy_slots']} heavy slots · Gemini theo cấu hình")
                    previous = before.get("settings") or {}
                    if (opts.get("resume") and before.get("recovery")
                        and previous.get("writer") == opts.get("writer") == "gemini"):
                        runtime.prior_models = (previous.get("model"), previous.get("vision_model") or previous.get("model"))
                    ans = single(p, opts, j["action"], cb, j["stop"], context)
                    if opts.get("voice_provider") != s.get("voice_provider"):
                        ans["effective_voice"] = {
                            key: opts.get(key) for key in ("voice_provider", "voice_model", "voice")
                        }
                    if runtime.warnings:
                        ans["hint"] += " " + " ".join(runtime.warnings)
                    row.update(calls=runtime.calls, cache=runtime.hits, retries=runtime.retries)
                    if j["action"] not in ("frame", "preview", "audit", "extract_srt", "voice_srt", "youtube"):
                        update(
                            p,
                            settings=public(opts),
                            recovery=None,
                            last_logs=list(logs_buf[-150:]),
                            completed=dict(group=active_group, answer=ans) if j["action"] == "auto" else None,
                        )
            if series:
                story = ReviewScript.from_dict(read(p / "script.json"))
                memory.update(
                    {k: story.notes.get(k) for k in ("question", "last_clip", "episode", "open_threads")}
                )
                from studio_arc import episode
                memory.setdefault("history", []).append(episode(story, i+1))
                memory["tail"] = prose(story)[-1500:]
                for item in story.notes.get("cast", []):
                    memory["cast"][item["name"]] = item
            elapsed = round(time.monotonic() - started, 1)
            timing=clock.timing_report()
            timing.update(action=j["action"],completed=not ans.get("partial"),api_calls=row.get("calls",0),cache_hits=row.get("cache",0),cpu738=info(),parallel=book.snapshot())
            try:write_json(p / "performance737.json",timing)
            except OSError:pass
            row.update(
                percent=100 if not ans.get("partial") else row.get("percent",0),
                ok=not ans.get("partial"),
                partial=bool(ans.get("partial")),
                message=ans["hint"].rstrip() + f" · Xử lý {elapsed:.1f} giây",
                elapsed=elapsed,
                elapsed_sec=elapsed,
                eta_sec=0,
                data=ans,
            )
        except (quota.QuotaStop, quota.ScriptPause) as exc:
            log_event(f"{row.get('name', pid)}", str(exc), level="WARN")
            if j["action"] in ("auto", "script", "voice"):
                recovery = dict(
                    action=j["action"],
                    audio=bool(opts.get("_ready")),
                    message=str(exc),
                    reason=exc.reason,
                    ids=ids,
                    group=active_group,
                    series=series,
                    series_mode=j.get("series_mode", "join" if series else "independent"),
                    series_order=j.get("series_order", "name"),
                    wait=exc.wait,
                    at=time.time(),
                    stage=exc.stage,
                    logs=list(logs_buf[-150:]),
                )
                update(
                    p, recovery=recovery, last_logs=list(logs_buf[-150:]), settings=public(opts), completed=None
                )
            row.update(ok=False, quota=isinstance(exc, quota.QuotaStop), recoverable=True, message=str(exc))
        except Exception as exc:
            from offline736 import LOCAL_VOICES
            local_failure = bool(opts.get("offline_pipeline") and opts.get("voice_provider") in LOCAL_VOICES)
            if (
                not j["stop"].is_set()
                and opts.get("_voice_failed")
                and opts.get("_ready")
                and j["action"] in ("voice", "auto")
                and (local_failure or (opts.get("voice_provider", "edge_tts") == "edge_tts"
                     and (isinstance(exc, (TimeoutError, ConnectionError)) or "edge" in str(exc).lower())))
            ):
                message = ("Giọng cục bộ chưa hoàn tất. Giữ kịch bản và WAV hợp lệ. " if local_failure else "Không hoàn tất giọng Edge. ") + safe_error(exc)
                log_event(f"{row.get('name', pid)}", message, level="WARN")
                recovery = dict(
                    action=j["action"],
                    audio=True,
                    message=message,
                    reason="local_tts" if local_failure else "edge",
                    ids=ids,
                    group=active_group,
                    series=series,
                    series_mode=j.get("series_mode", "join" if series else "independent"),
                    series_order=j.get("series_order", "name"),
                    wait=0,
                    at=time.time(),
                    stage="Giọng đọc",
                    logs=list(logs_buf[-150:]),
                )
                update(
                    p, recovery=recovery, last_logs=list(logs_buf[-150:]), settings=public(opts), completed=None
                )
                row.update(
                    ok=False,
                    recoverable=True,
                    message=message,
                    error_detail=message,
                    fix_action="retry_episode",
                    fix_label="Chạy lại tập này",
                )
            else:
                tb = traceback.format_exc()
                log_event(f"{row.get('name', pid)}", f"LỖI ({type(exc).__name__}): {exc}\n{tb}", level="ERROR")
                update(p, last_logs=list(logs_buf[-150:]))
                err_msg = "Đã dừng." if j["stop"].is_set() else safe_error(exc)
                m_sid = re.search(r"(?:Câu|Đoạn|câu|đoạn|#)\s*(\d+)", err_msg)
                failed_sid = int(m_sid.group(1)) if m_sid else None
                row.update(
                    ok=False,
                    message=err_msg,
                    error_detail=err_msg,
                    failed_sid=failed_sid,
                    fix_action=("open_cut" if failed_sid else "retry_episode"),
                    fix_label=(f"Mở & sửa câu #{failed_sid}" if failed_sid else "Làm lại tập này"),
                )
        finally:
            if row.get("ok") is not True:
                row.update(elapsed_sec=round(time.monotonic()-started, 1), eta_sec=None)
                timing=clock.timing_report()
                timing.update(action=j["action"],completed=False,api_calls=row.get("calls"),cache_hits=row.get("cache"),error=row.get("message", ""),cpu738=info(),parallel=book.snapshot())
                try:write_json(p / "performance737.json",timing)
                except OSError:pass
            row.pop("_clock", None)
            _book.reset(book_token)
            reset_job_sink(sink_tok)

    try:
        if series:
            for i, pid in enumerate(ids):
                task(i, pid)
                if not j["rows"][i].get("ok"):
                    for item in j["rows"][i + 1 :]:
                        item.update(message="Chờ sửa tập trước.", ok=False)
                    break
            if all(row.get("ok") for row in j["rows"]) and not j["stop"].is_set():
                if j["action"]=="script":
                    first = folder(ids[0])
                    doc = first / "Kich_ban_ca_mua.txt"
                    tmp = doc.with_suffix(".part")
                    tmp.write_text("\n\n".join(prose(ReviewScript.from_dict(read(folder(pid)/"script.json")))
                                    for pid in ids), encoding="utf-8-sig")
                    tmp.replace(doc)
                    j["combined"] = saved(first, [doc])
                    update(first, combined=j["combined"])
                    j["message"] = "Đã lưu kịch bản cả mùa ở dự án tập đầu. Chưa tạo giọng."
                    return
                if j.get("series_mode") == "continuity":
                    first = folder(ids[0])
                    doc = first / "Kich_ban_noi_tiep.txt"
                    tmp = doc.with_suffix(".part")
                    tmp.write_text("\n\n".join(prose(ReviewScript.from_dict(read(folder(pid)/"script.json"))) for pid in ids), encoding="utf-8-sig")
                    tmp.replace(doc)
                    j["combined"] = saved(first, [doc])
                    update(first, combined=j["combined"])
                    j["message"] = "Đã dựng từng tập riêng, giữ mạch truyện xuyên tập."
                    return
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
            from batch731 import workers
            with ThreadPoolExecutor(max_workers=workers(s, len(ids))) as pool:
                futures = [pool.submit(task, i, pid) for i, pid in enumerate(ids)]
                for f in as_completed(futures):
                    f.result()
            if j["action"] in ("extract_srt", "voice_srt") and len(ids)>1 and not j["stop"].is_set():
                from batch731 import subtitle_bundle
                subtitle_bundle(sys.modules[__name__], j)
    except Exception as e:
        j["error"] = safe_error(e)
    finally:
        with mutex:
            locked.difference_update(ids)
            j["done"] = True
        _save_jobs_history()


@app.post("/api/run/{action}")
def run(action: str, s: dict):
    from offline736 import normalize
    s = normalize(s,voice_job=action in ("auto","voice","revoice","regen_cut","regen_all_flagged"))
    ids = s.pop("ids", [])
    from season_review730 import normalize_mode, episode_order
    mode = normalize_mode(s)
    if action not in (
        "script",
        "lines",
        "review_saved",
        "voice",
        "export",
        "capcut",
        "auto",
        "preview",
        "cut",
        "revoice",
        "regen_cut",
        "regen_all_flagged",
        "audit",
        "frame",
        "extract_srt", "voice_srt", "youtube",
    ):
        raise ValueError("Chọn tác vụ hợp lệ.")
    if not isinstance(ids, list) or not 1 <= len(ids) <= 20 or len(set(ids)) != len(ids):
        raise ValueError("Chọn từ 1 đến 20 phim khác nhau.")
    subtitle_batch = action in ("extract_srt", "voice_srt")
    if subtitle_batch:
        mode = "independent"
    if not s.get("resume") and len(ids) == 1 and action not in ("auto", "script"):
        mode = "independent"
    if mode in ("season", "full") and (len(ids) < 2 or action not in ("auto", "script")):
        raise ValueError("Tổng hợp mùa/trọn bộ cần ít nhất 2 tập và tác vụ Chạy tự động hoặc Chỉ viết kịch bản.")
    if mode in ("season", "full") and (s.get("writer") == "manual" or s.get("board") is not None):
        raise ValueError("Tổng hợp cần AI đọc dẫn chứng. Không dùng lời nhập tay hoặc bảng dựng một tập.")
    if mode in ("season", "full") and (s.get("edit_profile") != "lucia_story_v1" or (not s.get("vision") and not s.get("offline_pipeline"))):
        raise ValueError("Tổng hợp mùa/trọn bộ cần Mẫu review anime TikTok và bật Đọc hình AI.")
    if len(ids) > 1 and action=="auto" and s.get("voice_provider") == "external":
        raise ValueError("Mỗi bản thu chỉ ghép với một tập. Chọn riêng tập tương ứng.")
    if len(ids) > 1 and not subtitle_batch and (action not in ("auto", "script") or s.get("writer") == "manual"):
        raise ValueError("Chọn AI viết kịch bản khi chạy nhiều phim.")
    for key, default, maximum in (
        ("ai_rpm", 30, 600),
        ("tts_rpm", 24, 600),
        ("retries", 2, 4),
        ("worker_count", 4, 8),
    ):
        s[key] = limit(s.get(key), default, maximum)
    if s.get("board") is not None and (action != "script" or len(ids) != 1 or s.get("writer") != "manual"):
        raise ValueError("Chọn một phim và chế độ nhập lời để nhập bảng dựng.")
    group = uuid4().hex
    if s.get("resume"):
        recs = []
        for pid in ids:
            d = state(folder(pid))
            keys = ("compilation_recovery",) if mode in ("season", "full") else ("recovery", "compilation_recovery")
            recs.extend(d.get(key) or {} for key in keys)
        rec = next((r for r in recs if r.get("action") == action and set(r.get("ids", [])) == set(ids)), None)
        if not rec:
            raise ValueError("Lượt cần tiếp tục đã thay đổi. Mở lại dự án để kiểm tra.")
        ids = list(rec["ids"])
        group = rec["group"]
        s["series"] = rec["series"]
        mode = rec.get("series_mode", "join" if rec["series"] else "independent")
        s["series_order"] = rec.get("series_order", "name")
        if rec.get("series_title") is not None:
            s["series_title"] = rec["series_title"]
    series = bool(len(ids) > 1 and mode != "independent")
    order = s.get("series_order", "name")
    if order not in ("name", "queue"):
        raise ValueError("Thứ tự tập không hợp lệ.")
    if series and not s.get("resume") and order == "name":
        ids = sorted(ids, key=lambda x: episode_order(state(folder(x))["name"]))
    s.update(series=series, series_mode=mode, series_order=order)
    if mode in ("season", "full") and (len(ids) < 2 or action not in ("script", "auto") or s.get("writer") == "manual" or s.get("edit_profile") != "lucia_story_v1" or (not s.get("vision") and not s.get("offline_pipeline"))):
        raise ValueError("Tiếp tục tổng hợp cần đúng danh sách tập, AI và preset anime có đọc hình.")
    rows = [dict(project_id=pid, name=state(folder(pid))["name"], step="Chờ xử lý", message="Đang chờ", percent=0) for pid in ids]
    with mutex:
        if any(not job["done"] for job in _install_jobs.values()):
            raise ValueError("Đang cài thư viện. Chờ hoàn tất trước khi dựng phim.")
        active_jobs = sum(1 for jb in jobs.values() if not jb.get("done"))
        if active_jobs >= MAX_CONCURRENT_JOBS:
            raise ValueError(f"Đang render {active_jobs} dự án cùng lúc (tối đa {MAX_CONCURRENT_JOBS} dự án để giữ chất lượng ổn định). Chờ 1 dự án xong rồi chạy tiếp.")
        if set(ids) & locked:
            raise ValueError("Dự án đang chạy. Đợi hoàn tất hoặc dừng tác vụ hiện tại.")
        for key in list(jobs):
            if len(jobs) > 50 and jobs[key]["done"]:
                del jobs[key]
        jid = uuid4().hex
        locked.update(ids)
        j = jobs[jid] = dict(
            id=jid,
            group=group,
            action=action,
            ids=ids,
            series=series,
            series_mode=mode,
            series_order=order,
            started_at=time.time(),
            stop=threading.Event(),
            rows=rows,
            done=False,
        )
        POOL.submit(work, j, s)
    _save_jobs_history()
    return {"id": jid}


@app.post("/api/voicebox/profiles")
def voicebox_profiles():
    from voicebox_local import voices, status
    try:
        return dict(ok=True, voices=voices(), **status())
    except Exception as exc:
        return dict(ok=False, voices=[], error=safe_error(exc), **status())


@app.post("/api/project/{pid}/export-capcut")
def api_export_capcut(pid: str):
    p = folder(pid)
    s = state(p)
    tl = Timeline.load(p / "timeline.json")
    profile = tl.script.notes.get("edit_profile", "legacy")
    cfg = config(p, {**(s.get("settings") or {}), "edit_profile": profile, "writer": "manual"}, False)
    from capcut_export import export_capcut_draft
    capcut_zip = p / "capcut_draft.zip"
    if profile == "lucia_story_v1":
        from review_timeline import validate_reference_cuts
        try:
            validate_reference_cuts(cfg, tl)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    export_capcut_draft(cfg, tl, capcut_zip, scale=1.0 if profile == "lucia_story_v1" else 1.05)
    return {"ok": True, "file": capcut_zip.name, "url": out(p, capcut_zip)}


@app.post("/api/project/{pid}/approve-all")
def approve_all_cuts(pid: str):
    """Approve all timeline cuts after validation for reference projects."""
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang xử lý. Hãy dừng trước khi duyệt.")
    tl_path = p / "timeline.json"
    if not tl_path.is_file():
        raise HTTPException(400, "Chưa có Timeline để duyệt cảnh.")
    from dataclasses import replace

    tl = Timeline.load(tl_path)
    if tl.script.notes.get("edit_profile") == "lucia_story_v1":
        from review_timeline import validate_reference_cuts
        cfg = config(p, {**(state(p).get("settings") or {}), "edit_profile": "lucia_story_v1", "writer": "manual"}, needs_voice=False)
        try:
            validate_reference_cuts(cfg, tl, require_evidence=True)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    tl.cuts = [
        replace(c, approved=True, match=(c.match if c.match.startswith("AI ·") else "Đã duyệt")) for c in tl.cuts
    ]
    tl.save(tl_path)
    update(p, review_pending=False)
    return {"message": f"Đã duyệt toàn bộ {len(tl.cuts)} cảnh.", "count": len(tl.cuts)}


@contextmanager
def _script_review_lock(pid):
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang xử lý. Hãy dừng trước khi duyệt lời.")
        locked.add(pid)
    try:
        if state(p).get("source_changed"):
            raise HTTPException(409, "Nguồn hoặc SRT đã thay đổi. Tạo lại kịch bản trước khi duyệt.")
        if not (p / "script.json").is_file():
            raise HTTPException(404, "Chưa có kịch bản để duyệt.")
        yield p
    finally:
        with mutex:
            locked.discard(pid)


def _review_sid(body):
    sid = body.get("sid", 0)
    if type(sid) is not int or sid <= 0:
        raise HTTPException(400, "Thiếu mã câu hợp lệ.")
    return sid


def _set_review_text(seg, text, language):
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(400, "Lời dẫn không được để trống.")
    text = text.strip()
    if text != seg.narration_text:
        seg.narration_text = text
        seg.estimated_duration_sec = round(len(text.split()) / 3.8, 3)
        seg.actual_audio_sec = None
        seg.audio_path = None
        seg.sub_timings = []
        for key in ("parts", "pivot"):
            seg.editorial.pop(key, None)
        seg.editorial["original"] = text
    return text


def _clear_review_checks(notes, sids):
    notes["checks"] = [c for c in notes.get("checks", []) if not (
        isinstance(c, str) and any(re.match(rf"^Câu {sid}(?:\s+·\s+Chờ duyệt|\s+cần duyệt\s+·)", c, re.I) for sid in sids)
    )]


def _save_review(p, sc):
    pending = [int(x["id"]) for x in sc.notes.get("audit", []) if x.get("status") == "Chờ duyệt"]
    draft(p, sc)
    write_json(p / "story_notes.json", sc.notes)
    (p / "timeline.json").unlink(missing_ok=True)
    update(p, script_review_pending=bool(pending), review_pending=False, completed=None)
    return pending


@app.post("/api/project/{pid}/approve-script-line")
def approve_script_line(pid: str, body: dict):
    """Explicit human confirmation. Do not label it as a successful AI check."""
    with _script_review_lock(pid) as p:
        sc = ReviewScript.from_dict(read(p / "script.json"))
        audit = sc.notes.get("audit") or []
        by_id = {seg.segment_id: seg for seg in sc.segments}
        waiting = {int(x["id"]) for x in audit if x.get("status") == "Chờ duyệt"}
        all_pending = body.get("approve_all") is True
        sid = _review_sid(body) if not all_pending or "sid" in body else None
        if sid is not None and sid not in waiting:
            raise HTTPException(409, "Câu này không còn chờ duyệt. Tải lại dự án.")
        selected = waiting if all_pending else {sid}
        if not selected or any(n not in by_id for n in selected):
            raise HTTPException(409, "Danh sách câu chờ duyệt đã thay đổi. Tải lại dự án.")
        if sid is not None and "text" in body:
            _set_review_text(by_id[sid], body["text"], sc.language)
        for x in audit:
            n = int(x["id"])
            if n in selected:
                x.update(status="Đạt", approval="human", reason="Người dùng xác nhận thủ công (không phải kết luận AI).", after=by_id[n].narration_text)
        _clear_review_checks(sc.notes, selected)
        remaining = _save_review(p, sc)
        return {"ok": True, "pending": len(remaining), "next_pending_sid": remaining[0] if remaining else None,
                "message": f"Đã xác nhận {len(selected)} câu. Còn {len(remaining)} câu chờ duyệt."}


@app.post("/api/project/{pid}/regen-script-line")
def regen_script_line(pid: str, body: dict):
    """Actually call the selected AI for one line; commit only a valid replacement."""
    from copy import deepcopy
    from script_quality import audit
    from script_generator import _call_llm_json
    with _script_review_lock(pid) as p:
        sid = _review_sid(body)
        sc = ReviewScript.from_dict(read(p / "script.json"))
        seg = next((s for s in sc.segments if s.segment_id == sid), None)
        old_audit = next((x for x in sc.notes.get("audit", []) if int(x["id"]) == sid and x.get("status") == "Chờ duyệt"), None)
        if seg is None or old_audit is None:
            raise HTTPException(409, "Câu này không còn chờ duyệt. Tải lại dự án.")
        shots = {int(k): v for k, v in (read(p / "scene_evidence.json", {}) or {}).items()}
        if not seg.clip_indices or any(k not in shots for k in seg.clip_indices):
            raise HTTPException(400, "Thiếu dữ liệu hình và thoại của câu. Giữ nguyên lời cũ.")
        opts = dict(state(p).get("settings") or {})
        incoming = body.get("writer_options") or {}
        if not isinstance(incoming, dict):
            raise HTTPException(400, "Thiết lập AI không hợp lệ.")
        opts.update({k: incoming[k] for k in ("writer", "model_policy", "billing_mode", "free_project_confirmed", "model", "vision_model", "backup_model", "writer_key", "backup_writer_key", "ai_rpm", "retries") if k in incoming and incoming[k] is not None})
        from offline736 import normalize
        opts=normalize(opts)
        cfg = config(p, opts, needs_voice=False)
        if opts.get("writer") == "manual" or not cfg.llm.api_key:
            raise HTTPException(400, "Chọn dịch vụ AI và nhập API key trong Kết nối AI, hoặc sửa lời thủ công.")
        cfg.grounded = bool(sc.notes.get("grounded"))
        cfg.script_language = sc.language
        cfg.content_type = sc.content_type
        if not cfg.character_roster:
            cfg.character_roster = sc.notes.get("roster", [])
        candidate = deepcopy(seg)
        if "text" in body:
            _set_review_text(candidate, body["text"], sc.language)
        notes = deepcopy(sc.notes)
        notes["checks"] = []
        # No response cache for a user-requested retry; preserve the saved script on failure.
        with quota.session(opts, None):
            audit(cfg, [candidate], shots, notes, None, _call_llm_json, context_segments=sc.segments,
                  force_rewrite=True, rewrite_reason=old_audit.get("reason", ""))
        result = next((x for x in notes["audit"] if x["id"] == sid), {})
        if result.get("status") != "Đã viết lại" or candidate.narration_text == seg.narration_text:
            raise HTTPException(422, "AI chưa tạo được câu thay thế hợp lệ. Giữ nguyên lời đã lưu. " + str(result.get("reason", "")))
        _set_review_text(seg, candidate.narration_text, sc.language)
        old_audit.update(status="Chờ duyệt", reason="AI đã viết lại câu. Kiểm tra hình, thoại và xác nhận trước khi tiếp tục.", after=seg.narration_text)
        _clear_review_checks(sc.notes, {sid})
        sc.notes["checks"].append(f"Câu {sid} cần duyệt · {old_audit['reason']}")
        pending = _save_review(p, sc)
        return {"ok": True, "sid": sid, "text": seg.narration_text, "pending": len(pending), "message": old_audit["reason"]}


@app.post("/api/project/{pid}/delete-script-line")
def delete_script_line(pid: str, body: dict):
    """Delete a segment from script.json and renumber segments & audit rows cleanly."""
    with _script_review_lock(pid) as p:
        sid = _review_sid(body)
        sc = ReviewScript.from_dict(read(p / "script.json"))
        if len(sc.segments) <= 1:
            raise HTTPException(400, "Kịch bản cần giữ lại ít nhất 1 câu.")
        idx = next((i for i, seg in enumerate(sc.segments) if seg.segment_id == sid), None)
        if idx is None:
            raise HTTPException(404, f"Không tìm thấy câu #{sid} trong kịch bản.")
        sc.segments.pop(idx)
        for new_id, seg in enumerate(sc.segments, 1):
            seg.segment_id = new_id
        new_audit = []
        for row in sc.notes.get("audit") or []:
            rid = int(row.get("id", 0))
            if rid == sid:
                continue
            row = dict(row)
            if rid > sid:
                row["id"] = rid - 1
            new_audit.append(row)
        sc.notes["audit"] = new_audit
        _clear_review_checks(sc.notes, {sid})
        pending = _save_review(p, sc)
        return {
            "ok": True,
            "pending": len(pending),
            "lines": [seg.narration_text for seg in sc.segments],
            "message": f"Đã xóa câu #{sid} khỏi kịch bản.",
        }


def _apply_delete_timeline_sids(p: Path, sids: list[int]) -> int:
    tl_path = p / "timeline.json"
    sc_path = p / "script.json"
    if not tl_path.is_file() or not sc_path.is_file():
        raise HTTPException(400, "Chưa có Timeline để xóa đoạn.")
    tl = Timeline.load(tl_path)
    sc = ReviewScript.from_dict(read(sc_path))
    target_sids = sorted({int(x) for x in sids if int(x) > 0}, reverse=True)
    if not target_sids:
        raise HTTPException(400, "Chọn ít nhất 1 đoạn cần xóa.")
    positions = []
    for sid in target_sids:
        try:
            positions.append(tl.position(sid))
        except StopIteration:
            raise HTTPException(404, f"Không tìm thấy đoạn #{sid} trên Timeline.")
    if len(tl.cuts) - len(positions) < 1:
        raise HTTPException(400, "Timeline cần giữ lại ít nhất 1 đoạn.")
    removed_parents = set()
    old_rec = dict(tl.recording or {})
    new_rec_by_old_sid = {str(c.sentence_id): old_rec.get(str(c.sentence_id)) for c in tl.cuts}
    for pos in sorted(positions, reverse=True):
        removed_cut = tl.cuts.pop(pos)
        tl.script.segments.pop(pos)
        removed_parents.add(removed_cut.parent_id)
    new_rec = {}
    for j, c in enumerate(tl.cuts):
        old_sid = str(c.sentence_id)
        tl.cuts[j] = replace(c, sentence_id=j + 1)
        tl.script.segments[j].segment_id = j + 1
        if new_rec_by_old_sid.get(old_sid) is not None:
            new_rec[str(j + 1)] = new_rec_by_old_sid[old_sid]
    cfg = config(p, state(p).get("settings") or {}, needs_voice=False)
    tl.recording = new_rec
    tl.narration_signature = _narration_signature(cfg, tl.script)
    still_used_parents = {c.parent_id for c in tl.cuts}
    orphan_parents = removed_parents - still_used_parents
    if orphan_parents:
        sc.segments = [seg for seg in sc.segments if seg.segment_id not in orphan_parents]
        id_map = {}
        for new_id, seg in enumerate(sc.segments, 1):
            id_map[seg.segment_id] = new_id
            seg.segment_id = new_id
        for j, c in enumerate(tl.cuts):
            if c.parent_id in id_map:
                tl.cuts[j] = replace(c, parent_id=id_map[c.parent_id])
        sc.notes["audit"] = [
            {**row, "id": id_map[int(row["id"])]}
            for row in (sc.notes.get("audit") or [])
            if int(row.get("id", 0)) in id_map
        ]
    draft(p, sc)
    tl.save(tl_path)
    update(p, spans=output_spans(cfg, tl), stage=f"Đã xóa {len(positions)} đoạn trên Timeline")
    return len(positions)


@app.post("/api/project/{pid}/delete-cut")
def delete_timeline_cut(pid: str, body: dict):
    """Delete a timeline cut and its narration segment, then renumber remaining cuts."""
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang xử lý. Hãy dừng trước khi xóa.")
    sid = int(body.get("sid", 0))
    _apply_delete_timeline_sids(p, [sid])
    return {"ok": True, "message": f"Đã xóa đoạn #{sid} khỏi Timeline."}


@app.post("/api/project/{pid}/delete-cuts")
def delete_timeline_cuts(pid: str, body: dict):
    """Delete multiple selected timeline cuts atomically and renumber remaining cuts."""
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang xử lý. Hãy dừng trước khi xóa.")
    count = _apply_delete_timeline_sids(p, body.get("sids") or [])
    return {"ok": True, "deleted": count, "message": f"Đã xóa {count} đoạn khỏi Timeline."}


@app.post("/api/project/{pid}/approve-cut")
def approve_single_cut(pid: str, body: dict):
    """Approve a single timeline segment; reject invalid edits rather than hiding them."""
    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang xử lý. Hãy dừng trước khi duyệt.")
    tl_path = p / "timeline.json"
    if not tl_path.is_file():
        raise HTTPException(400, "Chưa có Timeline để duyệt cảnh.")
    sid = int(body.get("sid") or 0)
    if sid <= 0:
        raise HTTPException(400, "Thiếu mã đoạn cần duyệt.")
    tl = Timeline.load(tl_path)
    try:
        idx = tl.position(sid)
    except Exception:
        raise HTTPException(404, f"Không tìm thấy đoạn {sid} trong Timeline.")
    cut = tl.cuts[idx]
    cin = body.get("cin")
    cout = body.get("cout")
    new_in = float(cin) if cin is not None else cut.source_in
    new_out = float(cout) if cout is not None else cut.source_out
    from review_timeline import clip_for_cut
    profile = tl.script.notes.get("edit_profile", "legacy")
    cfg = config(p, {**(state(p).get("settings") or {}), "edit_profile": profile, "writer": "manual"}, needs_voice=False)
    cut = clip_for_cut(cfg, tl, idx, new_in, new_out)
    if profile == "lucia_story_v1":
        zones = read(p / "skip.json", [])
        from review_timeline import cut_ranges
        if any(x < b - 0.001 and y > a + 0.001 for a, b in zones for x,y in cut_ranges(cut)):
            raise ValueError("Điểm cắt nằm trong khoảng nguồn đã loại bỏ.")
    tl.cuts[idx] = cut
    tl.save(tl_path)
    rem = [
        c for c in tl.cuts
        if not c.approved and (not c.match.startswith("AI ·") or c.match.startswith("Cần"))
    ]
    if not rem:
        update(p, review_pending=False)
    return {
        "ok": True,
        "sid": sid,
        "message": f"Đã duyệt đoạn {sid}.",
        "pending": len(rem),
        "next_pending_sid": rem[0].sentence_id if rem else None,
    }


@app.post("/api/project/{pid}/segment-voice")
def upload_segment_voice(pid: str, sid: int, file: UploadFile = File(...)):
    from tempfile import TemporaryDirectory
    import soundfile as sf
    import numpy as np
    from tts_omnivoice import _read_audio
    from studio_voice7 import pace

    p = folder(pid)
    with mutex:
        if pid in locked:
            raise HTTPException(409, "Dự án đang chạy. Hãy đợi tác vụ kết thúc.")
        locked.add(pid)
    try:
        path = p / "timeline.json"
        if not path.is_file() or not state(p).get("spans"):
            raise HTTPException(400, "Tạo timeline trước khi thay bản thu.")
        tl = Timeline.load(path)
        try:
            idx = tl.position(sid)
        except (StopIteration, IndexError, ValueError):
            raise HTTPException(400, "Không tìm được câu cần thay.")
        seg = tl.script.segments[idx]
        target = round(24000 * seg.actual_audio_sec)
        folder_audio = p / "timeline_audio"
        folder_audio.mkdir(exist_ok=True)
        ext = Path(file.filename or "").suffix.lower()
        if ext not in (".wav", ".mp3", ".aac", ".m4a", ".ogg", ".webm", ".flac"):
            raise ValueError("Định dạng âm thanh chưa hỗ trợ.")
        with TemporaryDirectory(dir=folder_audio) as tmp:
            raw = Path(tmp) / ("take" + ext)
            copy_file(file, raw)
            if raw.stat().st_size > 50000000:
                raise ValueError("Chọn một câu dưới 50 MB.")
            data, _ = _read_audio(raw, Path(tmp) / "mono.wav", None)
            data = pace(data)
            if len(data) < 4800:
                raise ValueError("Bản thu quá ngắn.")
            gap = min(round(seg.pause_ms * 24), max(0, target - 6000))
            budget = target - gap
            if len(data) > budget * 1.35 or len(data) < budget * 0.75:
                raise ValueError(
                    f"Bản thu dài {len(data) / 24000:.2f}s, cần gần {budget / 24000:.2f}s để giữ giọng tự nhiên. Đã giữ bản cũ."
                )
            tmp_in = Path(tmp) / "trim.wav"
            sf.write(tmp_in, data, 24000)
            if abs(len(data) - budget) > 180:
                data, _ = _read_audio(tmp_in, Path(tmp) / "paced.wav", None, tempo=len(data) / budget)
            if len(data) > target + 960:
                raise ValueError("Không thể căn hết lời, đã giữ bản cũ.")
            end = min(len(data), target)
            final = folder_audio / f"custom_{sid}_{uuid4().hex}.wav"
            sf.write(final, np.pad(data[:target], (0, max(0, target - len(data)))), 24000)
            seg.audio_path = str(final)
            seg.editorial["uploaded"] = True
            seg.sub_timings = [dict(text=seg.narration_text, start_offset=0, end_offset=end / 24000)]
            from studio_recording import digest
            tl.recording[str(sid)] = digest(final)
            tl.save(path)
            update(p, files=[], combined=[], completed=None, stage="Đã thay giọng · cần xuất lại")
        return dict(
            duration=target / 24000,
            clip_span=target / 24000,
            message=f"Đã thay câu {sid} · giữ mốc {target / 24000:.3f}s. Hãy nghe lại và xuất video.",
        )
    finally:
        with mutex:
            locked.discard(pid)


@app.get("/api/jobs")
def list_jobs():
    with mutex:
        recent = sorted(jobs.values(), key=lambda x: float(x.get("started_at") or 0), reverse=True)[:30]
        return {"jobs": [_serialize_job(j) for j in recent]}


@app.get("/api/job/{jid}")
def get_job(jid: str):
    if jid not in jobs:
        raise HTTPException(404, "Không còn tiến trình. Mở lại dự án.")
    return result(jobs[jid])


@app.get("/api/project/{pid}/logs")
def get_project_logs(pid: str, limit: int = 200):
    p = folder(pid)
    detail_log = p / "render_detail.log"
    if detail_log.is_file():
        lines = detail_log.read_text(encoding="utf-8", errors="replace").splitlines()
        return {"logs": lines[-min(400, max(20, limit)) :]}
    return {"logs": (state(p).get("last_logs") or [])[-min(400, max(20, limit)) :]}


_install_jobs: dict[str, dict] = {}
_install_lock = threading.Lock()


def _pkg_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:
        return ""


def _isolated_package(folder_name, package):
    env = BASE / folder_name
    py = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.is_file():
        return ""
    try:
        result = subprocess.run([str(py), "-c", "from importlib.metadata import version; print(version("+repr(package)+"))"],
                                capture_output=True, text=True, timeout=5)
        return result.stdout.strip()[:80] if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _inspect_system_deps() -> dict:
    import shutil

    ff_ok = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    ff_ver = ""
    if ff_ok:
        try:
            out_v = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=5)
            first = (out_v.stdout or "").splitlines()[:1]
            if first:
                ff_ver = first[0].split("Copyright")[0].replace("ffmpeg version", "").strip()[:36]
        except Exception:
            ff_ver = "OK"

    genai_v = _pkg_version("google-genai")
    whisper_v = _pkg_version("faster-whisper")
    edge_v = _pkg_version("edge-tts")
    vieneu_v = _pkg_version("vieneu")
    piper_pkg_v = _pkg_version("piper-tts")
    piper_model_ok = catalog()["piper"]
    isolated_omni = (BASE / ".venv_omnivoice" / "studio_clone.ready").is_file()
    omni_v = _isolated_package(".venv_omnivoice", "omnivoice") if isolated_omni else ""
    torch_v = _isolated_package(".venv_omnivoice", "torch") if omni_v else ""
    vibe_isolated = _isolated_package(".venv_vibevoice", "vibevoice") if (BASE / ".venv_vibevoice" / "studio_vibevoice.ready").is_file() else ""
    vibe_main = _pkg_version("vibevoice")
    from clone_dependency import transformer_conflicts
    clone_conflicts = transformer_conflicts()
    from voicebox_local import status as voicebox_status
    vb = voicebox_status()

    items = [
        {
            "id": "core",
            "name": "Gói nền tảng (Gemini, Whisper, Edge TTS)",
            "installed": bool(genai_v and whisper_v and edge_v),
            "version": ", ".join(
                x
                for x in (
                    genai_v and f"genai {genai_v}",
                    whisper_v and f"whisper {whisper_v}",
                    edge_v and f"edge {edge_v}",
                )
                if x
            ),
            "detail": "Gemini chỉ viết kịch bản; Whisper nhận dạng thoại cục bộ. Edge giữ thư viện tương thích cũ, không có trong bộ giọng mới.",
            "can_install": True,
            "can_update": True,
        },
        {
            "id": "ffmpeg",
            "name": "FFmpeg & FFprobe",
            "installed": ff_ok,
            "version": ff_ver,
            "detail": "Bắt buộc để cắt ghép video, trộn nhạc nền và căn chỉnh âm thanh.",
            "can_install": True,
            "can_update": True,
        },
        {
            "id": "vieneu",
            "name": "VieNeu-TTS v3 Turbo (48kHz Offline)",
            "installed": bool(vieneu_v),
            "version": vieneu_v,
            "detail": "Giọng đọc tiếng Việt 48kHz chạy trực tiếp trên máy không cần mở app ngoài.",
            "can_install": True,
            "can_update": True,
        },
        {
            "id": "piper",
            "name": "Piper VAIS (Offline nhẹ)",
            "installed": bool(piper_pkg_v and piper_model_ok),
            "version": piper_pkg_v + (" + model VAIS" if piper_model_ok else " (thiếu model)"),
            "detail": "Giọng Việt offline siêu nhẹ, không phụ thuộc mạng hay GPU.",
            "can_install": True,
            "can_update": True,
        },
        {
            "id": "omnivoice",
            "name": "OmniVoice Clone (Nhân bản giọng)",
            "installed": bool(omni_v and torch_v),
            "version": ", ".join(
                x for x in (omni_v and f"omnivoice {omni_v}", torch_v and f"torch {torch_v}") if x
            ),
            "detail": "Cài riêng .venv_omnivoice; sau khi cài chạy CHAY_STUDIO_CLONE.bat. Không sửa .venv chính. " + ("Xung đột môi trường hiện tại: " + "; ".join(clone_conflicts) if clone_conflicts else ""),
            "can_install": True,
            "can_update": True,
            "bulk_install": False,
        },
        {
            "id": "vibevoice",
            "name": "Microsoft VibeVoice (github.com/microsoft/VibeVoice)",
            "installed": bool(vibe_isolated or vibe_main),
            "version": (vibe_isolated + " · môi trường riêng") if vibe_isolated else (vibe_main + " · thư viện cũ" if vibe_main else ""),
            "detail": "Cài/cập nhật thư viện chính thức vào .venv_vibevoice. Giọng vẫn cần API VibeVoice tương thích đang chạy ở cổng 8000; cài thư viện không đồng nghĩa API đã chạy.",
            "can_install": True,
            "can_update": True,
            "bulk_install": False,
        },
        {
            "id": "voicebox",
            "name": "Voicebox Studio (Offline)",
            "installed": vb["installed"],
            "version": "Backend riêng đang chạy" if vb["running"] else "Có bộ chạy" if vb["installed"] else "Chưa cài",
            "detail": vb["detail"] + " Nút cài/cập nhật bộ chạy tương thích; tải model/profile qua setup_voicebox_offline.bat một lần.",
            "can_install": True,
            "can_update": True,
            "bulk_install": False,
        },
    ]
    from subtitle732 import local_status
    local = local_status()
    items.append({"id":"vse","name":"VSE Offline · OCR phụ đề màn hình (GitHub)","installed":local["vse"],
                  "version":"2.2.0 · bản đã khóa" if local["vse"] else "",
                  "detail":"VideoSubFinder + PaddleOCR tiếng Việt. Cài riêng Python 3.12, tải mã/model lần đầu; không cần Gemini khi quét. Tesseract: "+("có trong PATH" if local["tesseract"] else "chưa có"),
                  "can_install":True,"can_update":True,"bulk_install":False})
    missing_count = sum(1 for x in items if x.get("bulk_install", True) and x["can_install"] and not x["installed"])
    return {"items": items, "missing_count": missing_count}


@app.get("/api/system/deps")
def get_system_deps():
    return _inspect_system_deps()


def _windows_install_supported():
    return os.name == "nt"


@app.post("/api/system/install")
async def start_system_install(req: Request):
    body = await req.json()
    target = str((body or {}).get("target") or "missing").strip()
    operation = str((body or {}).get("operation") or "install")
    if operation not in ("install", "update") or target not in ("missing", "all", "core", "ffmpeg", "vieneu", "piper", "omnivoice", "vibevoice", "voicebox", "vse"):
        raise HTTPException(400, "Mục cài đặt không hợp lệ.")
    if target in ("omnivoice", "vibevoice", "voicebox", "vse") and not _windows_install_supported():
        raise HTTPException(400, "Trình cài đặt môi trường riêng này dành cho Windows.")
    if target == "omnivoice" and Path(sys.prefix).resolve() == (BASE / ".venv_omnivoice").resolve():
        raise HTTPException(409, "Hãy mở Studio thường (CHAY_STUDIO.bat) để cập nhật môi trường clone không đang sử dụng.")
    jid = uuid4().hex
    with mutex, _install_lock:
        if any(not job["done"] for job in jobs.values()):
            raise HTTPException(409, "Hãy dừng hoặc chờ phim đang xử lý hoàn tất trước khi cài thư viện.")
        if any(not job["done"] for job in _install_jobs.values()):
            raise HTTPException(409, "Đang cài một gói. Đợi tác vụ hoàn tất trước khi cài tiếp.")
        for k in list(_install_jobs):
            if len(_install_jobs) > 20 and _install_jobs[k]["done"]:
                del _install_jobs[k]
        job = _install_jobs[jid] = {
            "id": jid,
            "target": target,
            "done": False,
            "ok": None,
            "logs": [],
            "message": "Đang chuẩn bị...",
        }

    def append_log(msg: str):
        job["logs"].append(msg)
        if len(job["logs"]) > 300:
            del job["logs"][: len(job["logs"]) - 300]

    def run_pip(args: list[str], label: str) -> bool:
        return run_command([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *args], label)

    def run_command(cmd, label):
        append_log(f"==> {label}...")
        job["message"] = label
        proc = subprocess.Popen(
            cmd,
            cwd=BASE,
            env={**os.environ,"HF_HUB_OFFLINE":"0","TRANSFORMERS_OFFLINE":"0"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            sline = line.rstrip()
            if sline:
                append_log(sline)
        rc = proc.wait()
        if rc != 0:
            append_log(f"[LỖI] {label} thất bại (mã {rc}).")
            return False
        append_log(f"[OK] {label} hoàn tất.")
        return True

    def worker():
        try:
            deps = _inspect_system_deps()
            missing_ids = [x["id"] for x in deps["items"] if x.get("bulk_install", True) and x["can_install"] and not x["installed"]]
            targets = (
                list(missing_ids)
                if target == "missing"
                else (["core", "ffmpeg", "vieneu", "piper"] if target == "all" else [target])
            )
            if not targets:
                append_log("Tất cả thành phần cần thiết đã được cài đặt đầy đủ.")
                job.update(done=True, ok=True, message="Đã cài đủ toàn bộ thành phần.")
                return
            ok_all = True
            for t in targets:
                if t == "core":
                    ok_all &= run_pip(
                        ["--upgrade", "-r", str(BASE / "requirements.txt")], "Cài đặt / Cập nhật gói nền tảng"
                    )
                elif t == "ffmpeg":
                    ok_all &= run_pip(
                        ["--upgrade", "--only-binary=:all:", "ffmpeg-binaries==1.1.0"], "Cài đặt FFmpeg & FFprobe"
                    )
                elif t == "vieneu":
                    ok_all &= run_pip(
                        ["--force-reinstall", "--no-deps", str(BASE / "vendor" / "vieneu-3.3.0-py3-none-any.whl")],
                        "Cài lại bản VieNeu kèm Studio",
                    ) and run_pip(["-r", str(BASE / "requirements.txt")], "Kiểm tra thư viện của VieNeu")
                elif t == "piper":
                    ok_all &= run_pip(["--upgrade", "piper-tts>=1.3,<2"], "Cài đặt / Cập nhật piper-tts")
                    append_log("==> Tải model giọng Việt Piper VAIS...")
                    job["message"] = "Đang tải model Piper VAIS..."
                    try:
                        res = piper_install()
                        append_log(f"[OK] {res.get('message', 'Piper VAIS sẵn sàng.')}")
                    except Exception as exc:
                        ok_all = False
                        append_log(f"[LỖI] Không tải được model Piper VAIS: {exc}")
                elif t == "omnivoice":
                    ok_all &= run_command(["cmd.exe", "/d", "/c", "setup_clone.bat", "auto"], "OmniVoice · môi trường riêng")
                    append_log("Sau khi hoàn tất, chạy CHAY_STUDIO_CLONE.bat để dùng giọng OmniVoice.")
                elif t == "vibevoice":
                    ok_all &= run_command(["cmd.exe", "/d", "/c", "setup_vibevoice.bat", "auto"], "VibeVoice · môi trường riêng")
                    append_log("Cần khởi động API VibeVoice tương thích riêng; chưa kiểm tra tổng hợp giọng.")
                elif t == "vse":
                    ok_all &= run_command([sys.executable, "-u", str(BASE / "setup_subtitles732.py")], "VSE Offline · Python 3.12 riêng")
                elif t == "voicebox":
                    from voicebox_local import stop as stop_voicebox
                    stop_voicebox()
                    ok_all &= run_command([sys.executable, "-u", str(BASE / "install_voicebox731.py"), "--runtime-only", *(["--update"] if operation == "update" else [])], "Voicebox · bộ chạy offline tương thích")
                    append_log("Chạy setup_voicebox_offline.bat để tải model/import profile nếu chưa có.")
            job["done"] = True
            job["ok"] = bool(ok_all)
            job["message"] = (
                "Cài đặt / cập nhật hoàn tất!" if ok_all else "Một số mục chưa cài xong. Xem log chi tiết."
            )
        except Exception as exc:
            append_log(f"[LỖI] {exc}")
            job.update(done=True, ok=False, message=str(exc))

    threading.Thread(target=worker, daemon=True).start()
    return {"id": jid}


@app.get("/api/system/install/{jid}")
def get_system_install(jid: str):
    if jid not in _install_jobs:
        raise HTTPException(404, "Không thấy tiến trình cài đặt.")
    return _install_jobs[jid]


@app.get("/api/logs")
def get_logs(limit: int = 200):
    return {"logs": recent_logs(min(400, max(10, limit)))}


@app.post("/api/cancel/{jid}")
def cancel(jid: str):
    if jid in jobs:
        jobs[jid]["stop"].set()
    return {"message": "Đã yêu cầu dừng. Chờ bước đang chạy kết thúc."}


def launch():
    from cpu738 import setup
    setup()
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True")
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
    print("Review Studio 7.74 R9.1 ·", url)
    import asr773
    asr773.choose_device()
    asr773.log(asr773.status())
    print("Program directory:", BASE)
    print("Review · Gemini tối đa 3.6 · bước 1B theo thiết lập của lô")
    if not a.no_browser:
        threading.Timer(1.3, lambda: webbrowser.open(url)).start()
    if os.name == "nt":
        try:
            from asyncio.proactor_events import _ProactorBasePipeTransport

            _orig_lost = _ProactorBasePipeTransport._call_connection_lost

            def _quiet_lost(self, exc):
                try:
                    _orig_lost(self, exc)
                except ConnectionResetError:
                    pass

            _ProactorBasePipeTransport._call_connection_lost = _quiet_lost
        except Exception:
            pass
    uvicorn.run(app, host=address, port=port, log_level="warning", access_log=False)


from workbench_jobs739 import register as _register_workbench_jobs
from workflows739 import register as _register_workflows
from subtitle_workbench739 import register as _register_subtitle_workbench
_register_workbench_jobs(app, sys.modules[__name__])
_register_workflows(app, sys.modules[__name__])
_register_subtitle_workbench(app, sys.modules[__name__])
from batch741 import register as _register_batches
_register_batches(app, sys.modules[__name__])

if __name__ == "__main__":
    launch()
