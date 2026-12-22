"""Derive a separate SRT without shortening or renumbering source cues in the project."""


def keep_source_clock(rows,zones):
    # Drop fully contained cues only. A cue crossing a cut boundary keeps its full timing.
    return [dict(row) for row in rows
            if not any(a <= row["start"] < row["end"] <= b for a,b in zones)]
