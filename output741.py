"""Frame-aligned timeline and repeatable, per-cut encoded media."""

from pathlib import Path
from uuid import uuid4
import numpy as np
import soundfile as sf
import json, math, re, textwrap, zipfile, subprocess, csv, tempfile
from config import run_cancellable_subprocess, check_cancelled, RenderCancelledError
from subtitle_workbench739 import subtitle_text
from subtitle732 import fingerprint, atomic_json
import audit741 as audit
from batch741 import data, base, ui, row, digest, effective
from publish740 import titles, design, frame, short

FPS = 24
RATE = 24000


def timeline(b, p):
    o = b["opts"]
    d = ui().state(p)
    clean = data(b, p, 2)
    voice = data(b, p, 5)["rows"]
    story = effective(b, p)
    lines = story["lines"]
    parts = []
    cues = []
    warn = []
    n = 0
    if not lines:
        raise ValueError("Chưa có câu để đồng bộ.")

    def segment(a, z, frames):
        nonlocal n
        if frames < 1:
            return
        parts.append(dict(a=a, b=z, start=n / FPS, frames=frames, end=(n + frames) / FPS))
        n += frames

    if o["mode"] != "review":
        for a, z in audit.spans_after(d["seconds"], clean["zones"]):
            segment(a, z, round((z - a) * FPS))
    for i, r in enumerate(lines):
        a, z = r["a"], r["b"]
        src = z - a
        if audit.overlap(a, z, clean["zones"]):
            raise ValueError(f"Câu {i+1} còn chồng vùng đã cắt.")
        if i and a < lines[i - 1]["a"]:
            raise ValueError("Mốc câu đảo thứ tự nguồn.")
        if not 0 <= a < z <= d["seconds"] + 0.001:
            raise ValueError("Kiểm tra lại điểm vào/ra của cảnh.")
        clip = voice[i] if voice else {}
        speed = 1.0
        if o["mode"] == "review":
            frames = math.ceil(clip["time"] * FPS)
            start = n / FPS
            length = frames / FPS
            # Center the extract on a line from this event. Never extend outside the selected scene.
            inside = [s for s in clean["cues"] if a <= s["start"] < z]
            match = next((s for s in inside if s["source"] in r["evidence"]), None)
            center = (match["start"] + match["end"]) / 2 if match else (a + z) / 2
            keep = min(src, length)
            left = max(a, min(z - keep, center - keep / 2))
            segment(left, min(z, left + keep), frames)
            parts[-1].update({k: r[k] for k in ("framing", "look") if r.get(k)})
            end = n / FPS
            if length > src * 1.35:
                warn.append(f"Câu {i+1} · hình chậm {length/src:.2f}×. Rút lời hoặc mở rộng cảnh.")
        else:
            part = next((s for s in parts if s["a"] <= a + 0.001 and s["b"] >= z - 0.001), None)
            if not part:
                raise ValueError(f"Câu {i+1} cắt ngang vùng bị bỏ.")
            start = part["start"] + a - part["a"]
            end = min(part["end"], part["start"] + z - part["a"])
            if clip:
                available = min(part["b"], lines[i + 1]["a"] if i + 1 < len(lines) else part["b"]) - a
                if available <= 0.03:
                    raise ValueError(f"Câu {i+1} trùng thời điểm đọc. Tách mốc trước khi tạo giọng.")
                speed = max(1.0, clip["time"] / available)
                if speed > 1.24:
                    warn.append(f"Câu {i+1} · cần đọc nhanh {speed:.2f}×. Rút câu hoặc nới mốc.")
                if speed > 3:
                    raise ValueError(f"Câu {i+1} cần giãn thời gian hoặc rút lời để không mất âm.")
                end = min(part["end"], start + clip["time"] / speed)
        sa = round(start + r.get("offset", 0), 3)
        se = round(end + r.get("endOffset", 0), 3)
        text = r.get("sub") or r["text"]
        if not 0 <= sa < se or se - sa < 0.02:
            raise ValueError(f"Mốc hiển thị câu {i+1} không hợp lệ.")
        if cues and sa < cues[-1]["end"] - 0.001:
            warn.append(f"Câu {i+1} · chồng thời gian hiển thị.")
        for issue in audit.flags(text, se - sa, True):
            warn.append(f"Câu {i+1} · {issue}")
        for quote in re.findall(r'["“「]([^"”」]+)["”」]', r["text"]):
            if audit.norm(quote) not in audit.norm(r["evidence"]):
                warn.append(f"Câu {i+1} · chưa tìm thấy trích dẫn trong cảnh.")
        if "�" in text:
            raise ValueError(f"Câu {i+1} có ký tự lỗi. Sửa trước khi duyệt.")
        cues.append(
            dict(
                start=sa,
                end=se,
                text=text,
                voiceAt=start,
                tempo=round(speed, 6),
                a=a,
                b=z,
                spoken=r["text"],
                evidence=r["evidence"],
                voice=clip.get("url", ""),
            )
        )
    if o["mode"] == "review" and o["characters"].strip():
        all_text = audit.norm(" ".join(x["spoken"] for x in cues))
        evidence = audit.norm(" ".join(x["evidence"] for x in cues))
        for entry in o["characters"].splitlines():
            name = re.split(r"[:|]", entry)[0].strip()
            if len(name) < 2:
                continue
            if audit.norm(name) in all_text and audit.norm(name) not in evidence:
                warn.append("Tên cần đối chiếu trong tập · " + name[:90])
            elif audit.norm(name) in evidence and audit.norm(name) not in all_text:
                warn.append("Có tên trong dẫn chứng nhưng lời kể chưa nhắc · " + name[:90])
    if not n or any(c["end"] > n / FPS + 0.001 for c in cues):
        raise ValueError("Sub dài hơn bản dựng. Chỉnh độ lệch hiển thị.")
    return dict(duration=n / FPS, parts=parts, cues=cues, warnings=warn)


def joined(b, paths):
    clock = 0
    items = []
    parts = []
    marks = []
    for p in paths:
        tl = data(b, p, 6)
        ep = b["rows"].index(row(b, p)) + 1
        marks.append((clock, ep))
        for r in tl["cues"]:
            items.append(
                dict(r, start=round(clock + r["start"], 3), end=round(clock + r["end"], 3), episode=ep)
            )
        for s in tl["parts"]:
            parts.append((p, ep, s))
        clock += tl["duration"]
    return items, parts, marks, clock


def preview(b, paths, index, meta, stop):
    o = b["opts"]
    p = paths[0]
    items, parts, marks, duration = joined(b, paths)
    from editing742 import validate_copy
    from movie742 import episode

    validate_copy(b, paths)
    names = [ui().state(q)["name"] for q in paths]
    title = o["title"] or names[0]
    if len(paths) == 1 and len(b["rows"]) > 1 and title == b["rows"][0].get("inferred_title"):
        title = row(b, p).get("inferred_title") or title
    if len(paths) == 1 and len(b["rows"]) > 1:
        title += f" · Tập {episode(row(b,p)['name'],index+1)}"
    lines = [x["spoken"] for x in items]
    a, hook, desc, tags = titles(title, lines, o["genre"], {}, len(paths))
    if o["mode"] != "review":
        a[0] = short(("Vietsub" if o["mode"] == "vietsub" else "Thuyết minh") + " | " + title, 98)
        tags = "#Vietsub" if o["mode"] == "vietsub" else "#ThuyetMinh"
        desc = title + "\n\n" + short(" ".join(lines[:2]), 260)
    stamp = lambda t: f"{int(t)//3600:02d}:{int(t)//60%60:02d}:{int(t)%60:02d}"
    chapters = "\n".join(f"{stamp(t)}  Tập {k}" for t, k in marks) if len(paths) > 1 else ""
    info = dict(
        title=a[0],
        hook=hook,
        description=desc,
        hashtags=tags,
        tags=title
        + ", "
        + {"vietsub": "phụ đề Việt", "review": "review phim, tóm tắt phim", "narration": "thuyết minh"}[
            o["mode"]
        ],
        frame="",
    )
    info.update(meta)
    if info["frame"]:
        spec = info["frame"].replace(",", ".")
        if not re.fullmatch(r"(\d{1,2}@)?\d+(\.\d+)?", spec):
            raise ValueError("Chọn mốc ảnh dạng tập@giây.")
        ep, _, t = spec.rpartition("@")
        t = float(t)
        ep = int(ep or marks[0][1])
        candidates = [(q, j, t) for q, j, s in parts if j == ep and s["a"] <= t < s["b"]]
        if not candidates:
            raise ValueError("Mốc ảnh nằm ngoài cảnh được giữ. Chọn lại hoặc xóa mốc ảnh.")
    else:
        candidates = [
            (q, j, s["a"] + (s["b"] - s["a"]) * f)
            for f in (0.32, 0.55, 0.72)
            for q, j, s in [parts[min(len(parts) - 1, int(f * len(parts)))]]
        ]
    best = None
    warn = []
    for q, j, t in candidates:
        src = q / ui().state(q)["original"]
        try:
            cache = q / "_741" / "images"
            cache.mkdir(exist_ok=True, parents=True)
            key = digest(fingerprint(src), t)
            imagefile = cache / (key + ".jpg")
            stat = cache / (key + ".json")
            if imagefile.is_file() and stat.is_file():
                from PIL import Image

                with Image.open(imagefile) as f:
                    im = f.convert("RGB")
                score = ui().read(stat)["score"]
            else:
                score, im = frame(src, t, stop)
                im.save(imagefile, quality=95)
                atomic_json(stat, dict(score=score))
            if not best or score > best[0]:
                best = score, im, j, t, key
        except RenderCancelledError:
            raise
        except Exception:
            continue
    if not best:
        raise ValueError("Không đọc được ảnh bìa. Chọn mốc trong cảnh có hình.")
    score, im, j, t, image_key = best
    if score < 5:
        warn.append("Ảnh ít tương phản, nên đổi khung.")
    if len(info["hook"]) > 35:
        warn.append("Chữ ảnh dài, kiểm tra trên màn hình nhỏ.")
    if o["title"] and audit.norm(o["title"]) not in audit.norm(info["title"]):
        warn.append("Tiêu đề chưa chứa tên phim đã nhập.")
    if o["mode"] == "review" and o["duration"] and abs(duration - o["duration"] * 60) > o["duration"] * 6:
        warn.append("Thời lượng lệch hơn 10% so với mục tiêu. Kiểm tra số cảnh và tốc độ giọng.")
    label = (
        "ALL IN ONE"
        if len(paths) > 1
        else {"review": "REVIEW PHIM", "narration": "THUYẾT MINH", "vietsub": "VIETSUB"}[o["mode"]]
    )
    dest = base(b, p) / ("Bia_" + digest(info["hook"], label, j, t, image_key) + ".jpg")
    design(im, label, info["hook"], 0, dest)
    checks = []
    for q in paths:
        src = data(b, q, 1)
        if "OCR không đạt" in src.get("origin", ""):
            warn.append(
                row(b, q)["name"]
                + " · Đọc chữ hình chưa đạt, đã dùng nguồn dự phòng. Xem lại tên và điểm cắt."
            )
        if src.get("translated"):
            warn.append(row(b, q)["name"] + " · " + src["via"] + ". Kiểm tra tên và xưng hô trước khi xuất.")
        tl = data(b, q, 6)
        edge = data(b, q, 2)
        checks.append(
            dict(
                name=row(b, q)["name"],
                duration=tl["duration"],
                cues=len(tl["cues"]),
                warnings=len(tl["warnings"]),
                edges=len(edge["candidates"]),
                confirmed=edge["confirmed"],
                issues=len(edge["issues"]),
                removed=len(edge["zones"]),
            )
        )
    return dict(
        meta=info,
        thumbnail=ui().out(p, dest),
        picked=f"{j}@{t:.3f}",
        artifacts=[str(dest.relative_to(p))],
        duration=duration,
        warnings=warn,
        chapters=chapters,
        checks=checks,
        lines=len(items),
    )


def ass(cues, o, w, h):
    colour = o["color"][1:]
    bgr = colour[4:] + colour[2:4] + colour[:2]
    style = f"Style: Default,Arial,{o['fontsize']},&H00{bgr},&H000000FF,&H18101010,&H80000000,-1,0,0,0,100,100,0,0,{3 if o['background'] else 1},{o['outline']},0,2,32,32,{o['margin']},1"
    x = round(720 * w / h)
    adjusted = [
        dict(
            r,
            text="\n".join(
                textwrap.wrap(
                    " ".join(r["text"].split()),
                    width=max(11, int((x - 80) / (o["fontsize"] * 0.59))),
                    break_long_words=True,
                )
            ),
        )
        for r in cues
    ]
    raw = (
        subtitle_text(dict(cues=adjusted), "ass")
        .replace("PlayResX: 1920", f"PlayResX: {x}")
        .replace("PlayResY: 1080", "PlayResY: 720")
    )
    return re.sub(r"(?m)^Style: Default,.*$", style, raw)


def command(args, stop):
    try:
        return run_cancellable_subprocess(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-y",
                "-threads",
                "2",
                "-filter_threads",
                "2",
                *map(str, args),
            ],
            cancel_event=stop,
        )
    except subprocess.CalledProcessError as err:
        from media733 import stderr_text

        raise ValueError("FFmpeg · " + stderr_text(err, 550)) from err


def mix(b, path, parts, dest, stop):
    from tts_omnivoice import _ffmpeg_atempo_chain

    with sf.SoundFile(dest, "w", RATE, 1, subtype="PCM_16") as out:

        def pad(n):
            while n > 0:
                size = min(n, RATE * 4)
                out.write(np.zeros(size, "float32"))
                n -= size

        for p in path:
            begin = out.tell()
            tl = data(b, p, 6)
            voice = data(b, p, 5)["rows"]
            for cue, item in zip(tl["cues"], voice):
                check_cancelled(stop)
                sample = begin + round(cue["voiceAt"] * RATE)
                pad(sample - out.tell())
                limit = round(item["time"] * RATE / cue["tempo"])
                f = p / item["wav"]
                arr, hz = sf.read(f, dtype="float32")
                if cue["tempo"] > 1.00001 or hz != RATE or arr.ndim > 1:
                    fit = f.with_name("fit_" + digest(item["stamp"], cue["tempo"]) + ".wav")
                    if not fit.exists():
                        temp = fit.with_suffix(".tmp.wav")
                        command(
                            [
                                "-i",
                                f,
                                "-af",
                                _ffmpeg_atempo_chain(cue["tempo"]),
                                "-ac",
                                "1",
                                "-ar",
                                RATE,
                                temp,
                            ],
                            stop,
                        )
                        temp.replace(fit)
                    arr, _ = sf.read(fit, dtype="float32")
                out.write(arr[: max(0, min(limit, sample + limit - out.tell()))])
            pad(begin + round(tl["duration"] * RATE) - out.tell())


def video(b, paths, items, parts, total, folder, cb, stop):
    from video_assembler import _probe_streams, _video_encode_args
    import studio_quota

    o = b["opts"]
    source = {p: p / ui().state(p)["original"] for p in paths}
    streams = {p: _probe_streams(src, stop) for p, src in source.items()}
    info = next(s for s in streams[paths[0]] if s["codec_type"] == "video")
    ratio = (
        info["width"] / info["height"]
        if o["ratio"] == "source"
        else (lambda a, b: a / b)(*map(int, o["ratio"].split(":")))
    )
    w, h = (
        (round(o["resize"] * ratio / 2) * 2, o["resize"])
        if ratio >= 1
        else (o["resize"], round(o["resize"] / ratio / 2) * 2)
    )
    if max(w, h) > 4096:
        raise ValueError("Tỷ lệ nguồn quá rộng. Chọn tỷ lệ 16:9 hoặc 9:16.")
    width, height = w, h
    assfile = folder / "Hien_thi.ass"
    assfile.write_text(ass(items, o, w, h), encoding="utf-8-sig")
    esc = str(assfile.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"'\''")
    vf = (
        f"drawbox=x=0:y=ih*0.78:w=iw:h=ih*0.22:color=black@1:t=fill," if o["mask"] else ""
    ) + f"ass=filename='{esc}'"
    original = o["original"] / 100
    cpu = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast", "-threads", "2"]
    enc = cpu
    if o["gpu"]:
        with studio_quota.session(dict(gpu740=True), paths[0] / "_ai_cache", stop, lambda m: None):
            enc = _video_encode_args()

    def encode(args, after):
        nonlocal enc
        try:
            command([*args, *enc, *after], stop)
        except ValueError:
            if enc == cpu:
                raise
            enc = cpu
            command([*args, *enc, *after], stop)

    def audio(p):
        valid = len([s for s in streams[p] if s["codec_type"] == "audio"])
        if valid and o["subtitle_audio_track"] >= valid:
            raise ValueError("Sai chỉ số rãnh âm thanh nguồn.")
        return bool(valid)

    from editing742 import visual, validate_copy

    validate_copy(b, paths)
    normalize = visual(o, w, h)
    direct = (
        len(parts) == 1
        and o["mode"] != "review"
        and parts[0][2]["a"] == 0
        and abs(parts[0][2]["b"] - row(b, paths[0])["seconds"]) < 0.02
    )
    track = o["subtitle_audio_track"]
    reused = 0
    if direct:
        args = ["-i", source[paths[0]]]
        vf = f"fps={FPS}," + normalize + ",tpad=stop_mode=clone:stop_duration=0.2," + vf
        orig = f"[0:a:{track}]" if audio(paths[0]) else None
    else:
        listing = ["ffconcat version 1.0"]
        cache = base(b, paths[0]) / "parts"
        cache.mkdir(exist_ok=True)
        ids = {p: fingerprint(f) for p, f in source.items()}
        for k, (p, ep, s) in enumerate(parts):
            check_cancelled(stop)
            cb((k + 1) * 0.72 / len(parts), f"Chuẩn hóa cảnh {k+1}/{len(parts)}")
            length = s["frames"] / FPS
            normalize = visual({**o, **s}, w, h)
            name = digest(
                "part2",
                b.get("generation", {}).get(paths[0].name, {}).get("8", ""),
                p.name,
                ids[p],
                s["a"],
                s["b"],
                s["frames"],
                w,
                h,
                track,
                o["transition"],
                normalize,
                enc,
            )
            file = cache / (name + ".mkv")
            temp = cache / (name + ".partial.mkv")
            if file.is_file() and file.stat().st_size > 0:
                reused += 1
            else:
                dur = s["b"] - s["a"]
                ratio = length / dur
                inp = ["-ss", s["a"], "-t", dur, "-i", source[p]]
                if audio(p):
                    sound = ["-map", f"0:a:{track}"]
                else:
                    inp += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
                    sound = ["-map", "1:a:0"]
                if not 0.25 <= ratio <= 4 and original > 0:
                    raise ValueError("Độ giãn hình vượt mức giữ âm gốc. Nới cảnh, rút lời hoặc tắt âm gốc.")
                from tts_omnivoice import _ffmpeg_atempo_chain

                af = (
                    _ffmpeg_atempo_chain(1 / ratio)
                    + f",aresample=48000,apad,atrim=duration={length},asetpts=PTS-STARTPTS"
                )
                filters = (
                    f"setpts=(PTS-STARTPTS)*{ratio:.9f},fps={FPS},"
                    + normalize
                    + f',tpad=stop_mode=clone:stop_duration={length},trim=end_frame={s["frames"]}'
                )
                if o["transition"] == "fade" and length > 0.5:
                    filters += f',fade=in:0:3,fade=out:{s["frames"]-3}:3'
                encode(
                    [*inp, "-map", "0:v:0", *sound, "-vf", filters, "-af", af],
                    ["-bf", "0", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-t", length, temp],
                )
                if not any(v["codec_type"] == "video" for v in _probe_streams(temp, stop)):
                    raise ValueError(f"Cảnh {k+1} quá ngắn.")
                temp.replace(file)
            listing.extend([f"file '{file.name}'", f"duration {length:.9f}"])
        batch = cache / "order.ffconcat"
        batch.write_text("\n".join(listing) + "\n", encoding="utf-8")
        args = ["-f", "concat", "-safe", "1", "-i", batch]
        orig = "[0:a:0]"
        vf = f"fps={FPS}," + vf
    audio_filter = (
        orig + f"volume={original},apad,atrim=duration={total}[bg]"
        if orig
        else f"anullsrc=r=48000:cl=stereo,atrim=duration={total}[bg]"
    )
    if o["mode"] != "vietsub":
        cb(0.75, "Ghép giọng theo đồng hồ đầu ra")
        wav = folder / "Thuyet_minh.wav"
        mix(b, paths, parts, wav, stop)
        args += ["-i", wav]
        audio_filter += f";[1:a]volume={o['voice_gain']/100}[speech];[bg][speech]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.97:latency=1[final]"
        trackout = "[final]"
    else:
        trackout = "[bg]"
    if o["format"] == "copy":
        cb(0.8, "Giữ nguyên luồng hình và gắn phụ đề rời trong MKV")
        raw = folder / "vi.srt"
        raw.write_text(subtitle_text({"cues": items}), encoding="utf-8")
        movie = folder / "Thanh_pham.mkv"
        command(
            [
                *args,
                "-i",
                raw,
                "-map",
                "0:v:0",
                "-filter_complex",
                audio_filter,
                "-map",
                trackout,
                "-map",
                f"{len(args)//2}:s:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-c:s",
                "srt",
                "-metadata:s:s:0",
                "language=vie",
                "-disposition:s:0",
                "default",
                movie,
            ],
            stop,
        )
        dst = _probe_streams(movie, stop)
        from scene_extractor import get_video_duration

        actual = get_video_duration(movie)
        v = next(x for x in dst if x["codec_type"] == "video")
        if (
            abs(actual - total) > 0.16
            or {x["codec_type"] for x in dst} != {"video", "subtitle", "audio"}
            or any(v.get(k) != info.get(k) for k in ("codec_name", "width", "height"))
        ):
            raise ValueError("Bản 1:1 thiếu rãnh hoặc lệch thời lượng. Chưa công bố.")
        return dict(
            encoder="copy", reused=0, tracks={"container": actual}, size=[info["width"], info["height"]]
        )
    cb(0.80, "Gắn chữ tiếng Việt và mã hóa")
    movie = folder / "Thanh_pham.mp4"
    encode(
        [*args, "-map", "0:v:0", "-filter_complex", audio_filter, "-map", trackout, "-vf", vf],
        ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", "-t", total, movie],
    )
    cb(0.96, "Đối chiếu thời lượng MP4, tiếng và phụ đề")
    streams = _probe_streams(movie, stop)
    times = {s["codec_type"]: float(s.get("duration") or 0) for s in streams}
    if (
        any(abs(times.get(t, 0) - total) > 0.085 for t in ("video", "audio"))
        or items[-1]["end"] > times.get("video", 0) + 0.045
    ):
        raise ValueError("MP4 lệch đồng hồ đầu ra. Chưa công bố kết quả.")
    return dict(encoder=enc[1], reused=reused, tracks=times, size=[width, height])


def export(b, paths, i, cb, stop):
    o = b["opts"]
    p = paths[0]
    items, parts, marks, total = joined(b, paths)
    pack = data(b, p, 7)
    info = pack["meta"]
    info = dict(info, chapters=pack["chapters"])
    label = "Tong_hop" if o["combined"] else f"Tap_{i+1:02d}"
    root = base(b, p)
    key = digest(
        "movie742",
        b.get("generation", {}).get(p.name, {}).get("8", ""),
        o["format"] == "copy",
        o["look"],
        o["framing"],
        [(q.name, data(b, q, 1)["identity"], data(b, q, 5), data(b, q, 6)) for q in paths],
        {
            k: o[k]
            for k in (
                "resize",
                "ratio",
                "fontsize",
                "margin",
                "color",
                "background",
                "mask",
                "transition",
                "outline",
                "gpu",
                "voice_gain",
                "original",
                "subtitle_audio_track",
            )
        },
    )
    with tempfile.TemporaryDirectory(dir=root) as temp:
        folder = Path(temp) / "out"
        folder.mkdir()
        stats = {}
        if o["format"] != "srt":
            cache = root / ("render_" + key)
            if not (cache / "qa.json").is_file():
                stage = Path(temp) / "render"
                stage.mkdir()
                stats = video(b, paths, items, parts, total, stage, cb, stop)
                atomic_json(stage / "qa.json", stats)
                stage.rename(cache)
            else:
                stats = dict(ui().read(cache / "qa.json"), reused_movie=True)
            import os, shutil

            extension = ".mkv" if o["format"] == "copy" else ".mp4"
            f = cache / ("Thanh_pham" + extension)
            target = folder / (label + extension)
            try:
                os.link(f, target)
            except OSError:
                shutil.copy2(f, target)
            if o["mode"] != "vietsub":
                try:
                    os.link(cache / "Thuyet_minh.wav", folder / "Thuyet_minh.wav")
                except OSError:
                    shutil.copy2(cache / "Thuyet_minh.wav", folder / "Thuyet_minh.wav")
        if o["format"] != "video":
            (folder / f"{label}_theo_ban_dung.srt").write_text(
                subtitle_text({"cues": items}), encoding="utf-8-sig"
            )
        text = lambda name, s: (folder / name).write_text(s, encoding="utf-8-sig")
        fields = [
            (k, o[k])
            for k in (
                "title",
                "original_title",
                "year",
                "country",
                "genre_text",
                "characters",
                "story_context",
                "glossary",
                "sources",
            )
            if o.get(k)
        ]
        names = {
            "title": "Tên sử dụng",
            "original_title": "Tên gốc",
            "year": "Năm",
            "country": "Quốc gia",
            "genre_text": "Thể loại",
            "characters": "Nhân vật",
            "story_context": "Bối cảnh",
            "glossary": "Bảng tên",
            "sources": "Nguồn tham khảo",
        }
        if fields:
            text("Ho_so_phim.txt", "\n\n".join(names[k] + "\n" + v for k, v in fields))
        text("Kich_ban.txt", "\n\n".join(x["spoken"] for x in items))
        text(
            "Kich_ban_chi_tiet.txt",
            "\n\n".join(
                f"Tập {x['episode']} · Nguồn {x['a']:.3f}–{x['b']:.3f}s · Bản dựng {x['start']:.3f}–{x['end']:.3f}s\n{x['spoken']}\nĐối chiếu · {x['evidence']}"
                for x in items
            ),
        )
        (folder / "Thumbnail.jpg").write_bytes((p / pack["artifacts"][0]).read_bytes())
        for key1, name in [
            ("title", "Tieu_de"),
            ("description", "Mo_ta"),
            ("hashtags", "Hashtag"),
            ("tags", "The_video"),
            ("chapters", "Chuong"),
        ]:
            if info[key1]:
                text(name + ".txt", info[key1])
        with (folder / "Timeline.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Tập", "Nguồn vào", "Nguồn ra", "Bản dựng vào", "Bản dựng ra", "Số hình"])
            for clock, ep in marks:
                for _, j, s in parts:
                    if j == ep:
                        w.writerow(
                            [
                                ep,
                                s["a"],
                                s["b"],
                                round(clock + s["start"], 4),
                                round(clock + s["end"], 4),
                                s["frames"],
                            ]
                        )
        report = dict(
            duration=total,
            checks=pack["checks"],
            warnings=pack["warnings"],
            media=stats,
            settings=o,
            episodes=[
                dict(
                    id=q.name,
                    source=row(b, q)["name"],
                    language=data(b, q, 1)["language"],
                    cuts=data(b, q, 2)["zones"],
                    warnings=data(b, q, 6)["warnings"],
                    source_issues=data(b, q, 2)["issues"],
                    choices=effective(b, q)["choices"],
                )
                for q in paths
            ],
        )
        text("Kiem_tra.txt", json.dumps(report, ensure_ascii=False, indent=2))
        if not items or max(c["end"] for c in items) > total + 0.002:
            raise ValueError("Phụ đề vượt thời lượng.")
        quality = {}
        if o["shotcraft744"] != "off":
            from shotcraft744 import finish

            quality = finish(b, paths, folder, items, parts, marks, total, cb, stop)
        files = sorted(folder.iterdir())
        with zipfile.ZipFile(folder / (label + ".zip"), "w", allowZip64=True) as z:
            for f in files:
                check_cancelled(stop)
                z.write(f, f.name)
        final = root / ("out_" + uuid4().hex[:10])
        folder.rename(final)
        pathsout = sorted(
            final.iterdir(),
            key=lambda f: (f.suffix != ".zip", f.suffix != ".mp4", f.suffix != ".srt", f.name),
        )
        return dict(
            files=ui().saved(p, pathsout),
            qc744=quality,
            artifacts=[str(f.relative_to(p)) for f in pathsout],
            stats=stats,
        )


def proof(b, p, idx):
    """Produce a short, seekable MP4 proxy for the selected edit with the real libass stylesheet."""
    o = b["opts"]
    src = p / ui().state(p)["original"]
    tl = data(b, p, 6)
    items = tl["cues"]
    if not 0 <= idx < len(items):
        raise ValueError("Mã câu không tồn tại.")
    cue = items[idx]
    part = (
        tl["parts"][idx]
        if o["mode"] == "review"
        else next(s for s in tl["parts"] if s["a"] <= cue["a"] + 0.001 and cue["b"] <= s["b"] + 0.001)
    )
    voice = data(b, p, 5)["rows"]
    left = part["a"] if o["mode"] == "review" else cue["a"]
    dur = min(
        45.0,
        (
            (part["b"] - part["a"])
            if o["mode"] == "review"
            else max(cue["b"] - cue["a"], cue["end"] - cue["voiceAt"])
        ),
    )
    target = min(45.0, part["frames"] / FPS) if o["mode"] == "review" else dur
    if dur <= 0 or target <= 0:
        raise ValueError("Mốc xem trước không hợp lệ.")
    dest = base(b, p) / (
        "Xem_" + digest(o, cue, part, fingerprint(src), voice[idx]["stamp"] if voice else "") + ".mp4"
    )
    if dest.exists():
        return dest
    from video_assembler import _probe_streams
    from tts_omnivoice import _ffmpeg_atempo_chain

    streams = _probe_streams(src, None)
    info = next(s for s in streams if s["codec_type"] == "video")
    ratio = (
        info["width"] / info["height"]
        if o["ratio"] == "source"
        else (lambda a, b: a / b)(*map(int, o["ratio"].split(":")))
    )
    w, h = (round(360 * ratio / 2) * 2, 360) if ratio >= 1 else (360, round(360 / ratio / 2) * 2)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        f = Path(tmp) / "preview.ass"
        out = Path(tmp) / "preview.mp4"
        adj = dict(
            cue, start=max(0, cue["start"] - cue["voiceAt"]), end=min(target, cue["end"] - cue["voiceAt"])
        )
        if adj["end"] <= adj["start"]:
            raise ValueError("Chữ nằm ngoài đoạn hình. Kiểm tra độ lệch sub.")
        f.write_text(ass([adj], o, w, h), encoding="utf-8-sig")
        escaped = str(f.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"'\''")
        from editing742 import visual

        vf = (
            f"setpts=(PTS-STARTPTS)*{target/dur},fps={FPS},"
            + visual({**o, **part}, w, h)
            + f",tpad=stop_mode=clone:stop_duration={target},"
        )
        if o["mask"]:
            vf += "drawbox=x=0:y=ih*0.78:w=iw:h=ih*0.22:color=black@1:t=fill,"
        vf += f"ass=filename='{escaped}'"
        args = ["-ss", left, "-t", dur, "-i", src, "-map", "0:v:0"]
        if voice:
            args = args[:-2] + [
                "-i",
                p / voice[idx]["wav"],
                "-map",
                "0:v:0",
                "-map",
                "1:a",
                "-af",
                _ffmpeg_atempo_chain(cue["tempo"]) + f",volume={o['voice_gain']/100}",
            ]
        elif any(s["codec_type"] == "audio" for s in streams):
            args += ["-map", f"0:a:{o['subtitle_audio_track']}?", "-af", f"volume={o['original']/100}"]
        command(
            [
                *args,
                "-vf",
                vf,
                "-t",
                target,
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                out,
            ],
            None,
        )
        out.replace(dest)
    return dest
