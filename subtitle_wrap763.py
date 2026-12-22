"""Display-only Vietnamese caption wrapping; never retime or rewrite cues."""
import unicodedata

SRT_WIDTH = 42


def columns(text):
    return sum(
        0 if unicodedata.category(ch) in {"Mn", "Me", "Cf"}
        else 2 if unicodedata.east_asian_width(ch) in {"W", "F"}
        else 1
        for ch in text
    )


def wrap_caption(text, width=SRT_WIDTH):
    """Prefer at most two lines of whole words; don't discard text to fit."""
    cleaned = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    # Preserve explicitly marked speaker turns, including more than two speakers.
    if len(cleaned) > 1 and all(line.startswith(("- ", "– ", "— ")) for line in cleaned):
        return "\n".join(cleaned)
    words = text.split()
    single = " ".join(words)
    if len(words) < 2 or columns(single) <= width:
        return single
    sizes = [columns(word) for word in words]
    full = sum(sizes) + len(words) - 1
    left = 0
    best = None
    for i, size in enumerate(sizes[:-1], 1):
        left += size + (i > 1)
        right = full - left - 1
        score = (
            max(0, left - width) + max(0, right - width),
            max(0, max(left, right) - width),
            abs(left - right) - (3 if words[i - 1].endswith((".", ",", ":", ";", "!", "?", "…")) else 0),
            i,
        )
        if best is None or score < best:
            best = score
    i = best[-1]
    return " ".join(words[:i]) + "\n" + " ".join(words[i:])


def caption_layout_fits(text, width=SRT_WIDTH):
    lines = wrap_caption(text, width).splitlines()
    return len(lines) <= 2 and all(columns(line) <= width for line in lines)


def display_cues(cues, width=SRT_WIDTH):
    return [dict(cue, text=wrap_caption(cue["text"], width)) for cue in cues]
