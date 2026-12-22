"""Cache dependencies for Studio's generated ASS overlay; never rewrite the subtitle."""
import hashlib
import re

FORMAT = "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
CLOCK = re.compile(r"(\d{1,3}):([0-5]\d):([0-5]\d)\.(\d\d)")


def _centiseconds(value):
    match = CLOCK.fullmatch(value)
    if not match:
        raise ValueError("Unknown ASS timestamp")
    hours, minutes, seconds, fraction = map(int, match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 100 + fraction


def dependencies(path):
    """Return (global/style header hash, ordered events), else hash the entire file."""
    raw = path.read_bytes()
    full = hashlib.sha256(raw).hexdigest()
    try:
        lines = raw.decode("utf-8-sig").splitlines()
        marker = lines.index("[Events]")
        if lines[marker + 1] != FORMAT:
            return full, None
        header = "\n".join(lines[:marker + 2])
        parsed = []
        for line in lines[marker + 2:]:
            if not line:
                continue
            fields = line.split(",", 9)
            # Recognize only the renderer's generated format. Unknown scripts (including
            # effect overrides or non-standard event fields) invalidate all groups.
            if (len(fields) != 10 or fields[0] != "Dialogue: 0"
                    or fields[3:9] != ["Default", "", "0", "0", "0", ""]
                    or any(c in fields[9].replace(r"\N", "") for c in "{}\\")):
                return full, None
            start = _centiseconds(fields[1])
            end = _centiseconds(fields[2])
            if end <= start:
                return full, None
            parsed.append((start, end, line))
        return hashlib.sha256(header.encode("utf-8")).hexdigest(), parsed
    except (ValueError, IndexError):
        return full, None


def group_key(track, first, frame_count, fps):
    header, events = track
    if events is None:
        return header
    # Retain boundary-touching cues and a one-frame margin for libass timestamp rounding.
    start = (first - 1) * 100
    end = (first + frame_count + 1) * 100
    selected = "\n".join(line for a, b, line in events if a * fps <= end and b * fps >= start)
    return (header, hashlib.sha256(selected.encode("utf-8")).hexdigest())
