"""Episode diagnostics, subtitle review marks and non-destructive stage refresh."""

import copy, time
from uuid import uuid4
from pathlib import Path
import audit741
import viet742 as vi
from subtitle_workbench739 import Workbench, subtitle_text, _atomic_text
from subtitle732 import atomic_json


def options(b, p, part):
    o = b["opts"].copy()
    o["_regen744"] = b.get("generation", {}).get(p.name, {}).get(str(part), "")
    if part == 1:
        o["_manual_names744"] = b["edits"].get(p.name, {}).get("names744", [])
        o["_names744"] = sorted(
            set(b.get("cast744", {}).get(p.name, [])) | set(b["edits"].get(p.name, {}).get("names744", []))
        )
    return o


def signature(c, text):
    from batch741 import digest

    return digest(vi.fingerprint(c), c["start"], c["end"], text)


def inspect(b, p, raw, source, choice):
    from providers742 import batch_model
    from fastapi import HTTPException

    if not raw:
        return {}
    o = options(b, p, 1)
    rows = raw["cues"]
    error = ""
    token = batch_model.set(o["gemini_model"])
    try:
        try:
            names, lang, words, pending = vi.classify(raw, o, choice.get("vi"))
        except HTTPException as exc:
            error = str(exc.detail)
            names, lang, words, pending = vi.classify(raw, dict(o, glossary=""), choice.get("vi"))
        if source:
            words = [c["source"] for c in source["cues"]]
            pending = []
        elif pending and not error and o["translation"] in ("gemini", "auto"):
            try:
                cached = vi.full_file(rows, o, p, None, None, pending, cached_only=True)
                for i, w in cached.items():
                    words[i - 1] = w
                pending = [i for i in pending if i not in cached]
            except ValueError as exc:
                error = str(exc)
    finally:
        batch_model.reset(token)
    issues = []
    fixes = vi.name_fixes(raw, o) if not error else {}
    checked = set(choice.get("checked744", []))
    pending = set(pending)
    for i, (r, w) in enumerate(zip(rows, words), 1):
        text = w or r["source"]
        name = vi.is_name(text, names)
        why = audit741.flags(text, r["end"] - r["start"])
        if name:
            why = [s for s in why if "ngoại ngữ" not in s]
        changes = [
            key + " → " + fixes[key]
            for key in set(vi.TOKEN.findall(r["source"]))
            if key in fixes and fixes[key] in text and key not in text
        ]
        if changes:
            why.insert(0, "Đã chuẩn hóa tên · " + ", ".join(sorted(changes)))
        if i in pending:
            why.insert(0, "Cần dịch sang tiếng Việt")
        elif vi.foreign(text) and not name:
            why.insert(0, "Kiểm tra ngoại ngữ")
        if i > 1 and r["start"] < rows[i - 2]["end"] - 0.04:
            why.append("Trùng thời gian với câu trước")
        issues.append(
            dict(
                id=r["id"],
                original=r["source"],
                source=text,
                start=r["start"],
                end=r["end"],
                name744=name,
                has_name744=bool(set(vi.TOKEN.findall(text)) & set(names)) or bool(changes),
                why=why,
                pending=i in pending,
                checked=i not in pending and signature(r, text) in checked,
            )
        )
    return dict(
        cues=issues,
        names=names,
        error=error,
        language=lang,
        pending=len(pending),
        revision=raw["revision"],
        origin=raw["origin"],
    )


def save_track(b, p, e, body):
    from batch741 import ui, data, fresh

    wb = Workbench(ui())
    doc = wb.load(p)
    if doc["stale_source"] or doc["revision"] != body.get("revision"):
        raise ValueError("Phiên sub đã đổi. Tải lại trước khi sửa.")
    raw = doc["cues"]
    current = data(b, p, 1)
    if current.get("identity") != fresh(b, p) or next(r for r in b["rows"] if r["id"] == p.name)["done"] < 1:
        current = {}
    original = dict(
        cues=raw, language=doc.get("source_language", "auto"), revision=doc["revision"], origin="SRT"
    )
    saved = data(b, p, "raw")
    if saved.get("identity") == fresh(b, p):
        original = saved
    base = inspect(b, p, original, current, e)
    v = body["value"]
    if not raw or not isinstance(v, list) or not v:
        raise ValueError("Phải giữ ít nhất một câu phụ đề.")
    raw_ids = [c["id"] for c in raw]
    req_ids = [c.get("id") for c in v]
    raw_pos = {cid: idx for idx, cid in enumerate(raw_ids)}
    if (
        len(req_ids) != len(set(req_ids))
        or any(cid not in raw_pos for cid in req_ids)
        or [raw_pos[cid] for cid in req_ids] != sorted(raw_pos[cid] for cid in req_ids)
    ):
        raise ValueError("Mã câu đã thay đổi. Tải lại bảng phụ đề.")
    kept_pairs = [(raw_pos[cid], x) for cid, x in zip(req_ids, v)]
    deleted = len(kept_pairs) < len(raw)
    patches = dict(e.get("vi", {}))
    stamps = set(e.get("checked744", []))
    names = set(e.get("names744", []))
    modified = []
    for i, (idx, x) in enumerate(kept_pairs, 1):
        ref = base["cues"][idx]
        orig = raw[idx]
        text = vi.norm(str(x.get("source", "")))
        if not text or len(text) > 5000 or "-->" in text:
            raise ValueError(f"Câu {i} trống, quá dài hoặc chứa mốc giờ.")
        edited = dict(orig, start=float(x["start"]), end=float(x["end"]))
        modified.append(edited)
        key = vi.fingerprint(orig)
        changed = text != ref["source"]
        if x.get("asName"):
            tokens = vi.TOKEN.findall(text)
            if (
                not 1 <= len(tokens) <= 5
                or vi.FOREIGN.search(text)
                or not all(t.istitle() or t.isupper() for t in tokens)
            ):
                raise ValueError(f"Câu {i} cần một tên riêng viết hoa bằng chữ Latin.")
            names.update(tokens)
            changed = True
        if changed:
            if vi.foreign(text) and not vi.is_name(text, names):
                raise ValueError(f"Câu {i} còn ngoại ngữ. Nhập lời Việt hoặc đánh dấu tên đúng.")
            patches[key] = text
        if "checked" in x:
            if x["checked"] and ref["pending"] and not changed:
                raise ValueError(f"Câu {i} chưa dịch. Sửa hoặc bỏ chọn trước khi lưu.")
            stamps.discard(signature(orig, ref["source"]))
            if x["checked"]:
                stamps.add(signature(edited, text))
    if deleted:
        kept_keys = {vi.fingerprint(orig) for orig in modified}
        patches = {k: val for k, val in patches.items() if k in kept_keys}
    if deleted or modified != raw:
        wb.save(p, dict(revision=doc["revision"], cues=modified))
    e.update(vi=patches, checked744=sorted(stamps), names744=sorted(names))


def archive(b, p, parts):
    from batch741 import work, base, data, ui

    dest = base(b, p) / ("snapshot_" + uuid4().hex[:12])
    dest.mkdir()
    saved = []
    for part in parts:
        if work(b, p, part).is_file():
            item = data(b, p, part)
            if part in ("raw", 1) and item.get("cues"):
                f = dest / ("Goc.srt" if part == "raw" else "Vietsub.srt")
                _atomic_text(f, subtitle_text(item, track="source"))
                saved.append(f)
            elif part == 4 and item.get("lines"):
                from batch741 import effective

                f = dest / "Loi_doc.txt"
                _atomic_text(f, "\n".join(x["text"] for x in effective(b, p)["lines"]))
                saved.append(f)
    meta = dest / "Du_lieu.json.txt"
    atomic_json(
        meta,
        dict(
            steps={str(part): data(b, p, part) for part in parts},
            edits=b["edits"].get(p.name, {}),
            combined=b["edits"].get("combined", {}),
            options=b["opts"],
        ),
    )
    saved.append(meta)
    links = ui().saved(p, saved)
    for f in data(b, p, 8).get("files", []):
        if f["name"].lower().endswith((".zip", ".mp4", ".mkv")):
            links.append(f)
    return dict(at=time.time(), parts=[str(n) for n in parts], files=links)


def reset(b, body):
    from batch741 import ui, guard, save, invalidate

    guard(b, body)
    part = str(body.get("part"))
    pid = body.get("pid")
    ids = [r["id"] for r in b["rows"]]
    if part not in ("all", "raw", *map(str, range(1, 9))) or pid not in ["all", *ids]:
        raise ValueError("Chọn tập và bước cần làm lại.")
    if ui().locked.intersection(ids):
        raise ValueError("Nguồn đang bận.")
    targets = ids if pid == "all" else [pid]
    parts = ["raw", *range(1, 9)] if part == "all" else [part if part == "raw" else int(part)]
    start = 1 if part in ("all", "raw") else int(part)
    if b["opts"]["combined"] and start >= 7:
        targets = [ids[0]]
    for key in targets:
        p = ui().folder(key)
        hist = b.setdefault("archives744", {}).setdefault(key, [])
        hist.insert(0, archive(b, p, parts))
        del hist[10:]
        generation = b.setdefault("generation", {}).setdefault(key, {})
        for n in parts:
            generation[str(n)] = uuid4().hex[:12]
        if "raw" in parts:
            b.setdefault("recognize744", {})[key] = True
        if body.get("clear_manual") is True:
            edit = b["edits"].get(key, {})
            for n, fields in {
                1: ("vi", "names744", "checked744"),
                2: ("zones",),
                4: ("lines", "selection"),
                7: ("meta",),
            }.items():
                if n in parts:
                    for field in fields:
                        edit.pop(field, None)
            if 7 in parts and b["opts"]["combined"]:
                b["edits"].pop("combined", None)
        invalidate(b, start, key)
    if b["opts"]["combined"] and 8 in parts and ids[0] not in targets:
        b["generation"].setdefault(ids[0], {})["8"] = uuid4().hex[:12]
    b.update(message="Đã giữ bản trước. Chạy tiếp để tính lại phần đã chọn.", rev=b["rev"] + 1)
    save(b)


def names_across_episodes(b, paths):
    """Only propagate a name to episodes in the same batch where that token occurs."""
    from batch741 import data

    candidates = set()
    vocabulary = {}
    for p in paths:
        rows = data(b, p, "raw").get("cues", [])
        declared = b["edits"].get(p.name, {}).get("names744", [])
        candidates.update(vi.name_candidates(rows, {"_names744": declared}))
        vocabulary[p.name] = {
            t for c in rows for t in vi.TOKEN.findall(c["source"]) if t.istitle() or t.isupper()
        }
    return {k: sorted(words & candidates)[:150] for k, words in vocabulary.items()}


def approve_tracks(b, body):
    """Stamp verified working cues only. Never convert raw text into a completed translation."""
    from batch741 import guard, ui, data, fresh, save

    guard(b, body)
    queued = []
    for r in b["rows"]:
        p = ui().folder(r["id"])
        if p.name in ui().locked or r["done"] < 1:
            raise ValueError("Còn tập chưa hoàn tất tiếng Việt hoặc đang bận. Kiểm tra từng tập trước.")
        raw = data(b, p, "raw")
        current = data(b, p, 1)
        if (
            not current
            or current.get("identity") != fresh(b, p)
            or raw.get("identity") != current["identity"]
        ):
            raise ValueError("Nguồn đã thay đổi. Hãy cập nhật bảng sub trước.")
        panel = inspect(b, p, raw, current, b["edits"].get(p.name, {}))
        if (
            panel["pending"]
            or panel["error"]
            or any(vi.foreign(x["source"]) and not x["name744"] for x in panel["cues"])
        ):
            raise ValueError("Còn câu cần dịch hoặc chưa xác nhận tên. Sửa từng tập trước.")
        queued.append((r, [signature(x, y["source"]) for x, y in zip(raw["cues"], panel["cues"])]))
    for r, stamps in queued:
        b["edits"].setdefault(r["id"], {})["checked744"] = stamps
        r["approved744"] = len(stamps)
    b["rev"] += 1
    save(b)
