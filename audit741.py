"""Conservative source-clock QA. A suggestion is not a deletion."""

import re, math, unicodedata
import numpy as np
from subtitle_wrap763 import caption_layout_fits
from config import check_cancelled, run_cancellable_subprocess, RenderCancelledError
from cleanup740 import (
    TAIL,
    LABEL,
    MUSIC,
    CREDIT,
    mark,
    line,
    merge,
    chapter_zones,
    is_confirmed_intro,
    repeated_preview,
    overlap,
)

FOREIGN = re.compile(r"[\u0370-\u052f\u0600-\u06ff\u0900-\u0fff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
VI = re.compile(r"[ăâđêôơưạ-ỹ]", re.I)
AD = re.compile(
    r"\b(subscribe|đăng k[ýí] kênh|nhấn chuông|quảng cáo|tài trợ bởi|theo dõi kênh|logo|sponsored by)\b|https?://",
    re.I,
)
EN = re.compile(
    r"\b(the|thanks?|you|subscribe|your|hello|follow|watch|coming|please|and|what|www|this|next|episode|advertisement)\b",
    re.I,
)
STORY = re.compile(
    r"\b(phát hiện|bí mật|sự thật|đột nhiên|bất ngờ|quyết định|cứu|lời hứa|hóa ra|không ngờ)\b", re.I
)


def norm(t):
    return re.sub(r"\W+", "", unicodedata.normalize("NFC", t).casefold())


def looks_vi(rows):
    return sum(bool(VI.search(line(r))) for r in rows) >= max(1, len(rows) * 0.32)


def flags(text, sec, vietnamese=True):
    raw = text.strip()
    a = []
    if not raw or "�" in raw or re.search(r"(Ã.|áº|á»|\x00|ï¿½)", raw):
        a.append("Ký tự lỗi hoặc trống")
    if vietnamese and (
        FOREIGN.search(raw) or EN.search(raw) or (not VI.search(raw) and len(raw.split()) >= 5)
    ):
        a.append("Có thể lẫn ngoại ngữ hoặc tên riêng")
    if len(raw.split()) <= 1 and sec <= 1.25:
        a.append("Thoại một từ rất ngắn (kiểm tra ngữ cảnh, không tự cắt)")
    if sec < 0.36 or len(" ".join(raw.split())) / max(0.01, sec) > 23:
        a.append("Khó đọc kịp")
    if sec > 12 or not caption_layout_fits(raw):
        a.append("Câu dài, xem lại ngắt dòng")
    if re.fullmatch(r"[\W\d_]+", raw):
        a.append("Dòng rời rạc")
    return a


def spans_after(total, zones):
    pos = 0.0
    for a, b in merge(zones):
        if a > pos + 0.001:
            yield (pos, a)
        pos = max(pos, b)
    if total > pos + 0.001:
        yield (pos, total)


def validate_zones(data, duration):
    if not isinstance(data, list) or len(data) > 5000:
        raise ValueError("Danh sách cắt không hợp lệ.")
    values = []
    for part in data:
        a, b = float(part[0]), float(part[1])
        if not 0 <= a < b <= duration + 0.001:
            raise ValueError("Mốc cắt ngoài phim hoặc đảo chiều.")
        values.append([round(a, 3), round(min(b, duration), 3)])
    z = merge(values)
    if not list(spans_after(duration, z)):
        raise ValueError("Đã loại toàn bộ video.")
    return z


def filtered(rows, total, zones):
    out = []
    spans = list(spans_after(total, zones))
    for row in rows:
        a, b = row["start"], row["end"]
        choices = [(max(a, x), min(b, y)) for x, y in spans if x < b and y > a]
        if choices:
            x, y = max(choices, key=lambda t: t[1] - t[0])
            if y - x >= 0.04:
                out.append(dict(row, start=x, end=y))
    if not out:
        raise ValueError("Không còn phụ đề sau khi cắt. Kiểm tra vùng đã chọn.")
    return out


def inspect_boundary(video, a, b, duration, track, stop):
    """Measure visual delta before/inside/after, plus short-window audio energy."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    frames = []
    facts = []
    try:
        for t in (a - 0.4, (a + b) / 2, b + 0.4):
            check_cancelled(stop)
            cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * min(max(t, 0), max(0, duration - 0.1)))
            ok, im = cap.read()
            if ok:
                frames.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (48, 27)).astype("float32"))
    finally:
        cap.release()
    if len(frames) == 3:
        diff = max(float(np.abs(x - y).mean()) for x, y in zip(frames, frames[1:]))
        facts.append("Đổi hình rõ" if diff > 40 else "Hình ít đổi" if diff < 12 else "Chuyển hình vừa")
        if frames[1].mean() < 15:
            facts.append("Khung tối")
    else:
        facts.append("Chưa đọc đủ hình")
    try:
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "1",
            "-ss",
            str(max(0, a - 0.6)),
            "-i",
            str(video),
            "-map",
            f"0:a:{track}",
            "-t",
            str(min(b - a + 1.2, 6)),
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "f32le",
            "-",
        ]
        buf = run_cancellable_subprocess(cmd, cancel_event=stop, timeout=20).stdout
        arr = np.frombuffer(buf, dtype="<f4")
        if len(arr):
            power = [np.sqrt(np.mean(z * z)) for z in np.array_split(arr, 3) if len(z)]
            facts.append(
                "Âm gần im lặng"
                if max(power) < 0.004
                else "Mức âm thay đổi rõ" if min(power) < max(power) * 0.2 else "Có âm thanh"
            )
        else:
            facts.append("Thiếu âm thanh")
    except RenderCancelledError:
        raise
    except Exception:
        facts.append("Chưa đo được âm")
    return facts


def audit(rows, duration, lang="auto", neighbors=([], []), chapters=(), music=(), review=True, observe=None):
    vi = lang == "vi" or (lang == "auto" and looks_vi(rows))
    prev, nxt = [{norm(line(c)) for c in seq if len(norm(line(c))) >= 12} for seq in neighbors]
    issues = []
    candidates = []
    tail = False
    edge = min(245, duration * 0.28)

    def infer_zone_type(why_text, start_t, end_t):
        w = why_text.lower()
        if "sau nhãn kết" in w or "hậu danh đề" in w or "kết mở" in w:
            return "post_credit"
        if "tập sau" in w or "giới thiệu tập tiếp" in w or "trailer" in w:
            return "preview"
        if "nhắc lại" in w or "tóm tắt" in w:
            return "recap"
        if "quảng cáo" in w or "logo" in w or "kêu gọi" in w:
            return "ad"
        if "danh đề" in w or "credit" in w or "nhạc" in w:
            return "credit"
        if "không có sub" in w:
            return "silence_head" if start_t < 1.0 else "silence_tail"
        if "chương" in w:
            return "chapter"
        if "15 câu" in w or "mở đầu" in w:
            return "intro"
        return "suspect_sub"

    def proposal(a, b, why, level="Thấp", auto=False, context="", key=None, zone_type=None):
        a, b = max(0.0, round(a, 3)), min(duration, round(b, 3))
        if b <= a:
            return
        candidates.append(
            dict(
                start=a,
                end=b,
                reason=why,
                confidence=level,
                cut=bool(auto and review),
                context=context,
                index=key,
                signals=[],
                zone_type=zone_type or infer_zone_type(why, a, b),
            )
        )

    for i, r in enumerate(rows):
        a, b = r["start"], r["end"]
        t = mark(line(r))
        key = norm(t)
        if not 0 <= a < b <= duration + 0.051:
            raise ValueError(f"Câu {i+1} không khớp thời lượng phim.")
        warn = flags(line(r), b - a, vi)
        if i and a < rows[i - 1]["end"] - 0.001:
            warn.append("Chồng mốc hoặc sai thứ tự")
        if i and key and key == norm(line(rows[i - 1])):
            warn.append("Lặp lời liền kề")
        if (
            i >= 2
            and all(len(line(x).split()) <= 1 and x["end"] - x["start"] <= 1.3 for x in rows[i - 2 : i + 1])
            and a - rows[i - 2]["start"] < 6
        ):
            warn.append("Chuỗi lời rời rạc")
        if warn:
            issues.append(dict(index=i + 1, start=a, end=b, text=line(r), reason=" · ".join(warn)))
        context = " → ".join(line(x)[:95] for x in rows[max(0, i - 1) : i + 2])
        why = ""
        auto = False
        level = "Vừa"
        if (
            tail
            and re.fullmatch(r"Thông tin tập sau|次は|trong tập sau", t, re.I)
            and a - rows[i - 1]["end"] <= 2
        ):
            why = "Dòng giới thiệu nối tiếp nhãn tập sau"
            level = "Cao"
            auto = True
        elif TAIL.match(t):
            why = "Nhãn giới thiệu tập sau, giới hạn theo dòng"
            tail = True
            auto = bool(
                re.fullmatch(
                    r"次回予告|下集预告|next episode preview|giới thiệu tập sau|xem trước tập sau", t, re.I
                )
                and a >= duration - edge
            )
        elif AD.search(t):
            why = "Có dấu hiệu quảng cáo, logo hoặc kêu gọi theo dõi"
        elif MUSIC.fullmatch(t) or CREDIT.match(t) or LABEL.fullmatch(t):
            why = "Nhãn nhạc, intro, danh đề hoặc tóm tắt"
            marked = bool(re.search(r"[\[【(♪♫]", line(r)))
            auto = bool(
                (marked and re.fullmatch(r"nhạc|music|音楽|片尾曲|credits", t, re.I))
                or (
                    (a < edge or b >= duration - edge)
                    and re.fullmatch(r"ending credits|opening theme|end credits", t, re.I)
                )
            )
            if a > duration - edge:
                tail = True
        elif tail:
            why = "Có lời sau nhãn kết, có thể là cảnh bổ sung. Ưu tiên giữ"
            level = "Thấp"
            if key in nxt:
                why += " · trùng thoại tập sau"
            tail = False
        elif key in prev and a < edge:
            why = "Trùng thoại tập trước, kiểm tra đoạn nhắc lại"
        elif key in nxt and a > duration - edge:
            why = "Trùng thoại tập tiếp, có thể là kết mở"
        elif warn and (a <= edge or b >= duration - edge):
            why = " · ".join(warn)
            level = "Thấp"
        if why:
            if STORY.search(context):
                why += " · gần tình tiết chính"
            proposal(a, b, why, "Cao" if auto else level, auto, context, i + 1)
    if is_confirmed_intro([dict(r,source=r.get("original") or line(r)) for r in rows]):
        proposal(0, rows[14]["end"], "Đã xác nhận 15 câu theo mẫu 278 câu", "Cao", True)
    for a, b, reason in repeated_preview(rows, duration):
        proposal(a, b, reason, "Vừa", False)
    for a, b, reason in [*chapters, *music]:
        inside = [mark(line(c)) for c in rows if c["start"] < b and c["end"] > a]
        speech = any(
            not (MUSIC.fullmatch(t) or CREDIT.match(t) or LABEL.fullmatch(t) or TAIL.match(t)) for t in inside
        )
        supported = any(x < b and a < y for x, y, _ in music) and any(x < b and a < y for x, y, _ in chapters)
        auto = supported and not speech and not re.search("recap|previously|nhắc lại|tóm tắt", reason, re.I)
        proposal(
            a,
            b,
            reason
            + (
                " · có lời, ưu tiên giữ"
                if speech
                else " · cần xem hình" if not auto else " · khớp chương và nhạc"
            ),
            "Cao" if auto else "Vừa",
            auto,
        )
    if duration - rows[-1]["end"] >= 4:
        proposal(rows[-1]["end"], duration, "Còn hình sau câu cuối, kiểm tra kết mở và hậu danh đề", "Thấp")
    if rows[0]["start"] >= 4:
        proposal(0, rows[0]["start"], "Phần mở không có sub, kiểm tra cảnh dẫn nhập", "Thấp")
    candidates.sort(key=lambda c: (not c["cut"], c["confidence"] == "Thấp", -c["start"]))
    for k, c in enumerate(candidates):
        if observe and k < 12:
            c["signals"] = observe(c["start"], c["end"])
        if c["cut"] and c.get("index") and observe and (k >= 12 or "Chưa đọc đủ hình" in c["signals"]):
            c.update(cut=False, confidence="Vừa", reason=c["reason"] + " · cần xem hình trước khi loại")
        if c["cut"] and c.get("index"):
            if any(
                j + 1 != c["index"] and row["start"] < c["end"] and c["start"] < row["end"]
                for j, row in enumerate(rows)
            ):
                c.update(cut=False, confidence="Vừa", reason=c["reason"] + " · có thoại chồng mốc")
    candidates.sort(key=lambda x: x["start"])
    summary = dict(
        auto_cut=sum(1 for c in candidates if c["cut"]),
        review=sum(1 for c in candidates if not c["cut"]),
        post_credit=sum(1 for c in candidates if c.get("zone_type") == "post_credit"),
        preview=sum(1 for c in candidates if c.get("zone_type") == "preview"),
        intro_or_recap=sum(1 for c in candidates if c.get("zone_type") in ("intro", "recap")),
    )
    return dict(candidates=candidates, issues=issues, vi=vi, summary=summary)


def perform(video, rows, duration, opt, neighbors, stop, p):
    from music740 import music_regions

    track = int(opt["subtitle_audio_track"])
    music, note = (
        music_regions(video, duration, track, rows, stop, p) if opt["music"] else ([], "Tắt phân loại nhạc")
    )

    def obs(a, b):
        return inspect_boundary(video, a, b, duration, track, stop)

    report = audit(
        rows,
        duration,
        opt["source_language"],
        neighbors,
        chapter_zones(video, stop),
        music,
        opt["mode"] == "review",
        obs,
    )
    extra, pair_note = alignment(p, video, rows, opt["source_language"])
    report["issues"].extend(extra)
    report["note"] = note + " · " + pair_note
    return report


def alignment(p, video, rows, lang):
    """Read only signed existing ASR evidence. No hidden second transcription."""
    from subtitle732 import read_json, fingerprint, digest, TRACK_FILES, compare_tracks
    from script_generator import parse_srt_file
    from difflib import SequenceMatcher

    doc = read_json(p / "_subtitle732" / "manifest.json", {}) or {}
    if not doc or doc.get("source") != fingerprint(video):
        return [], "Chưa có track thoại để đối chiếu."
    track = doc.get("tracks", {}).get("speech", {})
    f = p / TRACK_FILES["speech"][0]
    if not f.is_file() or track.get("sha256") != digest(f):
        return [], "Chưa có track thoại cùng nguồn."
    speech = sorted(parse_srt_file(f), key=lambda c: c["start"])
    same = lang != "auto" and lang == track.get("language")
    alerts = []
    weak=[w for w in (track.get("asr_quality") or {}).get("warnings",[]) if w.get("status")=="word_low"]
    for i, (r, pair) in enumerate(zip(rows, compare_tracks(rows, speech)), 1):
        if MUSIC.fullmatch(mark(line(r))) or LABEL.fullmatch(mark(line(r))):
            continue
        doubt=[w for w in weak if w["end"]>r["start"] and w["start"]<r["end"]]
        if doubt:
            message=", ".join(f"{w['word']} ({w['confidence']:.0%})" for w in doubt[:5])
            alerts.append(dict(index=i,start=r["start"],end=r["end"],text=line(r),reason="Whisper chưa chắc · "+message))
        sample = " ".join(speech[n - 1]["text"] for n in pair["speech_ids"])
        if not sample or same and SequenceMatcher(None, norm(line(r)), norm(sample)).ratio() < 0.42:
            alerts.append(
                dict(
                    index=i,
                    start=r["start"],
                    end=r["end"],
                    text=line(r),
                    reason="Chưa khớp mốc thoại" if not sample else "Khác lời nghe · " + sample[:220],
                )
            )
    return alerts, (
        "Đã so mốc và chữ với bản nhận dạng cùng tiếng"
        if same
        else "Đã so mốc, khác ngôn ngữ hoặc chưa rõ tiếng."
    )
