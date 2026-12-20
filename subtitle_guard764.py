"""Do not turn an uncorroborated Gemini edit into a verified subtitle."""
import re
import unicodedata

TOK = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*")
NEG = re.compile(r"\b(không bao giờ|chưa bao giờ|không hề|không|chưa|chẳng|chả|đừng|chớ|cấm)\b")
NONSIGN = re.compile(r"\bkhông\s+(?:chỉ|những|gian|quân)\b")


def flat(text):
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def tokens(text):
    return TOK.findall(flat(text))


def polarity(text):
    out = []
    for clause in re.split(r"[,.!?;:…]", flat(text)):
        clause = NONSIGN.sub(" ", clause)
        for match in NEG.finditer(clause):
            out.append((match.group(), tuple(tokens(clause[match.end():])[:2])))
    return tuple(out)


def guard_vi(before, after, protected=()):
    a, b = tokens(before), tokens(after)
    if not b or "-->" in after or "�" in after or flat(after) == "[nhiễu]":
        return "SUB_INVALID_TEXT"
    if polarity(before) != polarity(after):
        return "SUB_NEGATION_CHANGED"
    if [x for x in a if any(c.isdigit() for c in x)] != [x for x in b if any(c.isdigit() for c in x)]:
        return "SUB_NUMBER_CHANGED"
    left, right = (" " + " ".join(x) + " " for x in (a, b))
    for term in protected:
        key = " ".join(tokens(term))
        if key and left.count(f" {key} ") != right.count(f" {key} "):
            return "SUB_PROTECTED_TERM_CHANGED"
    return "TEXT_ONLY" if a == b else "SUB_SEMANTICS_NOT_CHECKED"


def review_subtitles(raw, ready, opts, video, project, cache, stop, cb, approved=()):
    """Conservative local/candidate verification against bound, separate source tracks."""
    from pathlib import Path
    from integration764 import VERSION, signature
    from subtitle732 import TRACK_FILES, atomic_json, digest, fingerprint, read_json
    from subtitle_workbench739 import parse_subtitles
    from viet742 import fingerprint as cue_key, polish_with_gemini, foreign

    video, project = Path(video), Path(project)
    cache = Path(cache)
    tracks = {}
    track_hashes = {}
    manifest = read_json(project / "_subtitle732" / "manifest.json", {}) or {}
    if video.is_file() and manifest.get("source") == fingerprint(video):
        for kind in ("screen", "speech"):
            f = project / TRACK_FILES[kind][0]
            spec = manifest.get("tracks", {}).get(kind, {})
            if f.is_file() and spec.get("sha256") == digest(f):
                tracks[kind] = parse_subtitles(f.read_text(encoding="utf-8-sig"))
                track_hashes[kind] = spec["sha256"]

    original, target = raw["cues"], ready["cues"]
    key = signature([VERSION, raw.get("identity"), original, target, track_hashes,
                     opts.get("gemini_model"), opts.get("cloud_sub", False), sorted(approved)])
    saved = read_json(cache, {}) or {}
    stored = saved.get("items", {}) if saved.get("basis") == key else {}
    evidence = {}
    for c in original:
        evidence[str(c["id"])] = {
            kind: [{"start": x["start"], "end": x["end"], "text": x["text"]} for x in rows
                   if x["start"] < c["end"] and c["start"] < x["end"]]
            for kind, rows in tracks.items()
        }
    rows = []
    for a, b in zip(original, target):
        if any(a[prop] != b[prop] for prop in ("id", "start", "end")):
            raise ValueError("Mã hoặc mốc phụ đề không còn khớp bản nguồn.")
        rows.append(dict(b))
    if len(original) != len(target):
        raise ValueError("Số cue Việt không khớp bản gốc.")
    def matching_tracks(cid, candidate):
        return {
            kind for kind, vals in evidence.get(str(cid), {}).items()
            if any(tokens(x["text"]) == tokens(candidate) for x in vals)
        }

    def validated_change(row, candidate, reason):
        return reason == "SUB_SEMANTICS_NOT_CHECKED" and matching_tracks(row["id"], candidate) == {"screen", "speech"}

    pending = [r for r in rows if str(r["id"]) not in stored or stored[str(r["id"])].get("status") != "PASS"]
    patches = {}
    cloud_error = None
    if pending and opts.get("cloud_sub") and opts.get("translation") in ("gemini", "auto"):
        # Each pending ID is evaluated in context; immutable raw cues are never saved from here.
        try:
            response, _, _ = polish_with_gemini(
                rows, dict(opts, ocr_preclean=False, safe_polish764=True, evidence_guard764=validated_change), project, stop, cb,
                only_cues={cue_key(r) for r in pending}, on_verified=patches.update,
            )
            patches.update(response)
        except ValueError as exc:
            cloud_error = exc
    for row in rows:
        cid = str(row["id"])
        old = stored.get(cid) or {}
        if old.get("status") == "PASS":
            row.update(source=old["text"], text=old["text"])
            continue
        orig = str(row.get("original") or row["source"])
        candidate = patches.get(cue_key(row), row["source"])
        guard = guard_vi(orig, candidate, ready.get("names744", ())) if not foreign(orig) else "SUB_TRANSLATION_REVIEW"
        overlaps = evidence.get(cid, {})
        same = matching_tracks(cid, candidate)
        manual = cid in approved
        supported = guard in ("TEXT_ONLY", "SUB_SEMANTICS_NOT_CHECKED") and same == {"screen", "speech"}
        status = "PASS" if manual or supported else "NOT_CHECKED"
        if status == "PASS":
            row.update(source=candidate, text=candidate)
        stored[cid] = {"status": status, "text": row["text"], "reason": guard,
                       "cue_id": cid, "refs": overlaps, "verified_by": "manual" if manual else "cross-track" if supported else None}
    counts = {k: sum(x["status"] == k for x in stored.values()) for k in ("PASS", "NOT_CHECKED")}
    report = {"version": VERSION, "basis": key, "items": stored, "counts": counts,
              "output_hash": signature(rows), "status": "PASS" if rows and counts["PASS"] == len(rows) else "NOT_CHECKED"}
    if cloud_error is not None:
        from providers742 import Limit743
        report["wait"] = "GEMINI_QUOTA" if isinstance(cloud_error, Limit743) or re.search(r"\b429\b|RESOURCE_EXHAUSTED", str(cloud_error), re.I) else "GEMINI_UNAVAILABLE"
        report["retry_after"] = getattr(cloud_error, "retry_after", None)
        report["quota_scope"] = getattr(cloud_error, "scope", "unknown")
    atomic_json(cache, report)
    if cloud_error is not None:
        raise cloud_error
    return dict(ready, cues=rows, subtitle_gate764={k: v for k, v in report.items() if k != "items"})
