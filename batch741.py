"""Durable, stage-major workflow. Cache and edits are isolated per batch and source."""

from __future__ import annotations
import json, hashlib, re, threading, time, math, os, copy, csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from uuid import uuid4
from fastapi import HTTPException, UploadFile, File, Request
from fastapi.responses import FileResponse
from config import check_cancelled, RenderCancelledError
from subtitle_workbench739 import (
    Workbench,
    parse_subtitles,
    decode_text,
    subtitle_text,
    translate_ollama,
    validate_translations,
)
from subtitle732 import fingerprint, atomic_json
from cleanup740 import line, overlap
import audit741 as audit
import review744, providers742, shotcraft744
import studio_quota as quota
from season_review730 import event_key, write_selected
from source_context import references

STAGES = [
    "Nhận video",
    "Lấy phụ đề tiếng Việt",
    "Kiểm tra đầu và đuôi",
    "Phân tích cảnh",
    "Viết lời hoặc dịch",
    "Tạo giọng",
    "Đồng bộ timeline",
    "Kiểm tra trước xuất",
    "Xuất thành phẩm",
]
DEFAULT = dict(
    mode="review",
    review_profile="",
    shotcraft744="off",
    combined=False,
    workers=2,
    source_language="auto",
    subtitle_mode="auto",
    subtitle_audio_track=0,
    subtitle_quality="balanced",
    subtitle_ocr="smart",
    cloud_sub=False,
    gemini_model="",
    original_title="",
    year="",
    country="",
    sources="",
    genre_text="",
    look="neutral",
    framing="fit",
    rewrite="none",
    permission=False,
    subtitle_screen_lang="auto",
    subtitle_region="bottom",
    whisper="large-v3-turbo",
    music=True,
    genre="anime_recap",
    duration=0.0,
    target_seconds=0.0,
    duration_mode="auto_content",
    detail_level="balanced",
    gemini_billing_mode="free",
    gemini_free_confirmed764=False,
    gemini_paid_confirmed764=False,
    allow_ollama_fallback764=False,
    gemini_vision_mode="smart",
    focus="",
    characters="",
    story_context="",
    fast740=True,
    local_vision_policy="dialogue",
    model="qwen2.5vl:3b",
    writer="gemini",
    engine743="acs",
    perspective743="omniscient",
    focus743="",
    pace743="brisk",
    draft743=True,
    local743=True,
    rescue743=True,
    translation="gemini",
    speed=1.0,
    pause=180,
    voice_provider="piper_tts",
    voice_model="VieNeu-TTS v3 Turbo",
    voice="",
    ref="",
    reference_text="",
    consent=False,
    cit_threads=0,
    original=0,
    voice_gain=100,
    resize=720,
    transition="cut",
    gpu=False,
    format="both",
    fontsize=40,
    color="#ffffff",
    outline=2,
    margin=46,
    burn_sub=True,
    normalize_loudness=False,
    qc_auto_srt=True,
    qc_auto_blur=False,
    qc_use_qwen_vl=False,
    qc_strict_block=False,
    background=True,
    mask=False,
    title="",
    glossary="",
    ratio="source",
)
RAW_FIELDS = "source_language subtitle_mode subtitle_quality subtitle_screen_lang subtitle_region subtitle_audio_track whisper subtitle_ocr"
GROUPS = {
    1: RAW_FIELDS + " gemini_model gemini_billing_mode gemini_free_confirmed764 gemini_paid_confirmed764 allow_ollama_fallback764 rescue743 translation glossary cloud_sub model title characters",
    2: "music subtitle_audio_track",
    3: "genre fast740 local_vision_policy model characters",
    4: "gemini_model gemini_billing_mode gemini_free_confirmed764 gemini_paid_confirmed764 allow_ollama_fallback764 gemini_vision_mode review_profile duration_mode detail_level engine743 perspective743 focus743 pace743 draft743 local743 cloud_sub model writer translation glossary characters story_context focus duration target_seconds rewrite permission title",
    5: "voice_provider voice_model voice ref reference_text consent cit_threads speed pause",
    6: "transition characters",
    7: "shotcraft744 review_profile target_seconds title combined genre format fontsize color outline margin burn_sub background mask permission framing look ratio transition original_title year country genre_text sources story_context",
    8: "shotcraft744 review_profile target_seconds resize original voice_gain gpu format ratio subtitle_audio_track look framing normalize_loudness qc_auto_srt qc_auto_blur qc_use_qwen_vl qc_strict_block",
}
ENUM = {
    "shotcraft744": ["off", "fast", "deep"],
    "mode": ["review", "narration", "vietsub"],
    "review_profile": ["", "classic", "anime_tiktok", "anime_youtube_full"],
    "duration_mode": ["auto_content", "manual"],
    "detail_level": ["concise", "balanced", "detailed"],
    "gemini_billing_mode": ["free", "paid"],
    "gemini_vision_mode": ["smart", "deep", "saver"],
    "source_language": ["auto", "vi", "ja", "zh", "en", "ko"],
    "subtitle_mode": ["speech", "screen", "auto", "both"],
    "subtitle_screen_lang": ["auto", "vi", "ja", "en", "ko", "zh"],
    "subtitle_quality": ["balanced", "accurate", "fast"],
    "subtitle_region": ["bottom", "full"],
    "local_vision_policy": ["dialogue", "auto", "full"],
    "translation": ["auto", "gemini", "ollama", "m2m100", "original"],
    "subtitle_ocr": ["smart", "raster", "paddle", "tesseract", "vse"],
    "look": ["neutral", "warm", "cool", "noir"],
    "framing": ["fit", "fill_blur", "close", "left", "right", "push"],
    "rewrite": ["auto", "none", "ollama", "gemini"],
    "whisper": ["tiny", "base", "small", "medium", "large-v3-turbo"],
    "writer": ["auto", "ollama", "gemini", "extract"],
    "engine743": ["acs", "mn", "mix", "classic"],
    "perspective743": ["omniscient", "detective", "character"],
    "pace743": ["brisk", "measured", "languid"],
    "voice_provider": ["piper_tts", "vieneu_tts", "vieneu_clone", "voicebox_tts"],
    "format": ["video", "srt", "both", "copy"],
    "transition": ["cut", "fade"],
    "ratio": ["source", "16:9", "9:16", "1:1"],
    "resize": [360, 540, 720, 1080],
}
LIMITS = dict(
    workers=(1, 3),
    subtitle_audio_track=(0, 20),
    duration=(0, 600),
    target_seconds=(0, 36000),
    speed=(0.7, 1.3),
    pause=(0, 1000),
    original=(0, 100),
    voice_gain=(0, 180),
    fontsize=(18, 82),
    outline=(0, 7),
    margin=(8, 290),
    cit_threads=(0, 32),
)
LIVE = {}
GUARD = threading.RLock()
_FRESH_STAT_CACHE = {}


def digest(*parts):
    return hashlib.sha256(
        json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()
    ).hexdigest()[:26]


def settings(raw):
    cfg = {}
    for key, default in DEFAULT.items():
        v = raw.get(key, default)
        if isinstance(default, bool):
            v = v is True
        elif isinstance(default, str):
            v = str(v).strip()[
                : (6000 if key in ("characters", "story_context", "glossary", "sources", "reference_text") else 150)
            ]
        else:
            if v is None or (isinstance(v, str) and not v.strip()):
                v = default
            else:
                try:
                    v = int(round(float(v))) if isinstance(default, int) else float(v)
                except (TypeError, ValueError):
                    raise ValueError(f"Giá trị số không hợp lệ · {key}")
        if key in ENUM and v not in ENUM[key]:
            raise ValueError("Thiết lập không hợp lệ · " + key)
        if key in LIMITS and not LIMITS[key][0] <= v <= LIMITS[key][1]:
            raise ValueError("Giá trị ngoài phạm vi · " + key)
        cfg[key] = v
    from model_access import GEMINI_DUAL, GEMINI_PAID

    if cfg["gemini_model"] and cfg["gemini_model"] != "auto" and cfg["gemini_model"] not in (GEMINI_DUAL | GEMINI_PAID if cfg["gemini_billing_mode"] == "paid" else GEMINI_DUAL):
        raise ValueError("Mô hình Gemini chưa được hỗ trợ.")
    if cfg["mode"] == "vietsub":
        cfg["rewrite"] = "none"
    if cfg.get("review_profile") == "anime_youtube_full":
        cfg["draft743"] = False
        if cfg.get("writer") == "extract" or cfg.get("engine743") == "classic":
            raise ValueError(
                "BYPASS_FORBIDDEN: Không được chọn writer='extract' hoặc engine743='classic' "
                "cho chế độ anime_youtube_full."
            )
        if cfg["target_seconds"] > 0 and cfg["duration"] == 0:
            cfg["duration"] = round(cfg["target_seconds"] / 60.0, 2)
        elif cfg["duration"] > 0 and cfg["target_seconds"] == 0:
            cfg["target_seconds"] = round(cfg["duration"] * 60.0, 1)
    if (
        cfg["mode"] == "review"
        and cfg["engine743"] in ("mn", "mix")
        and cfg["perspective743"] == "character"
        and not cfg["focus743"]
    ):
        raise ValueError("Nhập tên nhân vật trọng tâm cho góc kể theo nhân vật.")
    if not re.fullmatch("#[a-fA-F0-9]{6}", cfg["color"]):
        raise ValueError("Mã màu không hợp lệ.")
    if not re.fullmatch(r"[\w./:-]{1,90}", cfg["model"]):
        raise ValueError("Tên mô hình không hợp lệ.")
    return cfg


def ui():
    import studio_server

    return studio_server


def location(bid):
    if not re.fullmatch("[0-9a-f]{32}", bid):
        raise ValueError("Mã lô không hợp lệ.")
    return ui().ROOT / "_batches741" / bid


def load(bid):
    if bid in LIVE:
        return LIVE[bid][0]
    b = ui().read(location(bid) / "batch.json")
    if not b:
        raise ValueError("Không tìm thấy lô.")
    from model_access import GEMINI_DUAL, GEMINI_PAID
    gm = (b.get("opts") or {}).get("gemini_model", "")
    if gm and gm != "auto" and gm not in (GEMINI_DUAL | GEMINI_PAID if (b.get("opts") or {}).get("gemini_billing_mode") == "paid" else GEMINI_DUAL):
        b["opts"]["gemini_model"] = ""
        b["notice744"] = f"Đã tự động chuyển mô hình Gemini cũ ({gm}) về mặc định theo .env để mở lại lô."
    old_schema = b.get("schema")
    if old_schema not in (742, 743, 744):
        from movie742 import title_from_filename

        opts = dict(b["opts"], subtitle_ocr="smart", translation="gemini", cloud_sub=False)
        opts["title"] = opts.get("title") or title_from_filename(b["rows"][0]["name"])
        b.update(schema=742, opts=settings(opts))
        invalidate(b, 1)
        b["message"] = "Đã mở lô cũ. Chạy lấy sub tiếng Việt để kiểm tra nguồn đã lưu."
    if b.get("schema") == 742:
        b["opts"] = settings(dict(b["opts"], cloud_sub=False))
        b.update(schema=743, ticket="")
        if b["status"] == "ready":
            b.update(status="paused", message="Đã mở lô cũ. Chạy chuẩn bị lại để kiểm tra trước khi xuất.")
    if b.get("schema") == 743:
        opts = dict(b["opts"])
        if old_schema == 743 and b.get("status") == "ready":
            b.update(
                ticket="",
                status="paused",
                message="Mở từ bản trước · hãy chuẩn bị lại để kiểm tra trước xuất.",
            )
        if old_schema == 743 and b.get("status") not in ("done", "ready"):
            opts.update(shotcraft744="deep")
            if opts.get("translation") == "gemini" and not opts.get("cloud_sub"):
                opts.update(translation="auto", cloud_sub=True)
                b["notice744"] = (
                    "Lô 7.43 đã chuyển sang Auto. Khi chạy tiếp, Studio gửi SRT cần dịch theo từng tập cho Gemini. Bạn có thể tắt ở Dịch & AI."
                )
            if opts.get("mode") == "review" and opts.get("writer") == "gemini" and opts.get("local743"):
                opts["writer"] = "auto"
                if opts.get("rewrite") == "none":
                    opts["rewrite"] = "auto"
        b.update(schema=744, opts=settings(opts))
    if b["running"]:
        b.update(
            running=False,
            message="Lượt trước bị gián đoạn. Chạy tiếp để dùng lại các bước đã xong.",
            status="error",
        )
        for r in b["rows"]:
            if r["status"] == "running":
                r.update(status="error", message="Bị gián đoạn")
    opts_cur = b.get("opts")
    if isinstance(opts_cur, dict):
        for k, v in DEFAULT.items():
            opts_cur.setdefault(k, v)
    return b


def save(b):
    with GUARD:
        b["updated"] = time.time()
        atomic_json(location(b["id"]) / "batch.json", b)


def base(b, p):
    path = p / "_741" / b["id"]
    path.mkdir(parents=True, exist_ok=True)
    return path


def work(b, p, stage):
    return base(b, p) / f"s{stage}.json"


def record(b, p, stage):
    return ui().read(work(b, p, stage), {})


def data(b, p, stage):
    return record(b, p, stage).get("value", {})


def row(b, p):
    return next(r for r in b["rows"] if r["id"] == p.name)


def view(b):
    snap = copy.deepcopy(
        {
            k: v
            for k, v in b.items()
            if k not in ("cast744", "edits", "deps", "generation", "archives744", "recognize744")
        }
    )
    for r in snap["rows"]:
        r["qc744"] = {
            k: x
            for k, x in r.get("qc744", {}).items()
            if (k == "raw" and r.get("raw_count")) or (k != "raw" and int(k) <= r["done"])
        }
        for n, keys in (
            (2, ("suspects", "warnings", "removed")),
            (4, ("writer_info",)),
            (6, ("checks", "length")),
        ):
            if r["done"] < n:
                for k in keys:
                    r.pop(k, None)
        if r["status"] == "error":
            r.setdefault("error_stage", b["stage"])
    snap["has_key744"] = providers742.configured()
    snap["session_key744"] = bool(providers742._SESSION_KEY)
    snap["stages"] = STAGES.copy()
    mode = b["opts"]["mode"]
    if mode != "review":
        snap["stages"][3] = "Kiểm tra vùng giữ"
        snap["stages"][4] = "Biên tập lời Việt"
    if b.get("running") and b.get("stage") == 1:
        snap["stages"][1] = b.get("phase", "Lấy phụ đề tiếng Việt")
    if mode == "vietsub":
        snap["stages"][5] = "Bỏ qua giọng · Vietsub"
    snap["completed"] = sum(r.get("done", 0) >= b["stage"] for r in b["rows"])
    snap["batch_summary"] = dict(
        total=len(b["rows"]),
        completed=snap["completed"],
        errors=sum(1 for r in b["rows"] if r.get("status") == "error"),
        running=sum(1 for r in b["rows"] if r.get("status") == "running"),
        waiting=sum(1 for r in b["rows"] if r.get("status") == "waiting"),
        with_raw=sum(1 for r in b["rows"] if r.get("raw_count", 0) > 0),
        with_vi=sum(1 for r in b["rows"] if r.get("subs", 0) > 0),
        approved_cues=sum(r.get("approved744", 0) for r in b["rows"]),
        total_cues=sum(r.get("subs", 0) for r in b["rows"]),
    )
    return snap


def fresh(b, p):
    d = ui().state(p)
    doc = Workbench(ui()).load(p)
    return digest(
        d["original"],
        fingerprint(p / d["original"]),
        doc["revision"],
        doc["stale_source"],
        doc.get("source_language"),
        doc["cues"],
        fingerprint(p / "input.srt") if (p / "input.srt").is_file() else None,
    )


def invalidate(b, start=1, pid=None):
    b.update(
        status="dirty",
        message="Đã thay đổi. Chạy tiếp để cập nhật phần liên quan.",
        ticket="",
        files=[],
        stage=min(b["stage"], max(0, start - 1)),
    )
    for r in b["rows"]:
        if b["opts"]["combined"]:
            r["files"] = []
        if pid is None or r["id"] == pid:
            r.update(done=min(r["done"], start - 1), status="waiting", message="Cần cập nhật", files=[])
            if start <= 4:
                r.pop("writer_info", None)
            if start <= 1:
                r["subs"] = 0
                r.pop("approved744", None)
                r.pop("qc744", None)
                b.pop("cast744", None)


def guard(b, body):
    if b["running"]:
        raise HTTPException(409, "Lô đang chạy, hãy dừng trước khi sửa.")
    if body.get("rev") != b["rev"]:
        raise HTTPException(409, "Phiên đã thay đổi. Tải lại trang trước khi sửa.")


def update(b, body):
    new = settings({**b["opts"], **body.get("opts", {})})
    if new["mode"] != b["opts"]["mode"]:
        raise ValueError("Tạo lô mới để đổi chế độ.")
    changed = {k for k in new if new[k] != b["opts"].get(k, DEFAULT.get(k))}
    keys = body.get("ids", [r["id"] for r in b["rows"]])
    if not isinstance(keys, list) or not 1 <= len(keys) <= 20 or len(keys) != len(set(keys)):
        raise ValueError("Chọn 1–20 video khác nhau.")
    old = {r["id"]: r for r in b["rows"]}
    rows = []
    for pid in keys:
        p = ui().folder(pid)
        d = ui().state(p)
        if d.get("media_kind") == "audio":
            raise ValueError("Chỉ dùng nguồn video trong lô.")
        item = old.get(pid, dict(id=pid, status="waiting", message="Đã nhận", done=0, subs=0))
        from movie742 import title_from_filename

        item.update(
            inferred_title=title_from_filename(d["original"]),
            name=d["original"],
            seconds=d["seconds"],
            url=ui().out(p, p / d["original"]),
            size=d.get("size", ""),
        )
        rows.append(item)
    if not new["title"] and not old:
        from movie742 import title_from_filename

        new["title"] = title_from_filename(rows[0]["name"])
    if changed:
        b.pop("notice744", None)
    b["opts"] = new
    b["rows"] = rows
    if "shotcraft744" in changed:
        for r in b["rows"]:
            r.pop("qc744", None)
    if list(old) != keys:
        b["edits"].pop("combined", None)
        invalidate(b, 1)
    elif changed - {"workers"}:
        start = min([n for n, ks in GROUPS.items() if changed & set(ks.split())] + [8])
        if changed == {"shotcraft744"}:
            start = 1
        if "combined" in changed:
            start = min(start, 4)
        invalidate(b, start)
    b["rev"] += 1
    save(b)


def create(body):
    b = dict(
        schema=744,
        id=uuid4().hex,
        rev=0,
        running=False,
        stage=0,
        rows=[],
        files=[],
        edits={},
        opts=settings(body.get("opts", {})),
        status="new",
        ticket="",
        timings={},
        message="",
        history=[],
    )
    update(b, body)
    return b


def get_source(b, p, cb, stop, force):
    import workflows739

    opts = dict(b["opts"])
    o = opts.copy()
    o.update(b["edits"].get(p.name, {}).get("source_options", {}))
    opt = settings(o)
    d = ui().state(p)
    wb = Workbench(ui())
    doc = wb.load(p)
    sk = digest(fingerprint(p / d["original"]), [opt[k] for k in RAW_FIELDS.split()])
    if doc.get("provenance", {}).get("engine") == "screen":
        from ocr743 import corrupt

        if corrupt(doc["cues"]) and not any(c.get("reviewed") for c in doc["cues"]):
            force = True
    memo = d.get("acquired741", {})
    valid = not doc["stale_source"] and bool(doc["cues"]) and doc.get("provenance", {}).get("complete", True)
    manual = doc.get("provenance", {}).get("kind") in ("import", "manual", "upload741")
    newer = (p / "input.srt").is_file() and (
        not (p / "subtitles739.json").exists()
        or (p / "input.srt").stat().st_mtime_ns > (p / "subtitles739.json").stat().st_mtime_ns
    )
    if newer and not doc["stale_source"] and opt["subtitle_mode"] == "auto" and not force:
        raw = decode_text((p / "input.srt").read_bytes())
        wb.import_rows(
            p,
            parse_subtitles(raw),
            source_language=opt["source_language"],
            provenance={"kind": "upload741", "complete": True},
        )
        doc = wb.load(p)
        valid = True
        manual = True
    used = bool(
        valid
        and not force
        and (memo.get("sig") == sk or (opt["subtitle_mode"] == "auto" and (manual or not memo)))
    )
    if not used:
        if opt["subtitle_mode"] == "auto" and manual and not force and valid:
            used = True
        else:
            opt.update(
                _prefer_screen742=True,
                ratio="16:9",
                color="custom",
                target_language="vi",
                writer="manual",
                offline_pipeline=True,
                subtitle_ocr=opt["subtitle_ocr"],
                subtitle_force=bool(force or doc["stale_source"]),
            )
            res = workflows739.extract(ui(), p, opt, cb, stop)
            if res.get("partial"):
                raise ValueError(res.get("hint", "Phụ đề chưa đủ. Hãy chạy lại tập này."))
            doc = wb.load(p)
    if doc["stale_source"] or not doc["cues"] or any(not x["source"].strip() for x in doc["cues"]):
        raise ValueError("Thiếu lời nguồn. Nhập SRT đúng tập.")
    from ocr743 import corrupt, recover

    if (
        opt["rescue743"]
        and manual
        and not doc.get("provenance", {}).get("backup743")
        and not any(c.get("reviewed") for c in doc["cues"])
        and corrupt(doc["cues"])
        and audit.looks_vi(doc["cues"])
    ):
        from subtitle_workbench739 import _atomic_text

        fixed, report743 = recover(doc["cues"], True)
        if len(fixed) < max(3, len(doc["cues"]) * 0.10):
            raise ValueError("SRT hỏng quá nặng. Hãy chọn đọc hình hoặc nghe thoại cho tập này.")
        folder = base(b, p)
        folder.mkdir(parents=True, exist_ok=True)
        saved = "OCR_goc_" + digest(doc["cues"])
        _atomic_text(folder / (saved + ".srt"), subtitle_text(doc, track="source"))
        _atomic_text(
            folder / (saved + ".txt"),
            "Những mảnh OCR cần xem lại theo số gốc và thời gian (giây)\n"
            + "\n".join(
                (
                    f"#{x['review']} · {x['start']:.3f} → {x['end']:.3f} · {x['text']}"
                    if "review" in x
                    else f"→ Câu {x['use']} · nguồn {x['inputs']} · {x['text']}"
                )
                for x in report743
            ),
        )
        wb.import_rows(
            p,
            [dict(start=r["start"], end=r["end"], text=r["source"]) for r in fixed],
            source_language="vi",
            provenance=dict(kind="upload741", complete=True, backup743=saved, count743=len(doc["cues"])),
        )
        doc = wb.load(p)
    if not manual or not used:
        ui().update(p, acquired741={"sig": sk})
    lang = doc.get("source_language", "auto")
    if lang == "auto":
        lang = opt["source_language"]
    kind = doc.get("provenance", {}).get("engine", "SRT")
    report = ui().read(p / "subtitle_report732.json", {}) or {}
    fallback = bool(
        kind in ("speech", "embedded")
        and report.get("errors", {}).get("screen")
        and opt["subtitle_mode"] == "auto"
    )
    label = {"speech": "Thoại Whisper", "embedded": "Sub nhúng", "screen": "OCR trên hình"}.get(kind, kind)
    if doc.get("provenance", {}).get("backup743"):
        label += f" · khôi phục từ {doc['provenance'].get('count743')} mảnh OCR · cần đối chiếu"
    if fallback:
        label += " · OCR không đạt, đã dùng " + ("âm thanh" if kind == "speech" else "sub nhúng")
    if lang == "auto" and audit.looks_vi(doc["cues"]):
        lang = "vi"
    return dict(
        cues=sorted(doc["cues"], key=lambda r: r["start"]),
        language=lang,
        origin=label,
        revision=doc["revision"],
        identity=fresh(b, p),
        backup743=doc.get("provenance", {}).get("backup743"),
        reuse=used,
    )


def prepare_options(o):
    if o["writer"] == "auto":
        o = dict(o, writer="gemini" if o.get("cloud_sub") and os.getenv("GEMINI_API_KEY") else "ollama")
    opts = dict(
        o,
        ratio="16:9",
        color="custom",
        writer="ollama" if o["writer"] == "extract" else o["writer"],
        offline_pipeline=True,
        language="vi",
        edit_profile="lucia_story_v1",
        grounded=True,
        vision=True,
        review_policy="manual",
        crop="off",
        skip="off",
        clean740=False,
        local_vision_model=o["model"] if o["writer"] != "gemini" else "qwen2.5vl:3b",
        music="",
        billing_mode="free",
        dialogue_lang=o["source_language"],
    )
    if o["writer"] == "gemini":
        opts.update(
            model="auto",
            free_project_confirmed=ui().preference_confirmation(opts)["confirmed"],
        )
    return opts


def translate(rows, lang, o, p, cb, stop):
    if o["translation"] == "original" or lang == "vi":
        return [line(c) for c in rows]
    if lang == "auto" and o["translation"] != "ollama":
        raise ValueError("Hãy chọn ngôn ngữ nguồn cho tập này rồi chạy tiếp.")
    from subtitle_workbench739 import parse_glossary

    glossary = parse_glossary(o["glossary"])
    cache = p / "_741" / "translation"
    cache.mkdir(exist_ok=True, parents=True)
    keys = [
        digest(
            o.get("_regen744", ""),
            lang,
            "vi",
            o["translation"],
            o["model"],
            glossary,
            line(c),
            c.get("id"),
            c.get("start"),
        )
        for c in rows
    ]
    values = {}
    for c, k in zip(rows, keys):
        if c.get("reviewed") and c.get("text"):
            values[k] = c["text"]
        elif (cache / k).is_file():
            values[k] = (cache / k).read_text(encoding="utf8")
    pending = [(c, k) for c, k in zip(rows, keys) if k not in values]
    for a in range(0, len(pending), 16):
        check_cancelled(stop)
        part = pending[a : a + 16]
        items = [z[0] for z in part]
        if o["translation"] == "m2m100":
            from translation739 import translate_rows

            answer = translate_rows(items, lang, "vi", glossary=glossary, stop=stop, cb=cb)
        else:
            answer = translate_ollama(items, lang, "vi", glossary, o["model"], stop, cb)
        checked = validate_translations(answer, items)
        if o.get("translation") in ("ollama", "m2m100"):
            from viet742 import validate_vi

            validate_vi(items, [checked[c["id"]] for c in items], o.get("_names744", []))
        for c, k in part:
            values[k] = checked[c["id"]]
            from subtitle_workbench739 import _atomic_text

            _atomic_text(cache / k, values[k])
    return [values[k] for k in keys]


def catalog(b, p, clean, o, cb, stop):
    if o["mode"] != "review":
        return dict(events=[], skipped="Giữ trọn diễn biến theo đồng hồ nguồn")
    opts = prepare_options(dict(o, writer="extract") if o["engine743"] != "classic" else o)
    opts.update(
        _source741=[dict(start=r["start"], end=r["end"], text=line(r)) for r in clean["cues"]],
        _zones741=clean["zones"],
    )
    generation = review744.options(b, p, 3)["_regen744"]
    dest = base(b, p) / ("analysis" + generation)
    dest.mkdir(exist_ok=True)
    with quota.session(opts, (dest / "ai" if generation else p / "_ai_cache"), stop, lambda m: cb(0.2, m)):
        cfg = ui().config(p, opts, False)
        cfg.output_dir = dest
        return ui().new_script(p, opts, cfg, cb, stop, "", collect_dir=dest)


def write(b, p, i, plan, prev, cb, stop):
    o = review744.options(b, p, 4)
    source = data(b, p, 1)
    if o["writer"] == "auto":
        o.update(
            writer=(
                "ollama"
                if o["engine743"] == "classic" and (not o["cloud_sub"] or not os.getenv("GEMINI_API_KEY"))
                else "gemini"
            ),
            local743=o.get("allow_ollama_fallback764", False),
        )
    if o["writer"] == "gemini" and not o.get("allow_ollama_fallback764"):
        o["local743"] = False
    if o["mode"] == "review" and o["writer"] == "extract" and o["rewrite"] == "auto":
        o["rewrite"] = "none"
    if o["mode"] == "review" and o["rewrite"] == "auto" and o["writer"] != "extract":
        o["focus"] = (
            o["focus"] + " Kể có nhịp, mở vào vấn đề có thật, giữ động cơ và quyết định, rút hội thoại lặp."
        ).strip()
        o["rewrite"] = "none"
    if source.get("names744"):
        o["characters"] = (
            o["characters"] + "\nTên gọi cần giữ đúng khi có trong nguồn · " + ", ".join(source["names744"])
        ).strip()
    clean = data(b, p, 2)
    if o["mode"] != "review":
        rows = clean["cues"]
        if o["mode"] == "narration":
            # Keep the original picture and ambience of non-verbal areas without reading stage directions.
            from cleanup740 import mark, TAIL, MUSIC, LABEL, CREDIT

            rows = [
                c
                for c in rows
                if not any(rx.fullmatch(mark(line(c))) for rx in (TAIL, MUSIC, LABEL, CREDIT))
                and mark(line(c)).casefold() not in ("thông tin tập sau", "次は")
            ]
            if not rows:
                raise ValueError("Không còn lời để thuyết minh. Kiểm tra lại SRT hoặc nhập lời riêng.")
        words = translate(rows, source["language"], o, p, cb, stop)
        lines = [
            dict(id=c["id"], a=c["start"], b=c["end"], text=t, evidence=line(c)) for t, c in zip(words, rows)
        ]
        if o["mode"] == "narration" and o["rewrite"] != "none":
            from editing742 import rewrite

            lines = rewrite(lines, o, p, prev, stop, cb)
        return dict(lines=lines, cast={}, tail=" ".join(c["text"] for c in lines)[-1100:], choices=[])
    cat = data(b, p, 3)
    events = cat["events"]
    choices = []
    old = b["edits"].get(p.name, {}).get("selection", {})
    selected = []
    for event in events:
        cid = event_key(i + 1, event["clip_index"])
        info = plan["by_id"][cid]
        key = digest(event["source_in"], event["source_out"], references(event))
        keep = old.get(key, info["keep"])
        choices.append(
            dict(
                id=key,
                a=event["source_in"],
                b=event["source_out"],
                keep=keep,
                reason=", ".join(info["why"]) or "Phân bổ theo thời lượng",
                evidence=" · ".join(references(event).values()),
            )
        )
        if keep:
            selected.append(event)
    if not selected:
        raise ValueError("Tập này không có cảnh đã chọn. Xem lại lộ trình hoặc chọn thêm cảnh.")
    opts = prepare_options(o)
    cast = copy.deepcopy(prev.get("cast", {}))
    engine_info = {}
    if o.get("review_profile") == "anime_youtube_full" and (o["writer"] == "extract" or o["engine743"] == "classic"):
        raise ValueError(
            "BYPASS_FORBIDDEN: Không được dùng writer='extract' hoặc engine743='classic' "
            "cho chế độ anime_youtube_full."
        )
    if o["writer"] == "extract":
        words = [next(iter(references(c).values())) for c in selected]
    elif o["engine743"] != "classic":
        import writers743

        ep_sm = (plan.get("story_maps") or {}).get(p.name)
        result = writers743.run(
            o,
            p,
            selected,
            plan["arc"],
            i + 1,
            prev.get("tail", ""),
            i == 0 or not o["combined"],
            i == len(b["rows"]) - 1 or not o["combined"],
            cb,
            stop,
            story_map=ep_sm,
            all_events=events,
            duration_budget=(plan.get("duration_budgets") or {}).get(p.name),
        )
        words = [r["narration_text"] for r in result["rows"]]
        engine_info = result
    else:
        if o["writer"] == "gemini" and not o["cloud_sub"]:
            raise ValueError("Cho phép Gemini trong Thiết lập trước khi viết.")
        with quota.session(opts, p / "_ai_cache", stop, lambda m: cb(0.3, m)):
            cfg = ui().config(p, opts, False)
            args = (
                cfg,
                i + 1,
                selected,
                plan["arc"],
                prev.get("tail", ""),
                i == 0 or not o["combined"],
                i == len(b["rows"]) - 1 or not o["combined"],
                stop,
            )
            segs, _ = write_selected(*args, cast_memory=cast)
            words = [s.narration_text for s in segs]
    kept_choices = [c for c in choices if c["keep"]]
    if len(kept_choices) != len(words):
        raise ValueError(
            f"Lệch số cảnh khi ghép kịch bản (cần {len(kept_choices)} cảnh, nhận {len(words)} câu). "
            "Không tự động ghép bằng zip()."
        )
    lines = [
        dict(id=c["id"], a=c["a"], b=c["b"], text=t, evidence=c["evidence"])
        for c, t in zip(kept_choices, words)
    ]
    row_infos = engine_info.pop("rows", [])
    if row_infos and len(row_infos) == len(lines):
        for item, info in zip(lines, row_infos):
            item.update(citation=info.get("evidence_id"), draft=bool(info.get("local")))
    if o["rewrite"] != "none":
        from editing742 import rewrite

        lines = rewrite(lines, o, p, prev, stop, cb)
    deep_audit = None
    bud = (plan.get("duration_budgets") or {}).get(p.name)
    if o.get("review_profile") == "anime_youtube_full":
        import deep_anime753 as da754
        src_cues = [c.get("text", "") for c in (data(b, p, 1) or {}).get("cues", []) if c.get("text")]
        if not bud:
            raise ValueError("Thiếu kế hoạch thời lượng của Story Map.")
        est_sec = sum(len(str(r["text"]).split()) for r in lines) / (190.0 / 60.0)
        deep_audit = da754.audit_pipeline_gate(
            [r["text"] for r in lines],
            src_cues,
            review_profile=da754.ANIME_YT_PROFILE,
            duration_seconds=est_sec,
            min_seconds=bud["min_seconds"],
            max_seconds=bud["max_seconds"],
            story_map=engine_info.get("story_map"),
            reviewer_result=engine_info.get("reviewer"),
        )
        engine_info["deep_audit"] = deep_audit
    return dict(
        lines=lines,
        cast=cast,
        tail=" ".join(r["text"] for r in lines)[-1100:],
        choices=choices,
        writer_info=engine_info,
        deep_audit=deep_audit,
        duration_budget=bud,
    )


def effective(b, p):
    result = data(b, p, 4)
    if not result:
        return {}
    change = b["edits"].get(p.name, {}).get("lines", {})
    for r in result["lines"]:
        item = change.get(r["id"], {})
        if item.get("basis") == digest(r):
            r.update(
                {
                    k: item[k]
                    for k in ("text", "a", "b", "sub", "offset", "endOffset", "look", "framing")
                    if k in item
                }
            )
    result["tail"] = " ".join(r["text"] for r in result["lines"])[-1100:]
    return result


def voices(b, p, o, cb, stop):
    if o["mode"] == "vietsub":
        return dict(rows=[], skipped="Vietsub không tạo giọng")
    from script_generator import ReviewScript, ScriptSegment
    from tts_omnivoice import synthesize_script_audio

    items = effective(b, p)["lines"]
    opts = dict(prepare_options(o), writer="manual", duration=0)
    sc = ReviewScript(
        ui().state(p)["name"],
        "vi",
        0,
        segments=[
            ScriptSegment(
                i + 1,
                [],
                r["text"],
                max(0.2, len(r["text"].split()) / 3.5),
                pause_ms=o["pause"] if o["mode"] == "review" else 0,
            )
            for i, r in enumerate(items)
        ],
    )
    with quota.session(opts, p / "_ai_cache", stop, lambda m: cb(0.1, m)):
        cfg = ui().config(p, opts, True)
        ui().require_voice(cfg.omnivoice)
        synthesize_script_audio(
            sc,
            cfg.omnivoice,
            base(b, p) / ("voice" + o.get("_regen744", "")),
            lambda i, n, _: cb(i / max(n, 1), f"Tạo giọng {i}/{n}"),
            stop,
            output_name_prefix="v_",
        )
    import soundfile as sf
    from integration764 import VERSION, text_signature
    from subtitle732 import digest as file_sha
    from voice_sync764 import audit_wav

    def measure(segment, line):
        f = Path(segment.audio_path)
        info = sf.info(f)
        duration = info.frames / info.samplerate
        result = dict(wav=str(f.relative_to(p)), time=duration, stamp=fingerprint(f),
                      url=ui().out(p, f), segment_id=line["id"])
        if strict764(b["opts"]):
            check = audit_wav(f, line["text"], duration, o["whisper"], stop)
            result.update(asr=dict(check, version=VERSION, voice_sha256=file_sha(f),
                                   text_hash=text_signature([line["text"]])))
        return result

    rows = []
    for clip, line in zip(sc.segments, items, strict=True):
        current = measure(clip, line)
        if current.get("asr", {}).get("status") == "FAIL":
            from dataclasses import replace
            from uuid import uuid4

            cb(0.98, "Thử tạo lại riêng câu " + str(line["id"]))
            trial_clip = replace(clip, audio_path=None, actual_audio_sec=None, sub_timings=[])
            trial = replace(sc, segments=[trial_clip])
            try:
                with quota.session(opts, p / "_ai_cache", stop, lambda m: cb(.98, m)):
                    synthesize_script_audio(
                        trial, cfg.omnivoice, base(b, p) / "voice_repair" / uuid4().hex, None, stop,
                        output_name_prefix="v_",
                    )
                candidate = measure(trial_clip, line)
                if candidate.get("asr", {}).get("status") == "PASS":
                    current = dict(candidate, repaired764=True)
            except RenderCancelledError:
                raise
            except Exception:
                current["repair_failed764"] = True
        rows.append(current)
    return dict(rows=rows)


def make_plan(b, paths, stop):
    if b["opts"]["mode"] != "review":
        return {}
    from route740 import route

    o = b["opts"]
    cats = [data(b, p, 3) for p in paths]
    import deep_anime753 as da754
    ep_secs = [float(ui().state(p).get("seconds", 0) or 0) for p in paths]
    story_maps = {}
    duration_budgets = {}
    profile = o.get("review_profile") == da754.ANIME_YT_PROFILE
    if profile:
        for i, (ep_p, cat) in enumerate(zip(paths, cats)):
            zones = (data(b, ep_p, 2) or {}).get("zones", [])
            sm = da754.build_story_map(
                cat.get("events", []), source_seconds=ep_secs[i],
                trim_zones=[dict(start=a, end=z) for a, z in zones],
                episode_id=f"ep{i+1:02d}",
            )
            story_maps[ep_p.name] = sm
            duration_budgets[ep_p.name] = da754.episode_duration_plan(
                o, ep_secs[i], sum(z - a for a, z in zones), sm,
            )
        episode_targets = [duration_budgets[p.name]["target_seconds"] for p in paths]
        target = sum(episode_targets)
    else:
        episode_targets = None
        target = da754.resolve_target_seconds(o, episode_durations=ep_secs) if (
            o.get("target_seconds", 0) > 0 or o.get("duration", 0) > 0
        ) else 0
        if target == 0:
            target = sum(max(ui().state(p)["target"], round(ui().state(p)["seconds"] * .45)) for p in paths)
    # Playback edits must not silently change an already selected plot.
    output = route(cats, dict(o, speed=1.0, pause=180, _episode_targets=episode_targets), target, stop)
    for i, cat in enumerate(cats):
        group = [r for r in output["rows"] if r["order"][0] == i + 1]
        if not any(r["keep"] for r in group):
            winner = max(group, key=lambda r: r["score"])
            winner["keep"] = True
            winner["why"].append("Liên kết tập trùng thoại · cần duyệt")
    discarded_by_ep = {}
    if profile:
        by_id_map = {r["id"]: r for r in output["rows"]}
        for i, (ep_p, cat) in enumerate(zip(paths, cats)):
            disc = []
            for ev in cat.get("events", []):
                cid = event_key(i + 1, ev["clip_index"])
                if not by_id_map.get(cid, {}).get("keep"):
                    disc.append(ev)
            discarded_by_ep[ep_p.name] = disc
    return dict(arc=output["arc"], by_id={r["id"]: r for r in output["rows"]}, story_maps=story_maps, duration_budgets=duration_budgets, discarded_events=discarded_by_ep)


def strict764(o):
    from integration764 import strict_run
    return strict_run(o)


def local_gate764(b, p, stage, value):
    """Rebuild the mandatory evidence check from current data, not filenames."""
    from deep_anime753 import evaluate_gate, audit_pipeline_gate
    from integration764 import VERSION, signature, text_signature
    from subtitle732 import digest as file_sha

    o = b["opts"]
    if stage == 1:
        rep = value.get("subtitle_gate764") or {}
        passed = rep.get("version") == VERSION and rep.get("status") == "PASS" and (
            rep.get("output_hash") == signature(value.get("cues") or [])
        )
        return evaluate_gate("SUBTITLE_GATE", {"verified": passed})
    if stage == 4:
        if o["mode"] != "review":
            return dict(gate="SCRIPT_GATE", status="NOT_APPLICABLE", passed=True, blockers=[])
        lines = effective(b, p).get("lines", [])
        texts = [r["text"] for r in lines]
        rev = (value.get("writer_info") or {}).get("reviewer")
        def semantic_cuts(rows):
            return [(r.get("id"), r.get("a"), r.get("b"), r.get("evidence"), r.get("citation")) for r in rows]
        if semantic_cuts(lines) != semantic_cuts(value.get("lines") or []):
            rev = None
        sources = [c.get("text", "") for c in (data(b, p, 1) or {}).get("cues", [])]
        audit_result = audit_pipeline_gate(texts, sources, review_profile=o.get("review_profile", ""))
        return evaluate_gate("SCRIPT_GATE", {
            "bypass_forbidden": o.get("writer") == "extract" or o.get("engine743") == "classic",
            "story_map_ok": bool(((value.get("writer_info") or {}).get("story_map") or {}).get("events")),
            "script_lines": texts, "schema_errors": audit_result.get("segment_errors", []),
            "sub_check": audit_result.get("sub_check", {}), "garbage_count": len(audit_result.get("garbage_cues") or []),
            "reviewer": rev,
        })
    if stage == 5:
        if o["mode"] == "vietsub":
            return dict(gate="VOICE_GATE", status="NOT_APPLICABLE", passed=True, blockers=[])
        lines = effective(b, p).get("lines", [])
        aud = value.get("rows") or []
        checks = [r.get("asr", {}) for r in aud]
        covered = bool(lines) and len(lines) == len(checks) and all(
            clip.get("segment_id") == line["id"]
            and check.get("version") == VERSION
            and check.get("text_hash") == text_signature([line["text"]])
            and (p / clip["wav"]).is_file()
            and check.get("voice_sha256") == file_sha(p / clip["wav"])
            and check.get("status") in ("PASS", "FAIL")
            for line, clip, check in zip(lines, aud, checks)
        )
        plan = (data(b, p, 4) or {}).get("duration_budget") or {}
        return evaluate_gate("VOICE_GATE", {
            "tts_mismatch": any(c["status"] == "FAIL" for c in checks) if covered else None,
            "actual_seconds": sum(float(x["time"]) for x in aud) if aud else None,
            "min_seconds": plan.get("min_seconds") if o["mode"] == "review" else .001,
            "max_seconds": plan.get("max_seconds") if o["mode"] == "review" else row(b, p)["seconds"] * 2,
        })
    if stage == 6:
        issues = value.get("issues764")
        got = value.get("cues") or []
        plan = (data(b, p, 4) or {}).get("duration_budget") or {}
        rev = ((data(b, p, 4) or {}).get("writer_info") or {}).get("reviewer") or {}
        bound = (rev.get("version") == VERSION and rev.get("status") == "CHECKED"
                 and rev.get("script_hash") == text_signature(x["spoken"] for x in got))
        vcount = rev.get("visual_mismatch_count") if bound else None
        if o["mode"] != "review":
            # These modes preserve source picture; original picture is not replaced by suggested shots.
            vcount = 0 if got and value.get("parts") else None
        return evaluate_gate("TIMELINE_GATE", {
            "av_desync": bool(issues) if isinstance(issues, list) and got and value.get("parts") else None,
            "visual_mismatch_count": vcount,
            "actual_seconds": value.get("duration"),
            "min_seconds": plan.get("min_seconds") if o["mode"] == "review" else .001,
            "max_seconds": plan.get("max_seconds") if o["mode"] == "review" else row(b, p)["seconds"] + .2,
        })
    raise ValueError("Công đoạn không có cổng 7.64.")


def recheck764(b, paths):
    out = {}
    for p in paths:
        out[p.name] = {}
        for stage in (1, 4, 5, 6):
            value = data(b, p, stage) or {}
            out[p.name][stage] = local_gate764(b, p, stage, value)
    return out


def run(b, end, stop, force=None, repair=None):
    import output741 as out
    import cpu738

    approved = b.get("ticket")
    b["running"] = True
    o = b["opts"]
    paths = [ui().folder(r["id"]) for r in b["rows"]]
    b.update(status="running", message="Đang kiểm tra dữ liệu đã lưu", files=[], ticket="", timings={})
    errors = []
    initial = {r["id"]: r["done"] for r in b["rows"]}
    gate = []
    start = time.monotonic()
    try:
        for part in ["raw", *range(1, end + 1)]:
            raw_pass = part == "raw"
            n = 1 if raw_pass else part
            b["phase"] = "1A · Thu lời nguồn cả lô" if raw_pass else "1B · Dịch và kiểm tra tiếng Việt"
            check_cancelled(stop)
            with GUARD:
                b["stage"] = n
                b["message"] = b["phase"] if n == 1 else STAGES[n]
                for r in b["rows"]:
                    prior_done = r.get("done", 0)
                    keep_done = prior_done if (raw_pass and prior_done >= 1 and initial.get(r["id"], 0) >= 1) else min(prior_done, n - 1)
                    r.update(status="waiting", message="Đang chờ", done=keep_done, files=[])
                t = time.monotonic()
                save(b)
            if part == 1:
                b["cast744"] = review744.names_across_episodes(b, paths)
            plan = make_plan(b, paths, stop) if n == 4 else {}
            prev = {}

            def task(i):
                nonlocal prev
                p = paths[i]
                r = row(b, p)
                beg = time.monotonic()
                hint = b["edits"].get(p.name, {})
                local = review744.options(b, p, part)
                token = providers742.batch_model.set(o["gemini_model"])
                cost_token = providers742.batch_options.set(o)
                model_token = providers742.actual_model.set("")
                manual_force = bool(raw_pass and b.get("recognize744", {}).get(p.name))

                def cb(x, msg):
                    check_cancelled(stop)
                    with GUARD:
                        r.update(message=str(msg)[:350], percent=max(0, min(100, round(x * 100))))

                r.update(status="running", percent=0)
                try:
                    check_cancelled(stop)
                    total = r["seconds"]
                    vid = p / r["name"]
                    subopt = hint.get("source_options", {})
                    fields = {k: o[k] for k in GROUPS[n].split()}
                    if raw_pass:
                        fields = {k: o[k] for k in RAW_FIELDS.split() + ["rescue743"]}
                    material = [part, "v743.4" if raw_pass else "v744", o["mode"], fields]
                    if n == 4:
                        import deep_anime753 as da754
                        material.append(
                            da754.cache_fingerprint(
                                {
                                    "review_profile": o.get("review_profile", ""),
                                    "video_content_hash": da754.file_content_hash(vid),
                                    "source_hash": p.name,
                                    "scenes_hash": digest(data(b, p, 3)),
                                    "character_memory_hash": digest(b.get("cast744", {}).get(p.name, [])),
                                    "subtitle_hash": (data(b, p, 1) or {}).get("identity", ""),
                                    "mode": o.get("mode", ""),
                                    "target_seconds": o.get("target_seconds", 0.0) or (o.get("duration", 0.0) * 60.0),
                                    "model": o.get("gemini_model") or o.get("model") or "",
                                    "voice_provider": o.get("voice_provider", ""),
                                    "voice_model": o.get("voice_model", ""),
                                    "speed": o.get("speed", 1.0),
                                }
                            )
                        )
                    if n in (7, 8):
                        material.append(shotcraft744.VERSION)
                    if local.get("_regen744"):
                        material.append(local["_regen744"])
                    from integration764 import VERSION as GATE764_VERSION
                    if part in (1, 4, 5, 6, 7, 8):
                        material.append(GATE764_VERSION)
                    op = None
                    chosen = None
                    if raw_pass:
                        if repair and repair["pid"] == p.name:
                            from repair741 import splice

                            splice(
                                ui(),
                                p,
                                dict(o, **subopt),
                                repair["ids"],
                                repair["method"],
                                repair["revision"],
                                stop,
                                cb,
                            )
                        material.extend([subopt, fresh(b, p)])

                        def op():
                            # Uploaded files and user-entered scripts are sources, not disposable recognition caches.
                            manual = Workbench(ui()).load(p).get("provenance", {}).get("kind") in (
                                "import",
                                "manual",
                                "upload741",
                            )
                            return get_source(
                                b, p, cb, stop, force == p.name or (manual_force and not manual)
                            )

                    elif n == 1:
                        from viet742 import prepare, model

                        raw = data(b, p, "raw")
                        patches = hint.get("vi", {})
                        material.extend(
                            [
                                raw["identity"],
                                patches,
                                local["_names744"],
                                local["_manual_names744"],
                                model() if o["translation"] in ("gemini", "auto") else "",
                            ]
                        )
                        def op():
                            ready = prepare(raw, local, p, cb, stop, patches)
                            if o.get("review_profile") == "anime_youtube_full" or o.get("qc_strict_block"):
                                from subtitle_guard764 import review_subtitles
                                stamps = set(hint.get("checked744", []))
                                approved_cues = {
                                    str(c["id"]) for c, v in zip(raw["cues"], ready["cues"])
                                    if review744.signature(c, v["source"]) in stamps
                                }
                                ready = review_subtitles(
                                    raw, ready, local, vid, p, base(b, p) / "subtitle_gate764.json",
                                    stop, cb, approved=approved_cues,
                                )
                            return ready
                    elif n == 2:
                        src = data(b, p, 1)
                        cues = src["cues"]
                        neighbours = [
                            data(b, paths[j], 1)["cues"][sl] if 0 <= j < len(paths) else []
                            for j, sl in ((i - 1, slice(-36, None)), (i + 1, slice(0, 36)))
                        ]
                        material.extend([src["identity"], src["cues"], neighbours, src["language"]])

                        def op():
                            key = digest(material)
                            cache = base(b, p) / "edges.json"
                            old = ui().read(cache, {})
                            if old.get("key") == key:
                                rep = old["value"]
                            else:
                                rep = audit.perform(
                                    vid,
                                    cues,
                                    total,
                                    dict(o, source_language=src["language"]),
                                    neighbours,
                                    stop,
                                    p,
                                )
                                atomic_json(cache, dict(key=key, value=rep))
                            default = [[c["start"], c["end"]] for c in rep["candidates"] if c["cut"]]
                            choice = hint.get("zones", {})
                            use = choice.get("identity") == src["identity"]
                            zones = audit.validate_zones(choice["value"] if use else default, total)
                            return dict(
                                **rep, zones=zones, confirmed=use, cues=audit.filtered(cues, total, zones)
                            )

                        material.append(hint.get("zones"))
                    elif n == 3:
                        src = data(b, p, 1)
                        clean = data(b, p, 2)
                        material.extend(
                            [
                                src["identity"],
                                clean["cues"],
                                clean["zones"],
                                o["engine743"] == "classic" and o["writer"] == "gemini",
                            ]
                        )
                        op = lambda: catalog(b, p, clean, o, cb, stop)
                    elif n == 4:
                        if o["writer"] in ("auto", "gemini") and o["mode"] == "review":

                            material.append([providers742.model(), providers742.configured()])
                        if o["rewrite"] == "gemini" and o["mode"] != "vietsub":

                            if not o["cloud_sub"]:
                                raise ValueError("Chưa bật quyền gửi lời cho Gemini.")
                            material.append(providers742.model())
                        material.extend(
                            [
                                data(b, p, 2)["cues"],
                                data(b, p, 1)["language"],
                                b["cast744"].get(p.name, []),
                                data(b, p, 3),
                                o["combined"],
                                i,
                                len(paths),
                                hint.get("selection"),
                                {k: v for k, v in plan.get("by_id", {}).items() if v["order"][0] == i + 1},
                                prev,
                                (plan.get("duration_budgets") or {}).get(p.name),
                            ]
                        )
                        op = lambda: write(b, p, i, plan, prev, cb, stop)
                    elif n == 5:
                        material.extend([[v["text"] for v in effective(b, p)["lines"]]])
                        op = lambda: voices(b, p, local, cb, stop)
                    elif n == 6:
                        material.extend(
                            [effective(b, p)["lines"], data(b, p, 5), data(b, p, 2)["zones"], total]
                        )
                        op = lambda: out.timeline(b, p)
                    elif n in (7, 8):
                        if o["combined"] and i > 0:
                            material.append([r["id"] for r in b["rows"]])
                            op = lambda: dict(shared=True, files=[])
                        else:
                            chosen = paths if o["combined"] else [p]
                            meta = b["edits"].get("combined" if o["combined"] else p.name, {}).get("meta", {})
                            material.extend(
                                [
                                    [
                                        (
                                            q.name,
                                            data(b, q, 1)["identity"],
                                            record(b, q, 6)["key"],
                                            data(b, q, 2)["zones"],
                                        )
                                        for q in chosen
                                    ],
                                    meta,
                                    o["combined"],
                                    i,
                                ]
                            )
                            if n == 7:
                                material.append([data(b, q, 2)["issues"] for q in chosen])
                                def op():
                                    if strict764(o):
                                        from integration764 import strict_issue_summary
                                        reports = [g for group in recheck764(b, chosen).values() for g in group.values()]
                                        r["repair764"] = {"phase": "VERIFY", "open": sum(not g["passed"] for g in reports),
                                                          "repaired": sum(bool(x.get("repaired764")) for q in chosen for x in (data(b, q, 5) or {}).get("rows", []))}
                                        if not all(g["passed"] for g in reports):
                                            raise ValueError(strict_issue_summary(reports))
                                    return out.preview(b, chosen, i, meta, stop)
                            else:
                                material.extend([data(b, p, 7), [record(b, q, 6)["key"] for q in chosen]])
                                def _guarded_export():
                                    reports = recheck764(b, chosen) if strict764(o) else {}
                                    if reports:
                                        from integration764 import strict_issue_summary
                                        gates = [g for group in reports.values() for g in group.values()]
                                        if not all(g["passed"] for g in gates):
                                            raise ValueError(strict_issue_summary(gates))
                                    return out.export(b, chosen, i, cb, stop, gate_reports=reports)
                                op = _guarded_export
                    key = digest(material)
                    old = record(b, p, part)
                    val = old.get("value", {})
                    hit = not manual_force and key == old.get("key") and (n != 1 or force != p.name)
                    if (
                        n == 4
                        and hit
                        and end == 4
                        and not local["_regen744"]
                        and val.get("writer_info", {}).get("drafts")
                    ):
                        hit = False
                    if strict764(o) and (part in (1, 7, 8) or (
                        n == 5 and hit and any(a.get("asr", {}).get("status") != "PASS" for a in val.get("rows", []))
                    )):
                        hit = False
                    if n == 5 and hit:
                        hit = all(
                            (p / item["wav"]).is_file() and fingerprint(p / item["wav"]) == item["stamp"]
                            for item in val["rows"]
                        )
                    if n in (7, 8) and hit:
                        hit = all((p / f).is_file() for f in val.get("artifacts", []))
                    if not hit:
                        val = op()
                        check_cancelled(stop)
                        if raw_pass:
                            material[-1] = val["identity"]
                            key = digest(material)
                        atomic_json(work(b, p, part), dict(key=key, value=val))
                    if strict764(o) and part in (1, 4, 5, 6):
                        from integration764 import strict_issue_summary
                        gate_result = local_gate764(b, p, n, val)
                        r.setdefault("gate764", {})[str(n)] = gate_result
                        if not gate_result.get("passed"):
                            raise ValueError(strict_issue_summary([gate_result]))
                    if o["shotcraft744"] != "off":
                        cb(0.99, "Shotcraft · kiểm tra " + str(part))
                        # Reuse in-depth voice measurements when the signed audio files are unchanged.
                        checked = old.get("voice_qc744") if hit and n == 5 else None
                        if not checked or checked.get("version") != shotcraft744.VERSION:
                            checked = shotcraft744.stage(b, p, part, val, stop)
                            if n == 5:
                                atomic_json(work(b, p, part), dict(key=key, value=val, voice_qc744=checked))
                        with GUARD:
                            r.setdefault("qc744", {})[str(part)] = checked
                    if raw_pass:
                        b.get("recognize744", {}).pop(p.name, None)
                        r.update(raw_count=len(val["cues"]), subs=0, language="", origin=val["origin"])
                    if n == 1 and not raw_pass:
                        stamps = set(hint.get("checked744", []))
                        approved_count = (
                            sum(
                                review744.signature(c, v["source"]) in stamps
                                for c, v in zip(raw["cues"], val["cues"])
                            )
                            if stamps
                            else 0
                        )
                        r.update(
                            subs=len(val["cues"]),
                            language=val["language"],
                            origin=val["origin"],
                            approved744=approved_count,
                        )
                    if n == 2:
                        r.update(
                            suspects=len(val["candidates"]),
                            warnings=len(val["issues"]),
                            removed=len(val["zones"]),
                        )
                    if n == 4 and (
                        o["mode"] == "review"
                        or (o["mode"] == "narration" and o["rewrite"] != "none" and o["combined"])
                    ):
                        eff = effective(b, p)
                        prev = {"tail": eff["tail"], "cast": eff["cast"]}
                    if n == 4:
                        r["writer_info"] = val.get("writer_info", {})
                    if n == 6:
                        r.update(length=val["duration"], checks=len(val["warnings"]))
                    if n == 8:
                        r["files"] = val["files"]
                    status = "Dùng lại" if hit or (n == 1 and val.get("reuse")) else "Đã xong"
                    if n == 1:
                        status += " · " + val["origin"]
                    if n == 4 and val.get("writer_info", {}).get("warning"):
                        status = val["writer_info"]["warning"]
                    if val.get("skipped"):
                        status = val["skipped"]
                    if val.get("shared"):
                        status = "Dùng chung bản tổng hợp"
                    with GUARD:
                        r.pop("error_stage", None)
                        r.update(status="done", message=status, done=n, percent=100)
                        r.setdefault("steps", {})[str(part)] = dict(
                            seconds=round(time.monotonic() - beg, 3), cache=hit, detail=status
                        )
                except Exception as exc:
                    msg = str(getattr(exc, "detail", None) or ui().safe_error(exc))[:900]
                    if isinstance(exc, ValueError) and ("Shotcraft ·" in str(exc) or "Cần dịch " in str(exc)):
                        msg = str(exc)[:900]
                    with GUARD:
                        if n == 1:
                            r["subs"] = 0
                        errors.append((i, msg))
                        waiting = isinstance(exc, providers742.Limit743)
                        if waiting:
                            r["repair764"] = dict(phase="WAIT", reason="GEMINI_QUOTA",
                                                  retry_after=getattr(exc, "retry_after", None))
                        r.update(status="error", message=msg, error_stage=n, done=n - 1)
                finally:
                    if providers742.actual_model.get():
                        r["gemini_model_used764"] = providers742.actual_model.get()
                    providers742.actual_model.reset(model_token)
                    providers742.batch_options.reset(cost_token)
                    providers742.batch_model.reset(token)
                    save(b)

            serial = n == 4 and (
                o["mode"] == "review"
                or (o["mode"] == "narration" and o["rewrite"] != "none" and o["combined"])
            )
            workers = 1 if serial else cpu738.episode_workers(o["workers"], len(paths))
            if serial:
                for i in range(len(paths)):
                    task(i)
                    if errors:
                        break
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for fut in as_completed([pool.submit(task, i) for i in range(len(paths))]):
                        fut.result()
            elapsed = round(time.monotonic() - t, 3)
            b["timings"][str(n)] = (
                elapsed if n != 1 or raw_pass else round(elapsed + b["timings"].get("1", 0), 3)
            )
            b["history"] = (
                b["history"]
                + [
                    dict(
                        stage=n,
                        phase=b["phase"] if n == 1 else STAGES[n],
                        seconds=elapsed,
                        workers=workers,
                        ok=sum(r["done"] == n for r in b["rows"]),
                        total=len(paths),
                        errors=len(errors),
                    )
                ]
            )[-120:]
            if errors:
                if raw_pass:
                    for item in b["rows"]:
                        if item["status"] == "done" and initial[item["id"]] >= 1:
                            q = ui().folder(item["id"])
                            vi = data(b, q, 1)
                            if vi and vi.get("identity") == data(b, q, "raw").get("identity"):
                                item.update(
                                    done=1,
                                    status="paused",
                                    subs=len(vi["cues"]),
                                    language="vi",
                                    message="Đã giữ Vietsub · chờ tập lỗi",
                                )
                                continue
                        item["done"] = 0
                        if item.get("status") == "done":
                            item.update(status="paused", message="Đã có nguồn · chờ cả lô trước khi dịch")
                raise ValueError(f"Tập {errors[0][0]+1} · {errors[0][1]}")
            if n == 7:
                gate = [record(b, p, 7)["key"] for p in paths]
                if end == 8 and strict764(o):
                    approved = digest(gate, o)
                if end == 8 and approved != digest(gate, o):
                    raise ValueError("Dữ liệu đã thay đổi. Hãy kiểm tra lại bản mới trước khi xuất.")
        b["status"] = "ready" if end == 7 else "done" if end == 8 else "paused"
        if end == 7:
            b["ticket"] = digest(gate, o)
        if end == 8:
            b["files"] = [f for r in b["rows"] for f in r["files"]]
        b["message"] = {
            7: "Đã chuẩn bị bản duyệt. Kiểm tra cảnh, lời và thông tin đăng trước khi xuất.",
            8: "Đã xuất và kiểm tra tệp.",
        }.get(end, "Đã xong bước đã chọn. Có thể sửa hoặc chạy tiếp.")
    except Exception as exc:
        if end == 8 and b.get("stage") == 8 and approved and gate and approved == digest(gate, o):
            b["ticket"] = approved
        b.update(
            status="error",
            message=(
                "Đã dừng, giữ kết quả hoàn tất."
                if stop.is_set()
                else str(getattr(exc, "detail", None) or ui().safe_error(exc))
            ),
        )
    finally:
        with GUARD, ui().mutex:
            b["elapsed"] = round(time.monotonic() - start, 3)
            b["running"] = False
            b["rev"] += 1
            ui().locked.difference_update(r["id"] for r in b["rows"])
            LIVE.pop(b["id"], None)
            save(b)


def begin(b, body):
    guard(b, body)
    end = int(body.get("end", 7))
    force = body.get("force")
    if end not in range(1, 9):
        raise ValueError("Bước dừng không hợp lệ.")
    repair = body.get("repair")
    if repair and (end != 1 or force or repair.get("pid") not in [r["id"] for r in b["rows"]]):
        raise ValueError("Chọn một tập để sửa vùng phụ đề.")
    if end == 8 and not (strict764(b["opts"]) and body.get("auto764") is True) and (not b["ticket"] or b["ticket"] != body.get("ticket") or force):
        raise ValueError("Cần duyệt đúng bản vừa kiểm tra.")
    ids = [r["id"] for r in b["rows"]]
    if force and force not in ids:
        raise ValueError("Chọn đúng tập muốn lấy lại.")
    with ui().mutex:
        if ui().locked.intersection(ids):
            raise ValueError("Một tập trong lô đang bận.")
        for r in b["rows"]:
            p = ui().folder(r["id"])
            d = ui().state(p)
            if d["original"] != r["name"] or d["seconds"] != r["seconds"]:
                raise ValueError("Đã thay phim. Lưu lại danh sách lô rồi chạy tiếp.")
        ui().locked.update(ids)
    stop = threading.Event()
    b["running"] = True
    b["status"] = "running"
    b["rev"] += 1
    LIVE[b["id"]] = (b, stop)
    save(b)
    threading.Thread(target=run, args=(b, end, stop, force, repair), daemon=True).start()


def edit(b, p, body):
    guard(b, body)
    if p.name in ui().locked:
        raise ValueError("Tập này đang bận.")
    opts = b["opts"]
    r = row(b, p)
    duration = r["seconds"]
    typ = body["kind"]
    v = body["value"]
    e = b["edits"].setdefault(p.name, {})
    if typ == "draft":
        from editing742 import draft

        if opts["mode"] == "vietsub" or not isinstance(v, str) or not 1 <= len(v) <= 200000:
            raise ValueError("Kịch bản cần từ 1 đến 200.000 ký tự ở chế độ có giọng.")
        wb = Workbench(ui())
        rows = draft(v, duration)
        doc = wb.load(p)
        if doc.get("cues") and not doc.get("stale_source") and doc.get("revision") != body.get("revision"):
            raise ValueError("Cần tải lại bản sub hoặc lấy sub trước khi thay bằng lời thô.")
        wb.import_rows(
            p,
            [dict(start=x["start"], end=x["end"], text=x["source"]) for x in rows],
            source_language="auto",
            target_language="vi",
            provenance={"kind": "manual", "engine": "Kịch bản nhập tay", "complete": True},
        )
        e["source_options"] = dict(e.get("source_options", {}), subtitle_mode="auto", source_language="auto")
        e.pop("vi", None)
        start = 1
    elif typ == "zones":
        identity = data(b, p, 1).get("identity")
        if identity != fresh(b, p):
            raise ValueError("Cần lấy lại danh sách sub.")
        if v is None:
            e.pop("zones", None)
        else:
            e["zones"] = dict(identity=identity, value=audit.validate_zones(v, duration))
        start = 2
    elif typ == "source":
        review744.save_track(b, p, e, body)
        start = 1
    elif typ == "selection":
        if not v or not any(v.values()):
            raise ValueError("Phải giữ ít nhất một cảnh.")
        e["selection"] = {c["id"]: bool(v.get(c["id"], c["keep"])) for c in data(b, p, 4)["choices"]}
        start = 4
    elif typ == "lines":
        orig = data(b, p, 4)["lines"]
        old = effective(b, p)["lines"]
        if not orig or len(orig) != len(v):
            raise ValueError("Kịch bản thay đổi. Tải lại để đối chiếu.")
        diff = {}
        start = 6
        last = -1
        for ref, val, current in zip(orig, v, old):
            if ref["id"] != val["id"]:
                raise ValueError("Mã câu khác bản gốc.")
            text = str(val["text"]).strip()
            a = float(val["a"])
            end = float(val["b"])
            if not text or len(text) > 5000 or not 0 <= a < end <= duration + 0.001 or a < last:
                raise ValueError("Lời trống, quá dài, đảo cảnh hoặc mốc ngoài nguồn.")
            if overlap(a, end, data(b, p, 2)["zones"]):
                raise ValueError("Đoạn đang chồng lên vùng cắt. Sửa mục Đầu và đuôi trước.")
            item = dict(
                basis=digest(ref),
                text=text,
                a=a,
                b=end,
                sub=str(val.get("sub", "")).strip()[:5000],
                offset=float(val.get("offset", 0)),
                endOffset=float(val.get("endOffset", 0)),
            )
            if opts["mode"] == "review":
                for key in ("framing", "look"):
                    option = val.get(key, "")
                    if option and option not in ENUM[key]:
                        raise ValueError("Thiết lập cảnh không hợp lệ.")
                    item[key] = option
            if any(not -30 <= item[k] <= 30 for k in ("offset", "endOffset")):
                raise ValueError("Độ lệch sub vượt 30 giây.")
            if current["text"] != text:
                start = 5
            if any(item[k] != ref.get(k, 0 if k.endswith("ffset") else "") for k in item if k != "basis"):
                diff[ref["id"]] = item
            last = a
        e["lines"] = diff
    elif typ == "source_options":
        check = settings({**opts, **v})
        e["source_options"] = {
            k: check[k]
            for k in (
                "source_language",
                "subtitle_mode",
                "subtitle_screen_lang",
                "subtitle_ocr",
                "subtitle_region",
            )
            if k in v
        }
        start = 1
    elif typ == "resetmeta":
        name = "combined" if opts["combined"] else p.name
        b["edits"].setdefault(name, {}).pop("meta", None)
        start = 7
    elif typ == "meta":
        name = "combined" if opts["combined"] else p.name
        limit = {"title": 100, "description": 4800, "hashtags": 400, "tags": 500, "hook": 46, "frame": 40}
        meta = {k: str(v.get(k, "")).strip() for k in limit}
        for k, x in meta.items():
            if len(x) > limit[k] or (not x and k != "frame"):
                raise ValueError("Thiếu hoặc quá dài · " + k)
        if not all(re.fullmatch(r"#[\w]+", w) for w in meta["hashtags"].split()):
            raise ValueError("Hashtag cần bắt đầu bằng # và cách nhau bằng khoảng trắng.")
        if "#" in meta["tags"]:
            raise ValueError("Thẻ video không dùng #. Phân cách bằng dấu phẩy.")
        b["edits"].setdefault(name, {})["meta"] = meta
        start = 7
    else:
        raise ValueError("Loại chỉnh sửa không hợp lệ.")
    invalidate(b, start, p.name if not opts["combined"] or start < 7 else None)
    b["rev"] += 1
    save(b)


def register(app, host):
    import movie742

    movie742.register(app)
    import storyboard742

    storyboard742.register(app, host)

    @app.get("/api/presets750")
    def get_presets750():
        import preset750
        return {"presets": preset750.list_presets(host.ROOT)}

    @app.post("/api/presets750")
    def save_preset750(body: dict):
        import preset750
        name = str(body.get("name", "")).strip()
        opts = body.get("opts") if isinstance(body.get("opts"), dict) else {}
        return {"presets": preset750.save_preset(host.ROOT, name, opts)}

    @app.post("/api/presets750/delete")
    def delete_preset750(body: dict):
        import preset750
        name = str(body.get("name", "")).strip()
        return {"presets": preset750.delete_preset(host.ROOT, name)}

    @app.post("/api/deep753/preset")
    def deep753_preset():
        import deep_anime753
        return {
            "name": deep_anime753.ANIME_YT_PRESET_NAME,
            "engine_version": deep_anime753.ENGINE_VERSION,
            "opts": dict(deep_anime753.YOUTUBE_FULL_STORY_OPTS),
        }

    @app.post("/api/deep753/budget")
    def deep753_budget(body: dict):
        import deep_anime753
        return deep_anime753.compute_duration_budget(
            source_seconds=float(body.get("source_seconds", 1380)),
            trim_seconds=float(body.get("trim_seconds", 180)),
            user_target_seconds=float(body.get("target_seconds", 0)),
            wpm=float(body.get("wpm", 190)),
        )

    @app.post("/api/deep753/audit_script")
    def deep753_audit_script(body: dict):
        import deep_anime753
        import viet742
        script_lines = body.get("script_lines") or []
        source_cues = body.get("source_cues") or []
        if not isinstance(script_lines, list) or not isinstance(source_cues, list):
            raise ValueError("script_lines và source_cues phải là danh sách.")
        sub_check = deep_anime753.detect_sub_reading(script_lines, source_cues)
        garbage = [
            {"segment": i + 1, "text": str(x)[:80]}
            for i, x in enumerate(script_lines)
            if viet742.is_garbage_cue(str(x))
        ]
        q_payload = {
            "sub_reading_count": sub_check["sub_reading_count"],
            "quote_ratio": sub_check["quote_ratio"],
            "duplicate_count": len(sub_check["duplicates"]),
            "cliche_count": len(sub_check["cliches"]),
            "garbage_count": len(garbage),
        }
        for opt_k in ("duration_ok", "hallucination_count", "character_error_count", "missing_s_events", "visual_mismatch_count", "av_desync", "video_corrupt"):
            if opt_k in body and body[opt_k] is not None:
                q_payload[opt_k] = body[opt_k]
        qscore = deep_anime753.compute_quality_score(q_payload)
        return {
            "engine_version": deep_anime753.ENGINE_VERSION,
            "sub_check": sub_check,
            "garbage_cues": garbage,
            "quality_score": qscore,
        }

    @app.post("/api/deep756/recommend_duration")
    def deep756_recommend_duration(body: dict):
        import deep_anime753
        return deep_anime753.recommend_adaptive_duration(
            source_seconds=float(body.get("source_seconds", 1380)),
            trim_seconds=float(body.get("trim_seconds", 0)),
            story_map=body.get("story_map") if isinstance(body.get("story_map"), dict) else None,
            detail_level=str(body.get("detail_level", "balanced")),
            wpm=float(body.get("wpm", 190)),
        )

    @app.get("/api/deep756/models")
    def deep756_models(billing_mode: str = "free"):
        import deep_anime753
        from config import split_api_keys
        from model_access import per_key, combined, allowed, GEMINI_URL

        mode = "paid" if billing_mode == "paid" else "free"
        keys = split_api_keys(providers742._SESSION_KEY or os.getenv("GEMINI_API_KEY", ""))
        pools, failures = per_key("gemini", GEMINI_URL, keys)
        available = [dict(r, capabilities={"text": True, "image": None, "video": None,
                                           "structured_output": None})
                     for r in combined("gemini", GEMINI_URL, pools) if allowed(mode, r["price"])]
        return {"engine_version": deep_anime753.ENGINE_VERSION, "billing_mode": mode,
                "models": available, "unavailable_keys": failures,
                "note": "Danh sách API cho biết model có thể gọi; cấu hình thanh toán và khả năng chưa đo vẫn chưa xác minh."}

    @app.post("/api/qc757/run")
    def qc757_run(body: dict):
        import quality_gate_4layer
        video_path = str(body.get("video_path") or "").strip()
        if not video_path:
            raise HTTPException(400, "Thiếu đường dẫn video_path.")
        return quality_gate_4layer.run_4layer_quality_gate(
            video_path,
            max_clip_sec=float(body.get("max_clip_sec", 4.5)),
            sync_drift_ms=body.get("sync_drift_ms"),
            hardsub_collision=body.get("hardsub_collision"),
            op_ed_leaked=body.get("op_ed_leaked"),
            visual_mismatches=body.get("visual_mismatches"),
        )

    @app.get("/api/qc757/clean_title")
    def qc757_clean_title(filename: str = ""):
        import quality_gate_4layer
        return quality_gate_4layer.clean_movie_title(filename)

    @app.get("/tools739")
    def advanced():
        return FileResponse(host.BASE / "web/app739.html")

    @app.post("/api/ai744/key")
    def session_key(request: Request, body: dict):
        if (
            not request.client
            or request.client.host not in ("127.0.0.1", "::1")
            or request.url.hostname not in ("localhost", "127.0.0.1", "::1")
        ):
            raise HTTPException(403, "Chỉ đặt khóa trên máy đang chạy Studio.")
        key = body.get("key")
        if not isinstance(key, str) or (key and not re.fullmatch(r"[a-zA-Z0-9_\-.]{18,220}", key)):
            raise ValueError("Kiểm tra khóa Gemini. Nhập một khóa, không kèm tên biến.")
        with GUARD:
            if LIVE:
                raise ValueError("Hãy đợi lô đang chạy xong trước khi đổi khóa.")
            providers742._SESSION_KEY = key
        return {"configured": providers742.configured(), "session": bool(key)}

    @app.get("/api/batches741")
    def batches():
        with GUARD:
            rows = []
            for f in (host.ROOT / "_batches741").glob("*/batch.json"):
                try:
                    b = load(f.parent.name)
                    rows.append(
                        dict(
                            id=b["id"],
                            name=b["opts"]["title"] or (b["rows"][0]["name"] if b.get("rows") else b["id"][:8]),
                            mode=b["opts"]["mode"],
                            updated=b.get("updated", 0),
                            n=len(b.get("rows", [])),
                            status=b.get("status", "paused"),
                        )
                    )
                except Exception as exc:
                    rows.append(
                        dict(
                            id=f.parent.name,
                            name=f"Lô lỗi ({f.parent.name[:8]})",
                            mode="review",
                            updated=f.stat().st_mtime if f.is_file() else 0,
                            n=0,
                            status="error",
                            error=str(exc)[:180],
                        )
                    )
            return sorted(rows, key=lambda x: -x["updated"])

    @app.post("/api/batches741")
    def add(body: dict):
        with GUARD:
            return view(create(body))

    @app.get("/api/batches741/{bid}")
    def status(bid: str):
        with GUARD:
            b = load(bid)
            if not b["running"] and b["status"] in ("ready", "done", "paused", "error"):
                for r in b["rows"]:
                    if r["done"] <= 0:
                        continue
                    p = host.folder(r["id"])
                    try:
                        vid_p = p / r["name"]
                        sub_p = p / "subtitles739.json"
                        inp_p = p / "input.srt"
                        stat_sig = (
                            vid_p.stat().st_mtime_ns if vid_p.is_file() else 0,
                            vid_p.stat().st_size if vid_p.is_file() else 0,
                            sub_p.stat().st_mtime_ns if sub_p.is_file() else 0,
                            inp_p.stat().st_mtime_ns if inp_p.is_file() else 0,
                        )
                    except OSError:
                        stat_sig = None
                    cache_key = (b["id"], r["id"])
                    cached_entry = _FRESH_STAT_CACHE.get(cache_key)
                    if stat_sig is not None and cached_entry and cached_entry[0] == stat_sig and cached_entry[1] == data(b, p, 1).get("identity"):
                        continue
                    current_fresh = fresh(b, p)
                    saved_id = data(b, p, 1).get("identity")
                    if saved_id != current_fresh:
                        _FRESH_STAT_CACHE.pop(cache_key, None)
                        invalidate(b, 1, p.name)
                        b["rev"] += 1
                        save(b)
                    elif stat_sig is not None:
                        _FRESH_STAT_CACHE[cache_key] = (stat_sig, saved_id)
            return view(b)

    @app.post("/api/batches741/{bid}/{action}")
    def control(bid: str, action: str, body: dict):
        with GUARD:
            b = load(bid)
            if action == "delete":
                if bid in LIVE or b.get("running"):
                    raise HTTPException(409, "Lô đang chạy, hãy dừng trước khi xóa.")
                import shutil
                folder = location(bid)
                for k in list(_FRESH_STAT_CACHE):
                    if k[0] == bid:
                        _FRESH_STAT_CACHE.pop(k, None)
                if body.get("delete_sources") is True:
                    for r in b.get("rows", []):
                        pid = r.get("id", "")
                        if pid and pid not in host.locked:
                            try:
                                pf = host.folder(pid)
                                if pf.is_dir():
                                    shutil.rmtree(pf, ignore_errors=True)
                            except Exception:
                                pass
                else:
                    for r in b.get("rows", []):
                        pid = r.get("id", "")
                        if pid:
                            try:
                                bf = host.folder(pid) / "_741" / bid
                                if bf.is_dir():
                                    shutil.rmtree(bf, ignore_errors=True)
                            except Exception:
                                pass
                if folder.is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
                return {"deleted": True, "id": bid}
            elif action == "stop":
                if bid in LIVE:
                    LIVE[bid][1].set()
            elif action == "run":
                begin(b, body)
            elif action == "save":
                guard(b, body)
                update(b, body)
            elif action == "approve744":
                with host.mutex:
                    review744.approve_tracks(b, body)
            elif action == "reset744":
                with host.mutex:
                    review744.reset(b, body)
            elif action == "polish_sub":
                if bid in LIVE or b.get("running"):
                    raise HTTPException(409, "Lô đang chạy, hãy dừng trước khi chuẩn hóa sub.")
                p = host.folder(body["pid"])
                if p.name in host.locked:
                    raise HTTPException(409, "Tập này đang bận.")
                with host.mutex:
                    wb = Workbench(host)
                    doc = wb.load(p)
                    if not doc.get("cues") or doc.get("stale_source"):
                        raise ValueError("Chưa có phụ đề hợp lệ để chuẩn hóa. Hãy lấy sub trước.")
                    from viet742 import polish_with_gemini, polish_with_ollama
                    import providers742

                    cues = doc["cues"]
                    removed = 0
                    o = dict(b["opts"], ocr_preclean=False, safe_polish764=True)
                    mode_req = body.get("provider", "auto")
                    if mode_req not in ("auto", "gemini", "ollama"):
                        raise ValueError("Bộ chuẩn hóa phụ đề không hợp lệ.")
                    via = "gemini"
                    if mode_req == "ollama":
                        via = "ollama"
                        patches, fixed, total = polish_with_ollama(cues, o, p)
                    else:
                        token = providers742.batch_model.set(o.get("gemini_model", ""))
                        cost_token = providers742.batch_options.set(o)
                        try:
                            patches, fixed, total = polish_with_gemini(cues, o, p)
                        finally:
                            providers742.batch_options.reset(cost_token)
                            providers742.batch_model.reset(token)
                    if patches:
                        e = b["edits"].setdefault(p.name, {})
                        cur_vi = dict(e.get("vi", {}))
                        cur_vi.update(patches)
                        e["vi"] = cur_vi
                        invalidate(b, 1, p.name)
                        b["rev"] += 1
                        save(b)
                out = view(b)
                out["polish749"] = {"fixed": fixed, "total": total, "removed": removed, "via": via, "unresolved": max(0, total - len(patches))}
                return out
            elif action == "edit":
                p = host.folder(body["pid"])
                with host.mutex:
                    edit(b, p, body)
            else:
                raise ValueError("Lệnh không hợp lệ.")
            return view(b)

    @app.get("/api/batches741/{bid}/detail/{pid}")
    def detail(bid: str, pid: str):
        with GUARD:
            b = load(bid)
            p = host.folder(pid)
            r = row(b, p)
            done = r["done"]
            if b["running"]:
                raise HTTPException(409, "Đang xử lý.")
            owner = host.folder(b["rows"][0]["id"]) if b["opts"]["combined"] else p
            source = data(b, p, 1) if done >= 1 else {}
            auditinfo = data(b, p, 2) if done >= 2 else {}
            choice = b["edits"].get(pid, {})
            if choice.get("zones", {}).get("identity") == source.get("identity") and "zones" in choice:
                auditinfo["zones"] = choice["zones"]["value"]
            raw = data(b, p, "raw")
            stamp = fresh(b, p)
            if not raw or raw.get("identity") != stamp:
                raw = {}
                doc = Workbench(host).load(p)
                if (
                    doc["cues"]
                    and not doc["stale_source"]
                    and doc.get("provenance", {}).get("complete", True)
                ):
                    raw = dict(
                        cues=doc["cues"],
                        language=doc.get("source_language", "auto"),
                        origin="Nguồn đã lưu",
                        revision=doc["revision"],
                        identity=stamp,
                    )
            if source and source.get("identity") != stamp:
                source = {}
                auditinfo = {}
                done = 0
            raw_link = ""
            if raw:
                from subtitle_workbench739 import _atomic_text

                raw_path = base(b, p) / "SRT_goc_chua_dich.srt"
                _atomic_text(raw_path, subtitle_text(raw, track="source"))
                raw_link = host.out(p, raw_path)
            if source:
                dst = base(b, p) / "Vietsub_theo_nguon.srt"
                from subtitle_workbench739 import _atomic_text

                _atomic_text(dst, subtitle_text(source, track="source"))
                source["url"] = host.out(p, dst)
            backup743 = raw.get("backup743") if raw_link else None
            backups = []
            if backup743 and re.fullmatch("OCR_goc_[a-f0-9]+", backup743):
                for ext in (".srt", ".txt"):
                    link = base(b, p) / (backup743 + ext)
                    if link.is_file():
                        backups.append(dict(url=host.out(p, link), name=link.name))
            return dict(
                track744=review744.inspect(b, p, raw, source, choice),
                archives744=b.get("archives744", {}).get(pid, []),
                previous744=(
                    [
                        f
                        for f in data(b, owner, 8).get("files", [])
                        if f["name"].endswith((".mp4", ".mkv", ".srt", ".zip"))
                    ]
                    if not row(b, owner).get("files")
                    else []
                ),
                backups743=backups,
                source=source,
                ocr_ready=__import__("screen742").installed(),
                raw_url=raw_link,
                wb_revision=Workbench(host).load(p).get("revision"),
                edges=auditinfo,
                script=effective(b, p) if done >= 4 else {},
                voice=data(b, p, 5) if done >= 5 else {},
                timeline=data(b, p, 6) if done >= 6 else {},
                preview=data(b, owner, 7) if done >= 7 and row(b, owner)["done"] >= 7 else {},
                source_options=choice.get("source_options", {}),
                rev=b["rev"],
            )

    @app.post("/api/batches741/{bid}/sub/{pid}")
    def attach(bid: str, pid: str, rev: int, file: UploadFile = File(...)):
        raw = file.file.read(12_000_001)
        if len(raw) > 12_000_000:
            raise ValueError("Tệp phụ đề quá lớn.")
        cues = parse_subtitles(decode_text(raw), Path(file.filename).suffix)
        with GUARD, host.mutex:
            b = load(bid)
            guard(b, {"rev": rev})
            p = host.folder(pid)
            row(b, p)
            if pid in host.locked:
                raise ValueError("Tập đang chạy.")
            lang = (
                b["edits"]
                .get(pid, {})
                .get("source_options", {})
                .get("source_language", b["opts"]["source_language"])
            )
            Workbench(host).import_rows(
                p,
                cues,
                source_language=lang,
                target_language="vi",
                provenance={"kind": "upload741", "complete": True},
            )
            if b["opts"]["subtitle_mode"] != "auto" or "source_options" in b["edits"].get(pid, {}):
                b["edits"].setdefault(pid, {}).setdefault("source_options", {})["subtitle_mode"] = "auto"
            invalidate(b, 1, pid)
            for k in ("vi", "names744", "checked744"):
                b["edits"].setdefault(pid, {}).pop(k, None)
            row(b, p)["raw_count"] = len(cues)
            row(b, p)["message"] = "Đã gắn nguồn, chưa kiểm tra tiếng Việt"
            b["rev"] += 1
            save(b)
            return view(b)

    @app.get("/api/batches741/{bid}/proof/{pid}/{idx}")
    def proof_clip(bid: str, pid: str, idx: int, rev: int):
        import output741

        with GUARD, host.mutex:
            b = load(bid)
            guard(b, {"rev": rev})
            p = host.folder(pid)
            if row(b, p)["done"] < 6 or pid in host.locked or fresh(b, p) != data(b, p, 1)["identity"]:
                raise ValueError("Timeline chưa cập nhật hoặc đang bận.")
            host.locked.add(pid)
        try:
            with host._preview_slots:
                return host.send(output741.proof(b, p, idx))
        finally:
            with host.mutex:
                host.locked.discard(pid)

    @app.get("/api/batches741/{bid}/proxy/{pid}")
    def proxy(bid: str, pid: str, start: float, end: float):
        from output741 import command

        with GUARD:
            b = load(bid)
            p = host.folder(pid)
            item = row(b, p)
            if not 0 <= start < end <= item["seconds"] + 0.1:
                raise ValueError("Chọn mốc trong phim.")
            track = b["opts"]["subtitle_audio_track"]
            src = p / host.state(p)["original"]
            dest = base(b, p) / ("Moc_" + digest(start, end, track, fingerprint(src)) + ".mp4")
        if not dest.exists():
            with host._preview_slots:
                f = dest.with_name(uuid4().hex + ".mp4")
                try:
                    command(
                        [
                            "-ss",
                            start,
                            "-i",
                            src,
                            "-t",
                            min(end - start, 100),
                            "-map",
                            "0:v:0",
                            "-map",
                            f"0:a:{track}?",
                            "-vf",
                            "scale=-2:360",
                            "-c:v",
                            "libx264",
                            "-threads",
                            "2",
                            "-pix_fmt",
                            "yuv420p",
                            "-preset",
                            "ultrafast",
                            "-c:a",
                            "aac",
                            f,
                        ],
                        None,
                    )
                    if not dest.exists():
                        f.replace(dest)
                finally:
                    f.unlink(missing_ok=True)
        return host.send(dest)
