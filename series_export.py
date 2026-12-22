import re
from video_assembler import _probe_streams, _concat_parts
from subtitle_engine import write_srt, SubtitleCue
from script_generator import parse_srt_file
from story_outputs import series_documents


def _episode_key(p):
    return [int(x) if x.isdigit() else x.casefold() for x in re.split(r"(\d+)", p.stem)]


def join_series(episodes, root, lang="vi", draft=False, *, stem=None, episode_numbers=None, cancel_event=None):
    """Build one sidecar and one film. Use measured video times for all episode offsets."""
    durations, cues, paths, lines = [], [], [], []
    cursor = 0.0
    profile = None
    for movie, srt in episodes:
        info = {row["codec_type"]: row for row in _probe_streams(movie, None)}
        video, audio = info["video"], info["audio"]
        identity = tuple(video.get(k) for k in ("codec_name", "width", "height", "pix_fmt", "r_frame_rate"))
        if profile and profile != identity:
            raise ValueError("Các tập phải có cùng kích thước hình và tốc độ khung hình.")
        profile = identity
        duration = float(video["duration"])
        if abs(float(audio["duration"]) - duration) > 0.11:
            raise ValueError(f"Hình và tiếng lệch ở {movie.name}.")
        paths.append(movie)
        durations.append(duration)
        entries = parse_srt_file(srt)
        if not entries or entries[-1]["end"] > duration + 0.12:
            raise ValueError(f"Cần kiểm tra SRT của {movie.name}.")
        clean_path = movie.with_suffix(".txt")
        words = " ".join(t["text"] for t in entries)
        if clean_path.is_file():
            actual = clean_path.read_text(encoding="utf-8")
            def comparable(t):
                return ("" if lang in ("zh", "ja") else " ").join(t.split())
            if comparable(actual) != comparable(words):
                raise ValueError(f"Lời đọc và SRT của {movie.name} khác nhau.")
            words = actual
        lines.append(words)
        for entry in entries:
            begin = round(cursor + entry["start"], 3)
            end = round(cursor + min(entry["end"], duration), 3)
            if end <= begin or (cues and begin < cues[-1].end):
                raise ValueError(f"Mốc SRT bị chồng ở {movie.name}.")
            cues.append(SubtitleCue(len(cues) + 1, begin, end, entry["text"]))
        cursor += duration
    stem = stem or ("Tron_bo_nhap" if draft else "Tron_bo")
    root.mkdir(parents=True, exist_ok=True)
    partial = root / (stem + ".pending.mp4")
    output = root / (stem + ".mp4")
    try:
        _concat_parts(paths, durations, partial, cancel_event)
        tracks = {
            r["codec_type"]: float(r["duration"])
            for r in _probe_streams(partial, None)
            if r["codec_type"] in ("video", "audio")
        }
        if any(abs(tracks.get(t, 0) - cursor) > 0.12 for t in ("video", "audio")):
            raise ValueError("Thời lượng ghép lệch. Đã giữ lại các tập riêng để kiểm tra.")
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    sidecar = write_srt(cues, output.with_suffix(".srt"))
    script = output.with_suffix(".txt")
    script.write_text("\n\n".join(lines), encoding="utf-8")
    return [str(output), str(sidecar), str(script), *series_documents(output, episodes, durations, episode_numbers=episode_numbers)]


def merge_subtitles(paths, durations, output):
    """Merge a complete translated track on measured episode clocks."""
    if len(paths) != len(durations) or not paths:
        raise ValueError("Thiếu SRT của tập.")
    cues=[]; cursor=0.0
    for path,duration in zip(paths,durations):
        entries=parse_srt_file(path)
        if not entries:raise ValueError("SRT tập không có nội dung.")
        for entry in entries:
            a=round(cursor+entry['start'],3);b=round(cursor+min(duration,entry['end']),3)
            if entry['end']>duration+.12 or b<=a or (cues and a<cues[-1].end):
                raise ValueError("Mốc SRT bản dịch không hợp lệ.")
            cues.append(SubtitleCue(len(cues)+1,a,b,entry['text']))
        cursor+=duration
    return write_srt(cues,output)
