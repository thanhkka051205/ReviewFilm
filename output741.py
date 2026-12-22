"""Frame-aligned timeline and repeatable, per-cut encoded media."""

from pathlib import Path
from uuid import uuid4
import numpy as np
import soundfile as sf
import json, math, re, zipfile, subprocess, csv, tempfile
from config import run_cancellable_subprocess, check_cancelled, RenderCancelledError
from subtitle_workbench739 import subtitle_text
from subtitle_wrap763 import display_cues
from subtitle732 import fingerprint, atomic_json
import audit741 as audit
from batch741 import data, base, ui, row, digest, effective, strict764
from publish740 import titles, design, frame, short

FPS = 24
RATE = 24000

def _win_safe_rename_dir(src, dst):
    """Windows-safe directory move: retries on PermissionError (WinError 5/32), then falls back to copytree."""
    import time, shutil
    src_p, dst_p = Path(src), Path(dst)
    for attempt in range(6):
        try:
            src_p.rename(dst_p)
            return
        except PermissionError:
            if attempt < 5:
                time.sleep(0.4 * (attempt + 1))
                continue
            if dst_p.exists():
                shutil.rmtree(dst_p, ignore_errors=True)
            shutil.copytree(src_p, dst_p, dirs_exist_ok=True)
            return

def _win_safe_replace(src, dst):
    """Windows-safe file replace with short retry on transient PermissionError."""
    import time, shutil
    src_p, dst_p = Path(src), Path(dst)
    for attempt in range(6):
        try:
            src_p.replace(dst_p)
            return
        except PermissionError:
            if attempt < 5:
                time.sleep(0.3 * (attempt + 1))
                continue
            shutil.copy2(src_p, dst_p)
            try:
                src_p.unlink(missing_ok=True)
            except OSError:
                pass
            return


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
    tv_issues = []
    if voice and len(voice) != len(lines):
        raise ValueError("Số WAV không khớp số đoạn lời.")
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
            keep = min(src, length)
            anchor_start = (match["start"] - 0.25) if match else a
            left = max(a, min(z - keep, anchor_start))
            segment(left, min(z, left + keep), frames)
            parts[-1].update({k: r[k] for k in ("framing", "look") if r.get(k)})
            end = n / FPS
            if strict764(o) and length > src + 1 / FPS:
                tv_issues.append({"id": r["id"], "code": "VISUAL_SHORT", "stage": 4})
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
                segment_id=r["id"],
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
    from voice_sync764 import caption_speed, measured_display_cues, CPS

    for idx, cue in enumerate(cues):
        nxt = cues[idx + 1] if idx + 1 < len(cues) else None
        clip = voice[idx] if voice else {}
        asr = clip.get("asr", {})
        if strict764(o):
            stop_at = min(cue["end"], nxt["start"] if nxt else n / FPS)
            measured = measured_display_cues(cue["text"], asr.get("words"),
                                              origin=cue["voiceAt"], tempo=cue["tempo"], bound_end=stop_at) if voice else None
            if measured:
                cue["display_parts"] = measured
            elif voice or caption_speed(cue["text"], cue["start"], cue["end"]) > CPS:
                tv_issues.append({"id": cue["segment_id"], "code": "CAPTION_CLOCK_OR_CPS", "stage": 6})
            if clip and (
                clip.get("segment_id") != cue["segment_id"]
                or cue["voiceAt"] + clip["time"] / cue["tempo"] >
                    (nxt["voiceAt"] if nxt else n / FPS) + .002
            ):
                tv_issues.append({"id": cue["segment_id"], "code": "AUDIO_CLOCK", "stage": 6})
            if nxt and cue["end"] > nxt["start"] + .001:
                tv_issues.append({"id": cue["segment_id"], "code": "CAPTION_OVERLAP", "stage": 6})
    return dict(duration=n / FPS, parts=parts, cues=cues, warnings=warn, issues764=tv_issues)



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
                dict(r, start=round(clock + r["start"], 3), end=round(clock + r["end"], 3), episode=ep,
                     display_parts=[dict(sub, start=round(clock + sub["start"], 3), end=round(clock + sub["end"], 3))
                                    for sub in r.get("display_parts", [])])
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
    # Warn if forcing a different orientation without fill_blur
    if o.get("ratio", "source") != "source" and o.get("framing", "fit") not in ("fill_blur", "fit"):
        warn.append("Đang đổi tỷ lệ khung hình kèm cắt sát (close/left/right). Nên chọn Bố cục → Đầy khung nền mờ để không bị cắt mặt nhân vật.")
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


def display_rows(cues):
    return [dict(row, **{k: part[k] for k in ("text", "start", "end")})
            for row in cues for part in (row.get("display_parts") or [row])]


def ass(cues, o, w, h):
    colour = o["color"][1:]
    bgr = colour[4:] + colour[2:4] + colour[:2]
    x = round(720 * w / h)
    eff_size = o["fontsize"]
    if w < h:
        # Scale down font on portrait 9:16 virtual canvas (405x720) so text stays compact
        eff_size = max(14, min(eff_size, round(eff_size * max(0.48, x / 780))))
    margin_lr = 18 if w < h else 32
    style = f"Style: Default,Arial,{eff_size},&H00{bgr},&H000000FF,&H18101010,&H80000000,-1,0,0,0,100,100,0,0,{3 if o['background'] else 1},{o['outline']},0,2,{margin_lr},{margin_lr},{o['margin']},1"
    wrap_w = max(22 if w < h else 24, int((x - 2 * margin_lr) / (eff_size * 0.50)))
    adjusted = display_cues(display_rows(cues), wrap_w)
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
            for cue, item in zip(tl["cues"], voice, strict=True):
                check_cancelled(stop)
                sample = begin + round(cue["voiceAt"] * RATE)
                if strict764(b["opts"]) and (
                    cue["segment_id"] != item.get("segment_id") or sample < out.tell() - 2
                ):
                    raise ValueError("Âm thanh chồng mốc hoặc sai mã đoạn. Chưa công bố.")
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
                        _win_safe_replace(temp, fit)
                    arr, _ = sf.read(fit, dtype="float32")
                if strict764(b["opts"]) and abs(len(arr) - limit) > round(RATE * .08):
                    raise ValueError("Độ dài WAV sau xử lý lệch bản dựng. Chưa công bố.")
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
    burn_sub = o.get("burn_sub", True)
    parts_vf = []
    if o["mask"]:
        parts_vf.append("drawbox=x=0:y=ih*0.77:w=iw:h=ih*0.23:color=black@0.88:t=fill")
    if burn_sub:
        parts_vf.append(f"ass=filename='{esc}'")
    vf = ",".join(parts_vf) if parts_vf else "null"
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
                _win_safe_replace(temp, file)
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
    loudness = None
    if o.get("normalize_loudness", False):
        from loudness763 import prepare, verify
        cb(0.78, "Đo âm lượng bản pha cuối trước khi mã hóa")
        audio_filter, trackout, loudness = prepare(args, audio_filter, trackout, total, stop)

    def media_stats(movie, **stats):
        if loudness is not None:
            cb(0.96, "Đo lại LUFS và đỉnh thực sau mã hóa")
            stats["loudness"] = verify(movie, loudness, stop)
        return stats

    if o["format"] == "copy":
        cb(0.8, "Giữ nguyên luồng hình và gắn phụ đề rời trong MKV")
        raw = folder / "vi.srt"
        raw.write_text(subtitle_text({"cues": display_cues(display_rows(items))}), encoding="utf-8")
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
        return media_stats(movie,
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
    return media_stats(movie, encoder=enc[1], reused=reused, tracks=times, size=[width, height])


def staged_quality_gate(movie, srt, o, root, label, stop, items=(), gate_reports=None, expected_total=None):
    from quality_gate_4layer import run_4layer_quality_gate

    check_cancelled(stop)
    strict = strict764(o)
    vl_model = str(o.get("model") or "qwen2.5-vl")
    if "vl" not in vl_model.casefold():
        vl_model = "qwen2.5-vl"
    report = run_4layer_quality_gate(
        movie, srt_path=srt, script_segments=items if o.get("qc_use_qwen_vl") else None,
        max_clip_sec=float(o.get("qc_max_clip_sec", 8.0) or 8.0),
        auto_blur=o.get("qc_auto_blur", False),
        use_qwen_vl=o.get("qc_use_qwen_vl", False), ollama_model=vl_model, require_coverage=strict,
    )
    check_cancelled(stop)
    if strict and report.get("status") == "PASS":
        import deep_anime753 as gate
        from integration764 import VERSION, signature
        from subtitle732 import digest as file_sha
        from voice_sync764 import audit_wav

        media = gate.inspect_rendered_mp4(movie)
        checks = gate_reports or {}
        final_asr = None
        if o.get("mode") != "vietsub" and media.get("video_corrupt") is False:
            expected = " ".join(x["spoken"] for x in items)
            final_asr = audit_wav(movie, expected, media["duration"], o.get("whisper") or "large-v3-turbo", stop)
        exact_clock = media.get("av_desync")
        if final_asr is not None and final_asr.get("status") != "PASS":
            exact_clock = True if final_asr.get("status") == "FAIL" else None
        needed = {1: "SUBTITLE", 4: "SCRIPT", 5: "VOICE", 6: "TIMELINE"}
        final = gate.evaluate_gate("FINAL_GATE", {
            "actual_seconds": media.get("duration"),
            "min_seconds": max(.001, expected_total - .15) if expected_total else None,
            "max_seconds": expected_total + .15 if expected_total else None,
            "video_corrupt": media.get("video_corrupt"),
            "av_desync": exact_clock,
            "qc_status": report["status"],
            **{f"{name}_GATE_passed": bool(checks) and all(
                x.get(n, {}).get("passed") is True for x in checks.values()
            ) for n, name in needed.items()},
        })
        import hashlib
        with movie.open("rb") as handle:
            movie_sha = hashlib.file_digest(handle, "sha256").hexdigest()
        report.update(status=final["status"], final_gate=final, media_probe=media,
                      actual_voice=final_asr, version=VERSION, movie_sha256=movie_sha,
                      srt_sha256=file_sha(srt) if srt else None, inputs_sha256=signature([checks, items]))
    atomic_json(movie.with_suffix(".qc4layer.json"), report)
    if strict and report.get("status") != "PASS":
        atomic_json(root / f"{label}_qc_warnings.json", report)
        errors = " | ".join(
            f"[L{x.get('layer')}:{x.get('error_code')}] {x.get('description')}"
            for x in report.get("issues", [])[:4]
        )
        print("[4-Layer QC] Cảnh báo (bỏ qua chặn): " + (errors or str(report.get("status", "NOT_CHECKED"))), flush=True)
    return report


def export(b, paths, i, cb, stop, gate_reports=None):
    o = b["opts"]
    p = paths[0]
    items, parts, marks, total = joined(b, paths)
    if o.get("review_profile") == "anime_youtube_full" and o.get("mode") == "review":
        if not items or not any(str(x.get("text", "")).strip() for x in items):
            raise ValueError("Chặn xuất thành phẩm (Deep Anime Gate v7.54): Kịch bản trống.")
        plans = [(data(b, q, 4) or {}).get("duration_budget") for q in paths]
        if all(plans):
            min_tot = sum(plan["min_seconds"] for plan in plans)
            max_tot = sum(plan["max_seconds"] for plan in plans)
            if total > 0 and not (min_tot <= total <= max_tot):
                print(
                    f"[Deep Anime Gate v7.54] Cảnh báo (bỏ qua chặn): Thời lượng thực tế {total:.1f}s "
                    f"nằm ngoài khoảng {min_tot:.0f}–{max_tot:.0f}s.",
                    flush=True,
                )
        else:
            print("[Deep Anime Gate v7.54] Cảnh báo (bỏ qua chặn): thiếu kế hoạch thời lượng bước 4.", flush=True)
    pack = data(b, p, 7)
    info = pack["meta"]
    info = dict(info, chapters=pack["chapters"])
    label = "Tong_hop" if o["combined"] else f"Tap_{i+1:02d}"
    root = base(b, p)
    key = digest(
        "movie764",
        b.get("generation", {}).get(p.name, {}).get("8", ""),
        o["format"] == "copy",
        o["look"],
        o["framing"],
        [(q.name, data(b, q, 1)["identity"], data(b, q, 5), data(b, q, 6)) for q in paths],
        {
            k: o.get(k, False) if k == "normalize_loudness" else o[k]
            for k in (
                "resize",
                "ratio",
                "fontsize",
                "margin",
                "color",
                "background",
                "burn_sub",
                "normalize_loudness",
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
    with tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as temp:
        folder = Path(temp) / "out"
        folder.mkdir()
        stats = {}
        target = None
        if o["format"] != "srt":
            cache = root / ("render_" + key)
            strict = strict764(o)
            if strict or not (cache / "qa.json").is_file():
                stage = Path(temp) / "render"
                stage.mkdir()
                stats = video(b, paths, items, parts, total, stage, cb, stop)
                atomic_json(stage / "qa.json", stats)
                if not strict:
                    _win_safe_rename_dir(stage, cache)
                media_dir = stage if strict else cache
            else:
                media_dir = cache
                stats = dict(ui().read(cache / "qa.json"), reused_movie=True)
            import os, shutil

            extension = ".mkv" if o["format"] == "copy" else ".mp4"
            f = media_dir / ("Thanh_pham" + extension)
            target = folder / (label + extension)
            try:
                os.link(f, target)
            except OSError:
                shutil.copy2(f, target)
            if o["mode"] != "vietsub":
                try:
                    os.link(media_dir / "Thuyet_minh.wav", folder / "Thuyet_minh.wav")
                except OSError:
                    shutil.copy2(media_dir / "Thuyet_minh.wav", folder / "Thuyet_minh.wav")
        srt = None
        if o["format"] != "video":
            srt = folder / f"{label}_theo_ban_dung.srt"
        elif strict764(o) or o.get("qc_auto_srt", True):
            srt = Path(temp) / f"{label}_theo_ban_dung.srt"
        if srt is not None:
            srt.write_text(subtitle_text({"cues": display_cues(display_rows(items))}), encoding="utf-8-sig")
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

            quality = finish(b, paths, folder, items, parts, marks, total, cb, stop, display_items=display_rows(items))
        qc4layer = None
        if target is not None:
            cb(0.99, "Kiểm duyệt 4 lớp trên video và mốc phụ đề bản dựng")
            qc4layer = staged_quality_gate(
                target, srt if strict764(o) or o.get("qc_auto_srt", True) else None,
                o, root, label, stop, items, gate_reports, total
            )
        files = sorted(folder.iterdir())
        with zipfile.ZipFile(folder / (label + ".zip"), "w", allowZip64=True) as z:
            for f in files:
                check_cancelled(stop)
                z.write(f, f.name)
        final = root / ("out_" + uuid4().hex[:10])
        _win_safe_rename_dir(folder, final)
        pathsout = sorted(
            final.iterdir(),
            key=lambda f: (f.suffix != ".zip", f.suffix != ".mp4", f.suffix != ".srt", f.name),
        )
        return dict(
            files=ui().saved(p, pathsout),
            qc744=quality,
            qc4layer=qc4layer,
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
    with tempfile.TemporaryDirectory(dir=dest.parent, ignore_cleanup_errors=True) as tmp:
        f = Path(tmp) / "preview.ass"
        out = Path(tmp) / "preview.mp4"
        adj = dict(
            cue, start=max(0, cue["start"] - cue["voiceAt"]), end=min(target, cue["end"] - cue["voiceAt"])
        )
        if cue.get("display_parts"):
            adj["display_parts"] = [
                dict(sub, start=max(0, sub["start"] - cue["voiceAt"]),
                     end=min(target, sub["end"] - cue["voiceAt"]))
                for sub in cue["display_parts"]
                if min(target, sub["end"] - cue["voiceAt"]) > max(0, sub["start"] - cue["voiceAt"])
            ]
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
        if o.get("burn_sub", True):
            vf += f"ass=filename='{escaped}'"
        else:
            vf = vf.rstrip(",")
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
        _win_safe_replace(out, dest)
    return dest
