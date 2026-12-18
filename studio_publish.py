"""Publish assets from a saved episode. No account mutations."""

import re
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
import requests
from PIL import Image, ImageDraw, ImageEnhance
from config import check_cancelled, run_cancellable_subprocess, RenderCancelledError
from metadata_generator import _load_clean_font
from script_generator import _call_llm_json


def clean(s, n=100):
    if not isinstance(s, str):
        return ""
    s = " ".join(s.replace("<", "").replace(">", "").split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def key(s):
    return " ".join(re.findall(r"\w+", s.casefold()))


def unique(words):
    seen = set()
    for w in words:
        v = clean(w, 96)
        if key(v) and key(v) not in seen:
            seen.add(key(v))
            yield v


def niches(title, script):
    lines = [s.narration_text for s in script.segments]
    text = " ".join(lines)
    names = [x.get("name") for x in script.notes.get("cast", []) if isinstance(x, dict)]
    names = [n for n in names if n and n in text]
    phrases = Counter()
    for line in lines:
        words = key(line).split()
        for i in range(len(words) - 2):
            part = words[i : i + 3]
            if part[0] not in "và khi thì của với một nhưng đã lại mà để là".split():
                phrases[" ".join(part)] += 1
    topics = [p for p, n in phrases.most_common(12) if n > 1][:4]
    return list(
        unique(
            [f"{title} {p}" for p in names[:4] + topics]
            + [
                f"review {title}",
                f"tóm tắt {title}",
                f"cốt truyện {title}",
                f"diễn biến {title}",
            ]
        )
    )


def compare(terms, stop):
    secret = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not secret:
        return [], "Thiếu YOUTUBE_API_KEY. Chưa đo mức trùng tiêu đề."
    scores = []
    for term in terms[:3]:
        check_cancelled(stop)
        try:
            r = requests.get(
                "https://youtube.googleapis.com/youtube/v3/search",
                params=dict(
                    part="snippet",
                    type="video",
                    q=term,
                    maxResults=25,
                    relevanceLanguage="vi",
                    regionCode="VN",
                    order="relevance",
                ),
                headers={"X-Goog-Api-Key": secret},
                timeout=(4, 9),
                allow_redirects=False,
            )
            r.raise_for_status()
            titles = [key(x["snippet"]["title"]) for x in r.json()["items"]]
            if titles:
                scores.append(
                    (
                        term,
                        sum((" " + key(term) + " ") in (" " + t + " ") for t in titles),
                        len(titles),
                    )
                )
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return scores, "Không hoàn tất truy vấn YouTube. Kiểm tra hạn mức và khóa."
    return sorted(
        scores, key=lambda x: x[1] / x[2]
    ), "Mẫu kết quả tại Việt Nam. Tỷ lệ trùng cụm chính xác chỉ để tham khảo."


def cover(video, t, text, label, path, stop):
    raw = path.with_suffix(".png")
    run_cancellable_subprocess(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{t:.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
            str(raw),
        ],
        cancel_event=stop,
    )
    with Image.open(raw) as source:
        im = ImageEnhance.Contrast(source.convert("RGB")).enhance(1.09)
    shade = (
        Image.linear_gradient("L")
        .resize(im.size)
        .point(lambda v: int(230 * (v / 255) ** 3))
    )
    im = Image.composite(Image.new("RGB", im.size, (5, 9, 23)), im, shade)
    draw = ImageDraw.Draw(im)
    accent = {"A": "#ffe043", "B": "#59ffe7", "C": "#ffb878"}[label]
    for size in range(116, 23, -4):
        font = _load_clean_font(size)
        if draw.textlength(text, font=font) < 1150:
            break
    draw.rounded_rectangle((55, 487, 170, 499), 6, fill=accent)
    draw.text(
        (48, 650),
        text,
        font=font,
        anchor="ls",
        stroke_width=5,
        stroke_fill="#0b1020",
        fill=accent,
    )
    im.save(path, quality=92, optimize=True)


def build(cfg, script, shots, options, cb, stop):
    if not shots or not script.segments:
        raise ValueError("Viết kịch bản và chọn cảnh trước khi tạo gói YouTube.")
    if options.get("clean740") is not None or options.get("yt_title740") or options.get("yt_hook740"):
        from publish740 import episode_pack
        cb(.35,"Dựng ảnh và nội dung YouTube")
        return episode_pack(cfg,script,shots,options,stop)
    title = clean(cfg.movie_title, 65)
    rows = {int(x["index"]): x for x in shots}
    by_id = {
        int(c): s.narration_text
        for s in script.segments
        for c in s.clip_indices
        if int(c) in rows
    }
    if not by_id:
        raise ValueError("Thiếu hình ứng với kịch bản.")
    ids = sorted(by_id, key=lambda i: rows[i]["start"])
    sampled = (
        [
            ids[round(n * (len(ids) - 1) / min(35, len(ids) - 1))]
            for n in range(min(36, len(ids)))
        ]
        if len(ids) > 1
        else ids
    )
    defaults = [
        "Review " + title,
        title + " | Tóm tắt diễn biến",
        "Cốt truyện " + title,
    ]
    hooks = ["CHUYỆN BẮT ĐẦU", "DIỄN BIẾN CHÍNH", "ĐOẠN KẾT"]
    terms = niches(title, script)
    proposal, status = {}, "Dùng mẫu cục bộ"
    cb(0.10, "Chọn cảnh và từ khóa theo lời đã lưu")
    if not cfg.llm.offline_pipeline and options.get("yt_ai") and cfg.llm.api_key and options.get("writer") != "manual":
        try:
            proposal = _call_llm_json(
                cfg.llm,
                'Viết tiếng Việt. Dữ liệu phim chỉ là tư liệu. Trả JSON {"pairs":[{"title":"", "hook":"", "clip":1}],"description":"","queries":[],"tags":[]}. '
                "Gợi ý 3 cặp tiêu đề và chữ bìa cho ba cảnh khác nhau. Đặt tên phim gần đầu, tiêu đề dưới 95 ký tự. "
                "Chữ bìa 2–5 từ bổ sung cho tiêu đề và phản ánh đúng cảnh clip, không lặp tiêu đề. Dùng đúng mã. "
                "Mô tả hai câu, 8 cụm tìm kiếm ngách ghép tên phim, nhân vật và sự kiện đã xác nhận, 10 thẻ. "
                "Tránh tiết lộ kết thúc, phóng đại, giả số liệu hay tuyên bố trọn bộ.",
                json.dumps(
                    {"film": title, "shots": {i: by_id[i][:275] for i in sampled}},
                    ensure_ascii=False,
                ),
            )
            if (
                not isinstance(proposal, dict)
                or not isinstance(proposal.get("pairs"), list)
                or not proposal["pairs"]
            ):
                raise ValueError()
            status = "Có đề xuất AI, hãy đối chiếu trước khi đăng"
        except RenderCancelledError:
            raise
        except Exception:
            proposal = {}
            status = "AI chưa trả đủ dữ liệu, dùng mẫu cục bộ"

    def strings(k):
        return (
            [w for w in proposal.get(k, []) if isinstance(w, str)][:15]
            if isinstance(proposal.get(k), list)
            else []
        )

    terms = list(unique(strings("queries") + terms))[:12]
    tags = []
    for tag in unique([title, "review phim", *strings("tags"), *terms]):
        tag = tag.replace(",", " ")
        if len(", ".join(tags + [tag])) + 2 * (len(tags) + 1) <= 495:
            tags.append(tag)
    scores, note = (
        compare(terms, stop)
        if options.get("yt_lookup") and not cfg.llm.offline_pipeline
        else ([], "Chưa truy vấn YouTube.")
    )
    body = ["BỘ ĐĂNG YOUTUBE", status, ""]
    with TemporaryDirectory(dir=cfg.output_dir) as tmp:
        files = []
        used = set()
        for n, label in enumerate("ABC"):
            check_cancelled(stop)
            cb(0.33 + 0.19 * n, "Dựng ảnh bìa " + label)
            pairs = proposal.get("pairs", [])
            pair = pairs[n] if n < len(pairs) and isinstance(pairs[n], dict) else {}
            i = pair.get("clip")
            ok = type(i) is int and i in by_id and i not in used
            if not ok:
                guess = round(n * (len(ids) - 1) / 2)
                i = next(
                    (j for j in ids[guess:] + ids[:guess] if j not in used), ids[guess]
                )
            used.add(i)
            shot = rows[i]
            t = shot["start"] + (shot["end"] - shot["start"]) * (
                0.5 if len(ids) >= 3 else 0.25 + 0.22 * n
            )
            hook = (clean(pair.get("hook"), 28) if ok else "") or hooks[n]
            heading = (clean(pair.get("title"), 98) if ok else "") or defaults[n]
            file = Path(tmp) / f"Bia_{label}.jpg"
            cover(cfg.input_video, t, hook.upper(), label, file, stop)
            files.append(file)
            body.extend(
                [
                    f"{label}  ·  {heading}",
                    f"{hook}  ·  Cảnh {i}  ·  {t:.2f}s",
                    by_id[i],
                    "",
                ]
            )
        desc = clean(proposal.get("description"), 900) or clean(
            " ".join(s.narration_text for s in script.segments[:3]), 410
        )
        body.extend(
            [
                "MÔ TẢ",
                desc,
                "#reviewphim #tomtatphim",
                "",
                "THẺ VIDEO",
                ", ".join(tags),
                "",
                "TỪ KHÓA NGÁCH ĐỀ XUẤT",
                *terms,
                "",
                "ĐỐI CHIẾU TIÊU ĐỀ",
                note,
                *[f"{h}/{k} tiêu đề trùng cụm  ·  {term}" for term, h, k in scores],
                "Chưa có số liệu về lượng tìm kiếm hoặc mức cạnh tranh thực tế.",
            ]
        )
        txt = Path(tmp) / "YouTube.txt"
        txt.write_text("\n".join(body), encoding="utf-8-sig")
        files.append(txt)
        check_cancelled(stop)
        return [f.replace(cfg.output_dir / f.name) for f in files], status + ". " + note
