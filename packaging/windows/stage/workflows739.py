"""Mode-specific workspaces for the mobile/desktop interface.

No API key is persisted here. Model inference remains on the PC CPU; Android is
a LAN client of the same project store, not a separate inference installation.
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import time
from uuid import uuid4

from fastapi import HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from config import check_cancelled

LANGUAGES = {"auto", "vi", "en", "ja", "zh", "ko", "fr", "de", "es", "ru", "it", "pt", "th", "id"}
EXTRA_SETTINGS = {"source_language", "target_language", "translation_model", "translation_engine",
                  "glossary", "narration_mix", "workbench_script", "workflow", "season", "episode"}
PRIVATE = {"writer_key", "voice_key", "api_key", "cit_api_key", "gemini_api_key",
           "openai_tts_key", "elevenlabs_api_key", "ref", "consent", "reference_text"}
WORKFLOWS = [
    {"id": "review", "title": "Review phim", "description": "Kịch bản · chọn cảnh · dựng review",
     "actions": ["script", "voice", "export", "auto"],
     "defaults": {"edit_profile": "lucia_story_v1", "review_policy": "automatic", "review_policy_version": 29,
                  "genre": "anime_recap", "vision": True, "language": "vi", "duration": 0,
                  "resize": 1080, "fps": 30, "ratio": "16:9", "burn": False}},
    {"id": "narration", "title": "Thuyết minh", "description": "Lời đọc · giọng · SRT · ghép phim",
     "actions": ["narration", "narration_srt", "narration_video"],
     "defaults": {"language": "vi", "pause": 200, "speed": 1.0, "narration_mix": 0,
                  "duration": 0, "edit_profile": "legacy"}},
    {"id": "vietsub", "title": "Vietsub", "description": "Lời gốc · bản dịch · đối chiếu",
     "actions": ["extract", "translate", "export_subtitles", "render_subtitles"],
     "defaults": {"source_language": "auto", "target_language": "vi", "dialogue_lang": "auto",
                  "subtitle_mode": "auto", "subtitle_quality": "accurate", "subtitle_ocr": "auto",
                  "subtitle_screen_lang": "vi", "subtitle_region": "bottom", "subtitle_audio_track": 0,
                  "translation_engine": "m2m100", "translation_model": "qwen2.5vl:3b", "whisper": "large-v3-turbo"}},
    {"id": "series", "title": "Phim bộ", "description": "Thiết lập chung · mùa · từng tập",
     "actions": ["script", "auto", "extract"],
     "defaults": {"season": "SS1", "series_mode": "independent", "series_order": "name",
                  "edit_profile": "lucia_story_v1", "review_policy": "automatic", "review_policy_version": 29,
                  "genre": "anime_recap", "vision": True, "language": "vi", "worker_count": 2}},
    {"id": "transcribe", "title": "Giọng → SRT", "description": "Chép lời từ audio hoặc video",
     "actions": ["extract", "export_subtitles"],
     "defaults": {"source_language": "vi", "target_language": "vi", "dialogue_lang": "vi",
                  "subtitle_mode": "speech", "subtitle_quality": "accurate", "subtitle_audio_track": 0,
                  "whisper": "large-v3-turbo"}},
]


def workflow(value):
    value = str(value or "review")
    if value not in {r["id"] for r in WORKFLOWS}:
        raise ValueError("Loại dự án không hợp lệ.")
    return value


def clean_settings(host, raw):
    if not isinstance(raw, dict):
        raise ValueError("Thiết lập phải là một đối tượng.")
    allowed = (host.PUBLIC_SETTINGS | EXTRA_SETTINGS) - PRIVATE
    result = {}
    for k, v in raw.items():
        if k not in allowed or not isinstance(v, (str, bool, int, float, list)):
            continue
        if isinstance(v, str) and len(v) > (200_000 if k == "workbench_script" else 30000):
            raise ValueError("Nội dung thiết lập quá dài.")
        # Reject NaN, objects hidden inside lists, and oversized input.
        if isinstance(v, list) and (len(v) > 100 or any(not isinstance(x, (str, int, float, bool)) for x in v)):
            raise ValueError("Danh sách thiết lập không hợp lệ.")
        try:
            json.dumps(v, allow_nan=False)
        except (ValueError, TypeError):
            raise ValueError("Thiết lập có giá trị số không hợp lệ.") from None
        result[k] = v
    for k in ("source_language", "target_language", "dialogue_lang", "language"):
        if k in result and (not isinstance(result[k], str) or result[k] not in LANGUAGES):
            raise ValueError("Ngôn ngữ chưa được hỗ trợ.")
    if result.get("target_language") == "auto":
        raise ValueError("Chọn ngôn ngữ đích cụ thể.")
    if "narration_mix" in result:
        mix = float(result["narration_mix"])
        if not math.isfinite(mix) or not 0 <= mix <= 1:
            raise ValueError("Âm lượng phim gốc phải từ 0 đến 1.")
        result["narration_mix"] = mix
    for key in ("subtitle_audio_track", "audio_track"):
        if key in result:
            value = result[key]
            if isinstance(value, bool) or not str(value).isdigit() or not 0 <= int(value) <= 31:
                raise ValueError("Chọn rãnh âm thanh từ 0 đến 31; 0 là rãnh đầu tiên.")
            result[key] = int(value)
    result["offline_pipeline"] = True
    return result


def default_settings(host, mode):
    row = next(x for x in WORKFLOWS if x["id"] == workflow(mode))
    return {**host.defaults(), **row["defaults"], "offline_pipeline": True}


def _find_spec(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ValueError, ImportError):
        return False


def capabilities(host):
    from subtitle732 import local_status
    from cpu738 import info
    models = []
    hub = Path(os.environ.get("HF_HUB_CACHE", Path(os.environ.get("HF_HOME", Path.home()/".cache/huggingface"))/"hub"))
    for name in ("tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"):
        ids = [f"models--Systran--faster-whisper-{name}", f"models--mobiuslabsgmbh--faster-whisper-{name}"]
        present = any(any((hub / repo / "snapshots").glob("*/model.bin")) for repo in ids)
        models.append({"id": name, "cached": present})
    from offline736 import LOCAL_VOICES
    from studio_models import VOICES
    voices = []
    engines = {"vieneu_tts": "vieneu", "vieneu_clone": "vieneu", "piper_tts": "piper", "local": "omnivoice"}
    for k in LOCAL_VOICES:
        if k not in VOICES:
            continue
        voices.append({"id": k, "title": VOICES[k][0], "installed": _find_spec(engines[k]) if k in engines else False,
                       "model_check": "Cần thử giọng để xác nhận model"})
    try:
        from translation739 import status
        translation = status()
    except ImportError:
        translation = {"installed": False, "model_ready": False}
    return {"ffmpeg": bool(shutil.which("ffmpeg")), "ffprobe": bool(shutil.which("ffprobe")),
            "asr": {"installed": _find_spec("faster_whisper"), "models": models}, "ocr": local_status(),
            "voices": voices, "cpu": info(), "translation": translation,
            "external_editors": [{"id": "pyvideotrans", "url": "https://github.com/jianchang512/pyvideotrans", "integration": "srt_interchange"},
                                 {"id": "subvid", "url": "https://github.com/midudev/subvid.app", "integration": "reference_only"}]}


def save_workspace(host, p, mode, raw, script=None, season=None, episode=None):
    mode = workflow(mode)
    clean = clean_settings(host, raw)
    with host.mutex:
        if p.name in host.locked:
            raise HTTPException(409, "Dự án đang chạy. Đợi hoàn tất hoặc dừng trước khi lưu.")
        d = host.state(p)
        spaces = dict(d.get("workspaces739") or {})
        old_mode = d.get("workflow", "review")
        # Classic and the processing pipeline can update the active settings.
        # Refresh that workspace before switching so its latest choices survive.
        if d.get("settings"):
            active = dict(spaces.get(old_mode) or {})
            active.update(settings=clean_settings(host, d["settings"]),
                          script=d.get("workbench_script", active.get("script", "")))
            spaces[old_mode] = active
        entry = dict(spaces.get(mode) or {})
        opts = {**default_settings(host, mode), **entry.get("settings", {}), **clean}
        # defaults includes UI metadata; only save the explicit public settings.
        opts = clean_settings(host, opts)
        entry["settings"] = opts
        if script is not None:
            if not isinstance(script, str) or len(script) > 200_000:
                raise ValueError("Lời thuyết minh không hợp lệ hoặc quá dài.")
            entry["script"] = script
        elif "workbench_script" in opts:
            entry["script"] = opts["workbench_script"]
        spaces[mode] = entry
        fields = dict(workflow=mode, workspaces739=spaces, settings=opts,
                      workbench_script=entry.get("script", ""))
        if season is not None:
            fields["season"] = str(season).strip()[:80]
        if episode is not None:
            if isinstance(episode, bool) or not str(episode).isdigit() or not 1 <= int(episode) <= 9999:
                raise ValueError("Số tập phải từ 1 đến 9999.")
            fields["episode"] = int(episode)
        title = str(opts.get("title") or "").strip()[:100]
        if title:
            fields["name"] = title
        return host.update(p, **fields)


def extract(host, p, s, cb, stop):
    import studio_quota as quota
    from subtitle_workbench739 import adopt_path
    d = host.state(p)
    s = dict(s, writer="manual", offline_pipeline=True, music="")
    if s.get("ratio") in ("source","auto","",None):s["ratio"]="16:9"
    if s.get("subtitle_ocr") in ("auto",None):s.update(subtitle_ocr="smart",_prefer_screen742=True)
    if s.get("subtitle_screen_lang")=="zh-tw":s["subtitle_screen_lang"]="zh"
    if d.get("media_kind") == "audio" or d.get("workflow") == "transcribe":
        s["subtitle_mode"] = "speech"
    s["dialogue_lang"] = s.get("source_language", s.get("dialogue_lang", "auto"))
    s["subtitle_embedded_lang"] = "auto" if s.get("_prefer_screen742") else s["dialogue_lang"]
    s["audio_track"] = int(s.get("subtitle_audio_track", s.get("audio_track", 0)))
    # Runtime identity ensures faster-whisper cannot initiate a model download.
    with quota.session(s, p, stop, lambda message: cb(.05, message)):
        res = host.single(p, s, "extract_srt", lambda x, m: cb(x*.92, m), stop)
    check_cancelled(stop)
    primary = p / res["srt"]
    report = (host.read(p / "subtitle_report732.json", {}) or {}) if res.get("report") else {}
    if report:
        from subtitle732 import fingerprint
        if report.get("source") != fingerprint(p / d["original"]):
            report = {}
    primary_kind = report.get("primary", "existing")
    if primary_kind == "screen":
        language = s.get("subtitle_screen_lang", "vi")
    elif primary_kind == "embedded":
        language = report.get("tracks", {}).get("embedded", {}).get("language") or s["subtitle_embedded_lang"]
        if language not in LANGUAGES:
            language = "auto"
    else:
        language = s["dialogue_lang"]
    if language == "auto" and primary_kind == "speech":
        speech_info = report.get("tracks", {}).get("speech", {})
        detected = speech_info.get("language") or speech_info.get("asr_quality", {}).get("language")
        if detected in LANGUAGES:
            language = detected
    workspace = adopt_path(host, p, primary, source_language=language,
                           target_language=s.get("target_language", "vi"), track="source",
                           complete=not res.get("partial", False),
                           provenance={"engine": primary_kind, "quality": s.get("subtitle_quality"),
                                       "asr": report.get("tracks", {}).get("speech", {}).get("asr_quality", {}),
                                       "approximate_screen_timing": report.get("approximate_screen_timing", False)})
    files = host.saved(p, [primary, p / "loi_phu_de.txt"])
    host.update(p, workbench_files=files)
    return {**res, "files": files, "subtitles": workspace, "message": "Đã lấy lời nguồn. Mở Biên tập để kiểm tra."}


def register(app, host):
    # Legacy processing writes public settings too; retain the active workspace's
    # language/glossary fields when an existing review or series job completes.
    host.PUBLIC_SETTINGS.update(EXTRA_SETTINGS)
    @app.get("/classic")
    def classic():
        return FileResponse(host.BASE / "web/index.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/workflows")
    def list_workflows():
        return {"version": "7.44", "workflows": WORKFLOWS, "defaults": host.defaults(), "capabilities": capabilities(host)}

    @app.post("/api/project/{pid}/workflow")
    def save_mode(pid: str, body: dict):
        p = host.folder(pid)
        d = save_workspace(host, p, body.get("workflow", host.state(p).get("workflow", "review")),
                           body.get("settings", {}), body.get("script"), body.get("season"), body.get("episode"))
        return {"message": "Đã lưu thiết lập dự án.", "project": host.project(p)}

    @app.post("/api/workbench/{pid}/clean740")
    def filtered_subs(pid:str, body:dict):
        from subtitle_workbench739 import Workbench,subtitle_text,_atomic_text
        from cleanup740 import analyze
        settings=clean_settings(host,body)
        wb=Workbench(host)
        with wb.edit(pid) as p:
            doc=wb.load(p)
            if doc.get('stale_source') or not doc.get('cues'):raise ValueError("Nhập hoặc lấy lại SRT của phim hiện tại.")
            cleaned,audit=analyze(doc['cues'],host.state(p)['seconds'],settings)
            if not cleaned:raise ValueError("Không còn lời sau khi lọc. Hãy giảm số câu cắt.")
            path=p/'Xem_truoc_SRT.srt'
            _atomic_text(path,subtitle_text({'cues':cleaned}))
            qa=p/'Xem_truoc_SRT.txt'
            _atomic_text(qa,json.dumps(audit,ensure_ascii=False,indent=2))
            return dict(kept=len(cleaned),warnings=len(audit["warnings"]),files=host.saved(p,[path,qa]))

    @app.post("/api/workbench/{pid}/publish740")
    def publish_compilation(pid: str, body: dict):
        from subtitle_workbench739 import Workbench
        from publish740 import rebuild
        with Workbench(host).edit(pid) as p:
            return rebuild(host,p,clean_settings(host,body))

    @app.post("/api/workbench/series/setup")
    def save_series(body: dict):
        ids = body.get("ids", [])
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 20
                or any(not isinstance(pid, str) for pid in ids) or len(set(ids)) != len(ids)):
            raise ValueError("Chọn từ 1 đến 20 tập khác nhau.")
        settings = clean_settings(host, body.get("settings", {}))
        settings.pop("title", None)
        with host.mutex:
            paths = [host.folder(pid) for pid in ids]
            if any(pid in host.locked for pid in ids):
                raise HTTPException(409, "Có tập đang chạy; chưa lưu thiết lập chung.")
            # Validate before the first write, then rollback if persistence fails.
            backup = [(p, (p/"state.json").read_bytes()) for p in paths]
            group = host.state(paths[0]).get("series_group739")
            if not isinstance(group, str) or not re.fullmatch(r"[a-f0-9]{32}", group):
                group = uuid4().hex
            try:
                for position, p in enumerate(paths, 1):
                    local=settings.copy()
                    if settings.get("head_owner740")!=p.name:
                        local.update(head740=host.state(p).get("settings",{}).get("head740",0),head_owner740=p.name)
                    save_workspace(host, p, "series", local, season=body.get("season", "SS1"), episode=position)
                    host.update(p, series_group739=group)
            except Exception:
                for p, old in backup:
                    (p/"state.json").write_bytes(old)
                raise
        return {"message": f"Đã lưu thiết lập chung cho {len(ids)} tập.", "projects": [host.project(p) for p in paths]}

    @app.post("/api/workbench/media")
    def upload_media(file: UploadFile = File(...), workflow: str = "review"):
        mode = globals()["workflow"](workflow)
        ext = Path(file.filename or "").suffix.lower()
        video_ext = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
        if ext in video_ext:
            item = host.video(file)
            p = host.folder(item["id"])
            host.update(p, media_kind="video")
            save_workspace(host, p, mode, {})
            return host.project(p)
        if ext not in {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac"} or mode != "transcribe":
            raise ValueError("Chọn video. Tệp audio dùng trong Giọng → SRT.")
        host.storage()
        p = host.ROOT / uuid4().hex
        p.mkdir()
        try:
            name = re.sub(r'[\x00-\x1f\\/:*?"<>|#%]', "_", Path(file.filename).stem).strip(". ")[:92] or "Ban_thu"
            src = p / ("Audio_" + name + ext)
            host.copy_file(file, src)
            from media733 import inspect_media
            info = inspect_media(src)
            seconds = float(info.get("duration") or 0)
            if not info.get("audio") or not math.isfinite(seconds) or seconds <= 0:
                raise ValueError("Tệp không có âm thanh hợp lệ.")
            host.write_json(p / "state.json", dict(id=p.name, name=name, original=src.name, seconds=seconds,
                            target=seconds, source=host.out(p, src), size="Audio", updated=time.time(), files=[],
                            stage="Đã nhập", subs="", draft=[], settings={}, media_kind="audio", workflow=mode))
            save_workspace(host, p, mode, {})
            return host.project(p)
        except Exception:
            shutil.rmtree(p, ignore_errors=True)
            raise

    @app.post("/api/workbench/{pid}/run")
    def run(pid: str, body: dict):
        from workbench_jobs739 import submit
        p = host.folder(pid)
        d = host.state(p)
        action = body.get("action")
        if action not in {"extract", "narration", "narration_srt", "narration_video"}:
            raise ValueError("Tác vụ không hợp lệ.")
        mode = d.get("workflow", "review")
        raw = body.get("settings", {})
        if not isinstance(raw, dict):
            raise ValueError("Thiết lập không hợp lệ.")
        s = {**default_settings(host, mode), **d.get("settings", {}), **clean_settings(host, raw)}
        # A reference upload token is session input, not a persistent credential.
        for k in ("ref", "consent", "reference_text"):
            if k in raw:
                s[k] = raw[k]
        script = body.get("script", d.get("workbench_script", s.get("workbench_script", "")))
        if not isinstance(script, str):
            raise ValueError("Lời thuyết minh phải là văn bản.")
        if action == "narration_video" and d.get("media_kind") == "audio":
            raise ValueError("Ghép thuyết minh cần video có hình.")
        if action == "narration":
            from narration739 import sentences
            sentences(script)
        if action == "extract":
            fn = lambda cb, stop: extract(host, p, s, cb, stop)
        else:
            from narration739 import generate, export_srt, render_video
            operation = {"narration": generate, "narration_srt": export_srt, "narration_video": render_video}[action]
            fn = lambda cb, stop: operation(host, p, s, script, cb, stop)
        with host.mutex:
            save_workspace(host, p, mode, s, script)
            return submit(host, pid, action, fn)
