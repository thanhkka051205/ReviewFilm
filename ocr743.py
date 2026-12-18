"""OCR-only recovery. Preserve original lines, never infer a video cut from a rejected detection."""

import re, unicodedata
from difflib import SequenceMatcher
from collections import Counter

CJK = re.compile("[ぁ-ヿ一-鿿가-힣]")
BAD = re.compile(r"[†‡£¬¿¡ƒ§_\\`|^~<>{}¢¤„‹›☐��]|[A-Za-z]\d+[A-Za-z]|(?:[^\w\s]){4,}")


def fold(s):
    return re.sub(
        r"[^a-z0-9ぁ-ヿ一-鿿가-힣]",
        "",
        "".join(
            c
            for c in unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
            if not unicodedata.combining(c)
        ),
    )


def bad_shape(s):
    raw = re.sub(r"\s", "", s)
    if not raw:
        return True
    if CJK.search(raw):
        return False
    words = re.findall(r"[^\W\d_]+", s)
    return (
        bool(BAD.search(s))
        or (len(words) >= 4 and sum(len(t) == 1 for t in words) > len(words) * 0.45)
        or (len(raw) > 5 and sum(not c.isalpha() for c in raw) > len(raw) * 0.37)
    )


def corrupt(rows):
    if len(rows) < 20:
        return False
    short = sum(float(c["end"]) - float(c["start"]) <= 0.76 for c in rows)
    bad = sum(bad_shape(c.get("source", c.get("text", ""))) for c in rows)
    return bad >= len(rows) * 0.15 and short >= len(rows) * 0.38


def clean(text, strict=False):
    from viet742 import vietnamese

    s = " ".join(unicodedata.normalize("NFC", text).split())
    if CJK.search(s):
        return s if not (len(s) > 6 and len(BAD.findall(s)) > 2) else ""
    s = re.sub(r"[‡£¿]+$", "?", s)
    s = re.sub(r"^[|,.:;!_–—\-\s]+|[\s|_\\`~]+$", "", s)
    if not s or not re.search(r"[^\W\d_]", s):
        return ""
    if bad_shape(s) and strict:
        # Take a complete legible clause after debris, never assemble words from different guesses.
        good = [
            a.strip(" -–—")
            for a in re.split(r"[¬~`|\\_ƒ„^¡¿»‹›®+©¤#*=<>$]|(?:[^\w\s]){4,}", s)
            if len(a.split()) >= 4 and vietnamese(a)
        ]
        if good:
            s = max(good, key=len)
    if bad_shape(s):
        return ""
    if strict:
        if re.search(
            r"[^\w\s.,?!…'’–—:()\-]|[A-Z]{3}|(?<!^)(?<![- ])(?<![.!?])[A-Z]|[a-zà-ỹ][A-ZÀĐ]|\b[b-df-hj-np-tv-zB-DF-HJ-NP-TV-Z]\b",
            s,
        ) or (
            len(s) < 3 and s.isascii() and s.lower() not in ("ba", "ma", "ai", "em", "an", "anh", "ta", "me")
        ):
            return ""
        if re.search(r"(?:[^\W\d_]\d|\d[^\W\d_])|[@/#=+$]|[a-z][A-Z]|[A-Z]{4,}|[A-Za-z]{13,}", s):
            return ""
        if not vietnamese(s) and not re.fullmatch(r"(?:[A-ZÀ-Ỹ][^\W\d_]{0,13}[- ]?){1,3}[.!?…]*", s):
            return ""
        if len(s.split()) >= 4 and not any(len(x) >= 3 for x in s.split()):
            return ""
        if re.search(r"\b\w\s+\w\s+\w\b|\s[,;]|[^\W\d_][.;,][^\W\d_]", s):
            return ""
    return s


def near(a, b):
    if a == b:
        return True
    x, y = fold(a), fold(b)
    if not x or re.findall(r"\d+", x) != re.findall(r"\d+", y):
        return False
    if x == y:
        return len(x) >= 3
    if min(len(x), len(y)) < 12:
        return False
    if any(
        (w in a.lower().split()) != (w in b.lower().split())
        for w in ("không", "chưa", "đừng", "đã", "chẳng", "đâu")
    ):
        return False
    return SequenceMatcher(None, x, y, autojunk=False).ratio() >= 0.88


def recover(rows, strict=False):
    out = []
    report = []
    group = []

    def flush():
        if not group:
            return
        freq = Counter(v for _, v, _ in group)

        def merit(t):
            c, s, _ = t
            return (
                freq[s],
                not bad_shape(c.get("source", c.get("text", ""))),
                float(c.get("confidence", 0)),
                s[-1:] in ".?!…",
                c["end"] - c["start"],
                len(s),
            )

        chosen, txt, _ = max(group, key=merit)
        row = dict(chosen, start=group[0][0]["start"], end=group[-1][0]["end"])
        row["source" if "source" in row else "text"] = txt
        out.append(row)
        report.append({"use": len(out), "inputs": [n for _, _, n in group], "text": txt})
        group.clear()

    for n, c in enumerate(rows, 1):
        original = c.get("source", c.get("text", ""))
        s = clean(original, strict)
        if not s:
            report.append({"review": n, "start": c["start"], "end": c["end"], "text": original})
            flush()
            continue
        if group and (
            abs(c["start"] - group[-1][0]["end"]) > 0.055
            or not near(group[0][1], s)
            or c["end"] - group[0][0]["start"] > 9
        ):
            flush()
        group.append((c, s, n))
    flush()
    return out, report


def isolate(image, mask, stats, labels):
    """Find aligned glyph baselines. Use only components on the selected line(s)."""
    import cv2, numpy as np

    h, w = mask.shape
    x, y, sw, sh, area = stats.T
    valid = (
        (sh >= max(6, w * 0.010))
        & (sh < w * 0.088)
        & (sw < w * 0.098)
        & (area > 7)
        & (area < 0.003 * w * w)
        & (sw < sh * 2.6)
    )
    valid[0] = False
    if not valid.any():
        return
    baseline = y + sh
    hist = np.bincount(baseline[valid], minlength=h + 1)
    tol = max(3, w // 155)
    peaks = np.convolve(hist, np.ones(tol * 2 + 1), mode="same")
    candidates = []
    for _ in range(6):
        b = int(peaks.argmax())
        if peaks[b] < 2:
            break
        peaks[max(0, b - 2 * tol) : b + 2 * tol + 1] = 0
        ids = np.where(valid & (abs(baseline - b) <= tol))[0]
        b = int(np.median(baseline[ids]))
        height = np.median(sh[ids])
        ids = ids[(sh[ids] > 0.45 * height) & (sh[ids] < 1.75 * height)]
        if len(ids) < 2:
            continue
        ids = ids[np.argsort(x[ids])]
        for run in np.split(
            ids, np.where(x[ids[1:]] - (x + sw)[ids[:-1]] > max(0.042 * w, 1.9 * height))[0] + 1
        ):
            if len(run) < 2:
                continue
            l = int(min(x[run]))
            r = int(max((x + sw)[run]))
            center = abs((r + l) / w - 1)
            if center > 0.61 or (r - l) < w * 0.022:
                continue
            value = len(run) * (1.25 - center) + b / h
            candidates.append((value, l, r, b, height))
    if not candidates:
        return
    _, l, r, b, size = max(candidates)
    if len(candidates) > 1:
        for score, left, right, base, ht in sorted(candidates, reverse=True):
            if 0.85 * size < abs(base - b) < 2.25 * size and 0.7 < ht / size < 1.45 and score > 3:
                break
        else:
            base = b
    else:
        base = b
    if base != b:
        l = min(l, left)
        r = max(r, right)
    # Descenders (y, g), dots and accents do not necessarily share the dominant baseline.
    letters = (
        valid
        & (sh > size * 0.38)
        & (sh < 1.95 * size)
        & (abs(baseline - b) < 0.65 * size)
        & (abs(y + sh / 2 - (b - size * 0.52)) < 0.64 * size)
    )
    for _ in range(4):
        close = letters & (x <= r + size * 1.4) & (x + sw >= l - size * 1.4)
        if not close.any():
            break
        l = min(l, int(x[close].min()))
        r = max(r, int((x + sw)[close].max()))
    l = max(0, int(l - size * 0.78))
    r = min(w, int(r + size * 0.78))
    a = max(0, int(min(b, base) - size * 2.06))
    z = min(h, int(max(b, base) + size * 0.76))
    keep = (
        (sh < size * 1.95)
        & (sw < size * 2.95)
        & (area > 1)
        & (x >= l)
        & (x + sw <= r)
        & (y >= a)
        & (y + sh <= z)
    )
    keep[0] = False
    return cv2.copyMakeBorder(
        (~keep[labels[a:z, l:r]]).astype("uint8") * 255, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255
    )
