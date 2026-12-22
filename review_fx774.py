"""Highlight rule (6s–8s per clip), CapCut-style ASS backdrop+fade, FFmpeg FX, and CatCut kit export."""
from pathlib import Path
import re
import shutil


def enforce_clip_rule(parts, lines=None, min_clip_s=6.0, max_clip_s=8.0, min_gap_s=0.0):
    """Apply min_clip_s..max_clip_s source span (default 6s..8s) and >=min_gap_s spacing without changing len(parts)."""
    if not parts:
        return {
            "adjusted_min": 0,
            "adjusted_max": 0,
            "adjusted_gap": 0,
            "min_clip_s": min_clip_s,
            "max_clip_s": max_clip_s,
            "min_gap_s": min_gap_s,
        }
    by_id = {x.get("id"): x for x in (lines or []) if isinstance(x, dict)}
    adjusted_min = 0
    adjusted_max = 0
    adjusted_gap = 0
    prev_b = None
    for part in parts:
        if not isinstance(part, dict) or "a" not in part or "b" not in part:
            continue
        a = float(part["a"])
        b = float(part["b"])
        line = by_id.get(part.get("segment_id"))
        lo = float(line["a"]) if line and "a" in line else a
        hi = float(line["b"]) if line and "b" in line else max(b, a + min_clip_s)
        if prev_b is not None and min_gap_s > 0.0 and a < prev_b + min_gap_s:
            cand_a = prev_b + min_gap_s
            if b - cand_a >= min_clip_s and cand_a <= hi - min_clip_s:
                a = cand_a
                adjusted_gap += 1
        elif prev_b is not None and a < prev_b:
            if b - prev_b >= 1.0:
                a = prev_b
                adjusted_gap += 1
        span = b - a
        if span < min_clip_s:
            need = min_clip_s - span
            new_b = min(hi, b + need)
            rem = min_clip_s - (new_b - a)
            new_a = a
            if rem > 0.001:
                floor_a = max(lo, prev_b + min_gap_s) if prev_b is not None else lo
                new_a = max(floor_a, a - rem)
            if (new_b - new_a) > span + 0.001:
                a, b = new_a, new_b
                adjusted_min += 1
        if b - a > max_clip_s:
            b = a + max_clip_s
            adjusted_max += 1
        if b <= a:
            b = a + max(0.5, min(min_clip_s, max_clip_s))
        part["a"] = round(a, 3)
        part["b"] = round(b, 3)
        prev_b = float(part["b"])
    return {
        "adjusted_min": adjusted_min,
        "adjusted_max": adjusted_max,
        "adjusted_gap": adjusted_gap,
        "min_clip_s": min_clip_s,
        "max_clip_s": max_clip_s,
        "min_gap_s": min_gap_s,
    }

def capcut_vf_filter(zoom=1.05, contrast=1.04, saturation=1.08, hflip=False):
    """Return a clean FFmpeg -vf filter string for subtle anti-duplicate CapCut styling."""
    z = max(1.0, min(1.15, float(zoom)))
    parts = []
    if z > 1.001:
        parts.append(f"scale=iw*{z:.3f}:ih*{z:.3f},crop=iw/{z:.3f}:ih/{z:.3f}")
    if hflip:
        parts.append("hflip")
    parts.append(f"eq=contrast={contrast:.2f}:saturation={saturation:.2f}")
    return ",".join(parts)


def capcut_xfade_filter(transition="fade", duration=0.3, offset=10.0):
    """Return a short FFmpeg xfade transition snippet."""
    return f"xfade=transition={transition}:duration={duration:.2f}:offset={max(0.0, float(offset)):.3f}"


def apply_sub_backdrop_ass(ass_path, back_colour="&H99000000", outline=4, fade_ms=80):
    """Add semi-transparent dark box + subtle CapCut fade-in/out to Vietnamese ASS subtitles."""
    p = Path(ass_path)
    if not p.is_file() or p.suffix.lower() != ".ass":
        return False
    text = p.read_text(encoding="utf-8-sig")
    if "Style:" not in text or "[V4+ Styles]" not in text:
        return False
    lines = text.splitlines()
    out = []
    in_styles = False
    in_events = False
    fmt_cols = []
    changed = False
    for line in lines:
        s = line.strip()
        if s.startswith("["):
            in_styles = (s == "[V4+ Styles]")
            in_events = (s == "[Events]")
            out.append(line)
            continue
        if in_styles and s.startswith("Format:"):
            fmt_cols = [c.strip() for c in s.split(":", 1)[1].split(",")]
            out.append(line)
            continue
        if in_styles and s.startswith("Style:") and fmt_cols:
            prefix, rest = line.split(":", 1)
            vals = [v.strip() for v in rest.split(",")]
            if len(vals) == len(fmt_cols):
                idx = {k: i for i, k in enumerate(fmt_cols)}
                if "BorderStyle" in idx:
                    vals[idx["BorderStyle"]] = "3"
                if "BackColour" in idx:
                    vals[idx["BackColour"]] = back_colour
                if "OutlineColour" in idx:
                    vals[idx["OutlineColour"]] = back_colour
                if "Outline" in idx:
                    vals[idx["Outline"]] = str(outline)
                if "Shadow" in idx:
                    vals[idx["Shadow"]] = "0"
                line = f"{prefix}: " + ",".join(vals)
                changed = True
        elif in_events and fade_ms > 0 and s.startswith("Dialogue:"):
            parts = line.split(",", 9)
            if len(parts) == 10 and "\\fad(" not in parts[9]:
                parts[9] = f"{{\\fad({int(fade_ms)},{int(fade_ms)})}}" + parts[9]
                line = ",".join(parts)
                changed = True
        out.append(line)
    if changed:
        p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return changed


def apply_sub_backdrop_dir(folder, back_colour="&H99000000", outline=4, fade_ms=80):
    """Apply backdrop + fade to all .ass files in a folder."""
    root = Path(folder)
    if not root.is_dir():
        return 0
    count = 0
    for f in root.rglob("*.ass"):
        try:
            if apply_sub_backdrop_ass(f, back_colour=back_colour, outline=outline, fade_ms=fade_ms):
                count += 1
        except Exception:
            continue
    return count


def build_catcut_export_kit(episode_dir, out_dir=None):
    """Bundle finished media, voiceover WAVs, and subtitles into a ready-to-import CatCut folder."""
    src = Path(episode_dir)
    if not src.is_dir():
        return {"ok": False, "copied": 0}
    dest = Path(out_dir) if out_dir else (src / "_catcut_kit")
    sub_dir = dest / "subtitles"
    aud_dir = dest / "audio"
    vid_dir = dest / "video"
    copied = 0
    for f in src.rglob("*"):
        if not f.is_file() or "_catcut_kit" in f.parts:
            continue
        ext = f.suffix.lower()
        target_root = None
        if ext in (".ass", ".srt"):
            target_root = sub_dir
        elif ext in (".wav", ".mp3", ".m4a") and "voice" in f.as_posix().lower():
            target_root = aud_dir
        elif ext in (".mp4", ".mkv") and f.stat().st_size > 100_000:
            target_root = vid_dir
        if target_root is None:
            continue
        target_root.mkdir(parents=True, exist_ok=True)
        dst = target_root / f.name
        if not dst.exists() or dst.stat().st_size != f.stat().st_size:
            shutil.copy2(f, dst)
            copied += 1
    if copied:
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "README_CATCUT.txt").write_text(
            "Mo CatCut (github.com/datnvpnp/CatCut) -> keo file trong video/, audio/, subtitles/ vao timeline de chinh hieu ung/chuyen canh/sticker.\n"
            f"Goi y FFmpeg zoom+mau nhe: {capcut_vf_filter()}\n"
            f"Goi y xfade 0.3s: {capcut_xfade_filter()}\n",
            encoding="utf-8",
        )
    return {"ok": True, "copied": copied, "path": str(dest)}
