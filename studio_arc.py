"""Keep bounded memory at block, act and episode levels."""

POV = {
    "story": "Kể ngôi ba, kết nối hành động với kết quả, nhấn vào quyết định làm đổi cục diện.",
    "character": "Kể ngôi ba bám theo nhân vật trọng tâm. Chỉ thuật điều nhân vật chứng kiến hoặc được kể lại. Không suy diễn nội tâm.",
    "mystery": "Lần theo manh mối theo thứ tự lộ diện. Phân biệt điều đã biết với nghi vấn. Không tiết lộ sớm đáp án.",
    "action": "Kể ngôi ba theo nhịp hành động, động tác, phản ứng, đối sách rồi hệ quả. Giảm nhịp ở chỗ nhân vật phải lựa chọn.",
}


def guidance(perspective, focus):
    return (
        " "
        + POV.get(perspective, POV["story"])
        + (
            " Tên nhân vật trọng tâm nằm trong focus. Chỉ theo tên đó khi có bằng chứng trong phim."
            if perspective == "character" and focus
            else ""
        )
        + (
            " Dùng prior_acts và lịch sử tập để giữ mạch, không lấy làm chứng cứ cho cảnh mới. "
            "Nếu là đầu tập tiếp theo, nối bằng hành động đang tiếp diễn, tránh kể lại tập trước. "
            "Cuối tập giữa giữ nguyên tình huống bỏ ngỏ, không dựng lời hứa cho tập sau."
        )
    )


def collapse(lines):
    if not lines:
        return ""
    return " ".join(
        lines[i][:185] for i in sorted({0, len(lines) // 2, len(lines) - 1})
    )


def acts(blocks):
    return [
        dict(
            first=g[0]["first"],
            last=g[-1]["last"],
            story=collapse([b["story"] for b in g]),
        )
        for i in range(0, len(blocks), 4)
        if (g := blocks[i : i + 4])
    ]


def episode(story, number):
    return dict(
        episode=number,
        story=collapse([s.narration_text for s in story.segments]),
        left_open=str(story.notes.get("open_threads") or "")[:180],
    )


def listen(engine, pcm, kwargs, progress, stop, window=600):
    """Decode long tracks in bounded windows. Assign each word to its midpoint window."""
    from config import check_cancelled
    from types import SimpleNamespace as Obj

    result = []
    rate = 16000
    width = rate * window
    detected = kwargs.get("language", "")
    for index in range(0, len(pcm), width):
        check_cancelled(stop)
        left = max(0, index - 2 * rate)
        right = min(len(pcm), index + width + 2 * rate)
        segments, info = engine.transcribe(pcm[left:right], **kwargs)
        if not detected:
            detected = getattr(info, "language", "") or ""
        offset = left / rate

        def belongs(item):
            midpoint = (item.start + item.end) * 0.5 + offset
            return index / rate <= midpoint < (index + width) / rate

        for seg in segments:
            check_cancelled(stop)
            words = getattr(seg, "words", None) or []
            chosen = [
                Obj(word=w.word, start=w.start + offset, end=w.end + offset)
                for w in words
                if belongs(w)
            ]
            if chosen or (not words and belongs(seg)):
                result.append(
                    Obj(
                        start=seg.start + offset,
                        end=seg.end + offset,
                        text=seg.text,
                        words=chosen,
                    )
                )
            if progress and len(result) % 5 == 1:
                progress(
                    0.45 + 0.39 * min(1, (seg.end + offset) * rate / len(pcm)),
                    f"Đã nghe đến giây {seg.end + offset:.0f}",
                )
    return result, detected
