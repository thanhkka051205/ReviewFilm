"""Reader-facing A–D handoff. Only the final WAV timeline may produce timed subtitles."""

import csv
from review_prompt import LABELS

HEADER = [
    "Mã câu",
    "Lời đọc nguyên văn",
    "Tệp hoặc tập",
    "Mã cảnh",
    "Vào nguồn",
    "Ra nguồn",
    "Vào review",
    "Ra review",
    "Mốc review",
    "Hình cần thấy",
    "Từ khóa đổi hình",
    "Âm thanh gợi ý",
    "Nghỉ (ms)",
    "Đối chiếu",
    "Người xuất hiện",
    "Hệ quả",
]


def stamp(sec):
    h, ms = divmod(max(0, round(float(sec) * 1000)), 3600000)
    m, ms = divmod(ms, 60000)
    return f"{h:02d}:{m:02d}:{ms // 1000:02d}.{ms % 1000:03d}"


def parse_stamp(value):
    h, m, s = value.split(":")
    return 3600 * int(h) + 60 * int(m) + float(s)


def clean(value):
    return " ".join(str(value or "").split())


def write_rows(path, rows):
    # Keep external text from being executed as an Excel formula.
    def cell(v):
        value = clean(v) if isinstance(v, str) else v
        return "'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        for row in rows:
            writer.writerow([cell(v) for v in row])


def document_paths(base):
    return [
        base.with_suffix(".txt"),
        base.with_name(base.stem + "_B_Bang_dung.csv"),
        base.with_name(base.stem + "_C_Kiem_tra.txt"),
    ]


def existing_documents(base):
    return [str(p) for p in document_paths(base) if p.exists()]


def prose(script):
    groups = {}
    for line in script.segments:
        key = line.editorial.get("paragraph", line.segment_id)
        groups.setdefault(key, []).append(clean(line.narration_text))
    return "\n\n".join(" ".join(group) for group in groups.values())


def checked_parts(parent, language):
    from script_generator import editorial_details

    ed = parent.editorial
    if ed.get("parts") and ed.get("original") == parent.narration_text:
        return editorial_details(ed, parent.narration_text, parent.clip_indices, language).get("parts", [])
    return []


def units(parent, language):
    """Provide the same text and per-shot identifiers for drafting, speech and final handoff."""
    from review_timeline import _phrases
    from script_generator import _sanitize_for_tts_and_platform
    from tts_omnivoice import _split_sentences_for_pacing

    text = _sanitize_for_tts_and_platform(parent.narration_text, language)
    info = dict(parent.editorial) if parent.editorial.get("original", text) == text else {}
    parts = checked_parts(parent, language)
    info.pop("parts", None)
    info.pop("original", None)
    info["paragraph"] = parent.segment_id
    if info.get("event729"):
        # A whole story beat is spoken in one continuous take. Its source
        # window may contain several natural shot changes.
        yield text, parent.clip_indices, {**info,"sentence_code":f"{parent.segment_id}.1"}, parent.pause_ms
        return
    if parts:
        for n, part in enumerate(parts):
            yield (
                part["text"],
                [part["clip_index"]],
                {
                    **info,
                    **{k: v for k, v in part.items() if v and k not in ("text", "clip_index", "pause_ms")},
                    "sentence_code": f"{parent.segment_id}.1",
                },
                parent.pause_ms if n == len(parts) - 1 else part["pause_ms"],
            )
    else:
        for index, sentence in enumerate(_split_sentences_for_pacing(text), 1):
            phrases = _phrases(sentence)
            for pos, line in enumerate(phrases):
                yield (
                    line,
                    parent.clip_indices,
                    {**info, "sentence_code": f"{parent.segment_id}.{index}"},
                    parent.pause_ms if pos == len(phrases) - 1 else 0,
                )


def deliver_documents(base, script, evidence, *, source="", timeline=None, spans=None):
    a, b, c = document_paths(base)
    a.parent.mkdir(parents=True, exist_ok=True)
    notes = script.notes
    episode = notes.get("episode")
    source = source or notes.get("source", "") or script.movie_title
    if episode:
        source = f"Tập {episode} · {source}"
    genre = ", ".join(dict.fromkeys(notes.get("genres") or [])) or LABELS.get(
        script.content_type, script.content_type
    )
    timing = "Đã đo theo lời đọc và khung hình" if timeline else "Dự kiến · chưa căn giờ"
    checks = [f"Thể loại · {genre}", f"Nguồn · {source}", timing]
    if notes.get("question"):
        checks.append("Câu hỏi xuyên suốt · " + clean(notes["question"]))
    if not timeline:
        checks.append("Duyệt lời trước khi thu. Chưa xuất SRT vì chưa có âm thanh cuối.")
    if all(k in notes for k in ("scene_count", "visual_count", "dialogue_count")):
        checks.append(
            f"Cảnh có mô tả hình từ khung mẫu · {notes['visual_count']}/{notes['scene_count']}. Cảnh có ngữ cảnh thoại · {notes['dialogue_count']}/{notes['scene_count']}."
        )
    checks.extend(["", "Tên và cách gọi"])
    people = notes.get("roster", []) + notes.get("cast", [])
    for person in people:
        checks.append(
            " · ".join(
                label + clean(person.get(key))
                for key, label in [
                    ("name", ""),
                    ("role", ""),
                    ("aliases", "Tên khác "),
                    ("address", "Xưng hô "),
                    ("pronunciation", "Cách đọc "),
                    ("evidence", "Căn cứ "),
                ]
                if person.get(key)
            )
        )
    if not people:
        checks.append("Chưa có danh sách tên được đối chiếu. Kiểm tra với thoại và phụ đề phim.")
    checks.extend(["", "Chi tiết cần đối chiếu"])
    issues = list(notes.get("checks", []))
    issues.extend("Chưa giải quyết · " + clean(item) for item in notes.get("open_threads", []))
    rows = []

    def row(words, ids, info, pause, cut=None, span=None):
        code = info.get("sentence_code", str(cut.sentence_id) if cut else "—")
        cams = [evidence.get(str(n), {}) for n in ids]
        visuals = " / ".join(
            clean(item.get("visual_description")) for item in cams if item.get("visual_description")
        )
        verified = cut and (cut.approved or (cut.match.startswith("AI ·") and visuals))
        origin = "chưa xác minh"
        end = origin
        if cut:
            if verified:
                origin, end = stamp(cut.source_in), stamp(cut.source_out)
            else:
                origin += " · đề xuất " + stamp(cut.source_in)
                end += " · đề xuất " + stamp(cut.source_out)
        elif cams and all(
            isinstance(x.get("source_in"), (float, int)) and isinstance(x.get("source_out"), (float, int))
            for x in cams
        ):
            prefix = "Ứng viên " if visuals else "chưa xác minh · ứng viên "
            origin = prefix + stamp(cams[0]["source_in"])
            end = prefix + stamp(cams[-1]["source_out"])
        label = cut.match if cut else ("Duyệt cảnh ứng viên" if visuals else "Chưa xác minh hình")
        if (not visuals and not (cut and cut.approved)) or (cut and not verified):
            issues.append(f"Câu {code} · {label} · {words}")
        if cut and cut.shots:
            label += " · Góc nguồn: " + " | ".join(stamp(a)+"–"+stamp(b) for a,b in cut.shots)
        if cut and not ids:
            label += " · chọn mốc trực tiếp"
        keyword = clean(info.get("pivot"))
        if keyword.casefold() not in words.casefold():
            keyword = ""
        display = clean(info.get("visible")) if visuals else ""
        rows.append(
            [
                code,
                words,
                source,
                ", ".join(map(str, ids)) or "Thủ công",
                origin,
                end,
                stamp(span[0]) if span else "chưa căn giờ",
                stamp(span[1]) if span else "chưa căn giờ",
                timing,
                display or visuals or "chưa xác minh",
                keyword,
                info.get("sound") or "Lời kể",
                pause,
                label,
                info.get("people", ""),
                info.get("consequence", ""),
            ]
        )

    if timeline:
        if len(script.segments) != len(timeline.cuts) or len(timeline.cuts) != len(spans):
            raise ValueError("Thiếu mốc dựng cho một số câu.")
        for line, cut, span in zip(script.segments, timeline.cuts, spans):
            row(
                line.narration_text,
                [cut.clip_id] if cut.clip_id is not None else [],
                line.editorial,
                line.pause_ms,
                cut,
                span,
            )
        checks.append("Các mốc đầu, giữa và cuối đã được tính từ giọng đọc. Kiểm tra lại hành động ở các mốc này.")
        for i in sorted({0, len(spans) // 2, len(spans) - 1}):
            checks.append(f"{rows[i][0]} · {rows[i][6]} – {rows[i][7]}")
    else:
        for line in script.segments:
            for args in units(line, script.language):
                row(*args)
    if not rows:
        raise ValueError("Chưa có lời đọc.")
    text = prose(script)
    if clean(text) != clean(" ".join(r[1] for r in rows)):
        if timeline:
            raise ValueError("Lời đọc và bảng dựng khác nhau. Kiểm tra phần lời vừa sửa.")
        text = "\n\n".join(" ".join(part for part, *_ in units(seg, script.language)) for seg in script.segments)
        issues.append("Có ký tự được đổi sang cách đọc thành tiếng. Duyệt lại phần A trước khi tạo giọng.")
    checks.extend(
        list(dict.fromkeys(issues)) or ["Chưa có cảnh báo. Nên nghe lại lời kể và so sánh với phim trước khi đăng."]
    )
    a.write_text(text, encoding="utf-8")
    write_rows(b, rows)
    c.write_text("\n".join(checks) + "\n", encoding="utf-8")
    return [str(a), str(b), str(c)]


def series_documents(output, episodes, durations, *, episode_numbers=None):
    _, b, c = document_paths(output)
    cursor = 0.0
    rows = []
    checks = []
    for pos, ((movie, _), duration) in enumerate(zip(episodes, durations), 1):
        idx = episode_numbers[pos-1] if episode_numbers else pos
        _, table, report = document_paths(movie)
        if not (table.exists() and report.exists()):
            return []
        with table.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                row[0] = f"T{idx}." + row[0]
                for k in [6, 7]:
                    row[k] = stamp(cursor + min(duration, parse_stamp(row[k])))
                rows.append(row)
        checks.append(f"Tập {idx} · bắt đầu {stamp(cursor)}\n" + report.read_text(encoding="utf-8"))
        cursor += duration
    write_rows(b, rows)
    c.write_text("\n\n".join(checks), encoding="utf-8")
    return [str(b), str(c)]
