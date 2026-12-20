"""Review Studio 7.44. Offline quality gates adapted to film, not promo generation.
See vendor/shotcraft744/INTEGRATION.md for the upstream revision and mapping.
"""

import math, re, json, subprocess
from pathlib import Path
from collections import Counter
import numpy as np
import cv2
import soundfile as sf
from vendor.shotcraft744.audio import analyze, digest
from config import check_cancelled
from subtitle_workbench739 import parse_subtitles
from subtitle732 import atomic_json
from cleanup740 import overlap

VERSION = "744.2"
SECRET = re.compile(
    r"\b(?:AIza[A-Za-z0-9_-]{32,}|sk-[a-zA-Z0-9_-]{24,}|(?:api[_-]?key|bearer)\s*[=: ]\s*[A-Za-z0-9_.-]{18,})",
    re.I,
)


def need(test, reason):
    if not test:
        raise ValueError("Shotcraft · " + reason)


def validate_text(words):
    need(
        all(isinstance(s, str) and s.strip() and "�" not in s and "\0" not in s for s in words),
        "Dòng trống hoặc ký tự lỗi. Mở bảng lời để sửa.",
    )
    need(not any(SECRET.search(s) for s in words), "D2 · Có chuỗi giống khóa riêng. Kiểm tra lại nội dung.")


def audio_values(values, rate):
    # Vectorized adaptation of upstream analyze() for hundreds of TTS files.
    a = np.asarray(values, dtype=np.float32)
    if a.ndim == 1:
        a = a[:, None]
    need(a.size and np.isfinite(a).all(), "A6 · Dữ liệu giọng rỗng hoặc không hữu hạn.")
    peak = float(np.max(np.abs(a)))
    need(peak > 1e-6, "A6 · Giọng hoàn toàn im lặng. Tạo lại bước 5.")
    step = max(1, round(rate * 0.01))
    y = np.mean(a * a, axis=1)
    energy = np.sqrt(
        np.add.reduceat(y, np.arange(0, len(y), step)) / np.minimum(step, len(y) - np.arange(0, len(y), step))
    )
    active = np.flatnonzero(energy >= energy.max() * 0.01)
    return dict(
        duration_seconds=round(len(a) / rate, 6),
        sample_peak_dbfs=round(20 * math.log10(peak), 3),
        rms_dbfs=round(10 * math.log10(float(np.mean(y))), 3),
        energy_peak_seconds=round((int(np.argmax(energy)) + 0.5) * step / rate, 4),
        active_start_seconds=round(int(active[0]) * step / rate, 4),
        active_end_seconds=round(min(len(a), (int(active[-1]) + 1) * step) / rate, 4),
    )


def report(tag, summary, notes=(), **evidence):
    notes = list(notes)
    return dict(
        code=tag,
        summary=summary,
        status="review" if notes else "pass",
        count=len(notes),
        notes=notes[:16],
        evidence=evidence,
        version=VERSION,
    )


def stage(b, p, part, v, stop):
    from batch741 import data, row, effective
    from viet742 import is_name, foreign

    total = row(b, p)["seconds"]
    o = b["opts"]
    warnings = []
    if part in ("raw", 1):
        rows = v.get("cues", [])
        ids = [c["id"] for c in rows]
        need(rows and len(ids) == len(set(ids)), "B1 · Thiếu sub hoặc trùng mã câu.")
        last = -1
        for i, c in enumerate(rows, 1):
            a, z = c["start"], c["end"]
            need(0 <= a < z <= total + 0.051 and a >= last, f"B1 · Câu {i} ngoài video hoặc đảo thời gian.")
            last = a
            if "�" in c["source"]:
                warnings.append(f"Câu {i} · lỗi mã chữ")
        if part == "raw":
            need(
                not any(SECRET.search(c["source"]) for c in rows),
                "D2 · Có dấu hiệu khóa bí mật trong nguồn. Xử lý bản gốc trước khi dịch.",
            )
            return report("B1", f"{len(ids)} mã câu nguồn · đã kiểm tra thứ tự và mốc", warnings)
        original = data(b, p, "raw")["cues"]
        validate_text([c["source"] for c in rows])
        need(len(rows) == len(original), "B1 · Mất câu sau dịch.")
        for i, (r, c) in enumerate(zip(original, rows), 1):
            need(
                all(c[k] == r[k] for k in ("id", "start", "end")) and c["original"] == r["source"],
                f"B1 · Câu {i} lệch mã, lời gốc hoặc thời gian sau dịch.",
            )
            if foreign(c["source"]) and not is_name(c["source"], v.get("names744", [])):
                warnings.append(f"Câu {i} · kiểm tra từ ngoại ngữ")
        return report(
            "B1 · D2", f"{len(rows)} câu khớp nguồn · {len(v.get('names744',[]))} tên gợi ý", warnings
        )
    if part == 2:
        need(
            v["cues"] and all(not overlap(c["start"], c["end"], v["zones"]) for c in v["cues"]),
            "B4 · Lời còn chồng vùng đã cắt.",
        )
        for a, z in v["zones"]:
            need(0 <= a < z <= total + 0.001, "B4 · Mốc cắt ngoài video.")
        for c in v["candidates"]:
            if c.get("cut") and not v.get("confirmed") and c.get("confidence") != "Cao":
                warnings.append(f'{c["start"]:.2f}s · xem lại căn cứ cắt')
        count = len(v["candidates"]) - sum(bool(c["cut"]) for c in v["candidates"])
        if count:
            warnings.append(f"{count} gợi ý cần đối chiếu, đã giữ theo mặc định.")
        return report("B4", f'{len(v["zones"])} khoảng loại · còn {len(v["cues"])} câu', warnings)
    if part == 3:
        if o["mode"] != "review":
            return report("S1", "Giữ nguyên mạch nguồn · bỏ qua chọn cảnh")
        events = v["events"]
        need(
            events and len(set(x["clip_index"] for x in events)) == len(events),
            "S1 · Thiếu hoặc trùng mã cảnh.",
        )
        for i, c in enumerate(events, 1):
            need(0 <= c["source_in"] < c["source_out"] <= total + 0.1, f"S1 · Mốc cảnh {i} sai.")
            if c["source_out"] - c["source_in"] < 0.32:
                warnings.append(f"Cảnh {i} · hình rất ngắn")
        return report("S1", f"{len(events)} cảnh có mã riêng và mốc hợp lệ", warnings)
    if part == 4:
        rows = effective(b, p)["lines"]
        need(rows, "F1 · Chưa có lời để dựng.")
        validate_text([r["text"] for r in rows])
        seen = {}
        for i, c in enumerate(rows, 1):
            need(0 <= c["a"] < c["b"] <= total + 0.051, f"B1 · Mốc lời {i} sai.")
            if c.get("draft"):
                warnings.append(f"Câu {i} · trích nguồn, cần biên tập")
            if not c.get("evidence"):
                warnings.append(f"Câu {i} · thiếu dẫn chứng")
            for q in re.findall(r'["“「]([^"”」]+)["”」]', c["text"]):
                if q.casefold() not in c.get("evidence", "").casefold():
                    warnings.append(f"Câu {i} · kiểm tra trích dẫn")
            key = re.sub(r"\W+", "", c["text"].casefold())
            if len(key) > 15 and key in seen:
                warnings.append(f"Câu {i} · trùng câu {seen[key]}")
            seen[key] = i
        return report("F1 · F2 · C1", f"{len(rows)} lời theo cảnh · đã dò lặp và trích dẫn", warnings)
    if part == 5:
        if o["mode"] == "vietsub":
            return report("A6", "Vietsub · bỏ qua tạo giọng")
        need(len(v["rows"]) == len(effective(b, p)["lines"]), "A6 · Số đoạn giọng không khớp lời.")
        measured = []
        for i, c in enumerate(v["rows"], 1):
            check_cancelled(stop)
            path = p / c["wav"]
            try:
                values, rate = sf.read(path, dtype="float32", always_2d=True)
                m = audio_values(values, rate)
            except (ValueError, RuntimeError) as e:
                raise ValueError(
                    f"Shotcraft · A6 · Câu {i} không đọc được giọng hoặc im lặng. Tạo lại giọng."
                ) from e
            need(abs(m["duration_seconds"] - c["time"]) < 0.03, f"A5 · Sai độ dài giọng {i}.")
            if m["sample_peak_dbfs"] >= -0.1 or m["rms_dbfs"] < -40:
                warnings.append(f"Giọng {i} · đỉnh quá cao hoặc âm lượng nhỏ")
            if m["active_start_seconds"] > 0.5:
                warnings.append(f"Giọng {i} · im lặng đầu câu hơn 0,5 giây")
            measured.append(m)
        return report(
            "A5 · A6 · A9",
            f"Đã đo {len(measured)} đoạn giọng theo cửa sổ 10 ms",
            warnings,
            peak_dbfs=max(m["sample_peak_dbfs"] for m in measured),
            leading_max=max(m["active_start_seconds"] for m in measured),
        )
    if part == 6:
        from output741 import FPS

        cursor = 0
        for i, s in enumerate(v["parts"], 1):
            need(
                s["frames"] > 0
                and abs(s["start"] - cursor) < 0.001
                and abs(s["end"] - s["start"] - s["frames"] / FPS) < 0.001,
                f"B1 · Đứt timeline ở đoạn {i}.",
            )
            cursor = s["end"]
        need(cursor > 0 and abs(cursor - v["duration"]) < 0.001, "B1 · Tổng thời lượng sai.")
        need(len(v["cues"]) == len(effective(b, p)["lines"]), "B2 · Lệch số lời trên timeline.")
        validate_text([x["text"] for x in v["cues"]])
        for i, c in enumerate(v["cues"], 1):
            need(0 <= c["start"] < c["end"] <= cursor + 0.001, f"B2 · Sub {i} vượt timeline.")
            if c.get("voice") and abs(c["start"] - c["voiceAt"]) > 0.125:
                warnings.append(f"Câu {i} · độ lệch đầu chữ và giọng trên 3 khung")
        return report(
            "B1 · B2 · A3",
            f'{len(v["parts"])} đoạn liền mạch · {cursor:.3f}s',
            warnings + list(v["warnings"]),
        )
    if part == 7:
        if v.get("shared"):
            return report("P4", "Dùng chung bản tổng hợp ở tập 1")
        meta = v["meta"]
        validate_text([meta.get(k) for k in ("title", "description", "hashtags", "tags")])
        need(
            "#" not in meta["tags"] and all(x.startswith("#") for x in meta["hashtags"].split()),
            "P4 · Kiểm tra hashtag và thẻ.",
        )
        path = p / v["artifacts"][0]
        im = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        need(im is not None and min(im.shape[:2]) > 0, "Q2 · Không đọc được ảnh bìa.")
        if np.std(im) < 7:
            warnings.append("Bìa ít tương phản, kiểm tra lại khung.")
        if o["format"] in ("both", "video") and o["fontsize"] * 1.5 < 56:
            warnings.append("Q11 · Chữ có thể nhỏ trên điện thoại. Thử cỡ 38–42 và xem hình thật.")
        return report(
            "P4 · D2 · Q11",
            f"Đã đọc bìa {im.shape[1]}×{im.shape[0]} và bốn trường đăng",
            warnings,
            cover_sha256=digest(path),
        )
    if part == 8:
        if v.get("shared"):
            return report("B2", "Xem báo cáo và phim tổng hợp ở tập 1")
        return v["qc744"]
    raise ValueError("Shotcraft · Bước chưa hỗ trợ.")


def final_audio(path, total, stop):
    if total <= 45:
        return analyze(path)
    # Bounded streaming equivalent of Shotcraft's 48 kHz, per-channel 10 ms windows.
    import tempfile
    from video_assembler import _probe_streams

    channels = next(s["channels"] for s in _probe_streams(path, stop) if s["codec_type"] == "audio")
    need(1 <= channels <= 8, "A6 · Không hỗ trợ số kênh âm thanh.")
    rate = 48000
    peak = 0.0
    windows = []
    frames = 0
    squares = 0.0
    with tempfile.TemporaryFile() as log, subprocess.Popen(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-ar",
            str(rate),
            "-f",
            "f32le",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=log,
    ) as proc:
        try:
            while True:
                check_cancelled(stop)
                raw = proc.stdout.read(rate * channels * 4)
                if not raw:
                    break
                y = np.frombuffer(raw, dtype="<f4").reshape(-1, channels)
                peak = max(peak, float(np.max(np.abs(y))))
                y = (y * y).mean(axis=1)
                frames += len(y)
                squares += float(y.sum())
                idx = np.arange(0, len(y), 480)
                windows.extend(np.sqrt(np.add.reduceat(y, idx) / np.minimum(480, len(y) - idx)).tolist())
            need(proc.wait() == 0, "A6 · Không giải mã hết rãnh âm thanh.")
        finally:
            if proc.poll() is None:
                proc.kill()
    if not peak or not windows:
        raise ValueError("Audio is empty or silent")
    active = np.flatnonzero(np.asarray(windows) >= max(windows) * 0.01)
    return dict(
        sample_peak_dbfs=round(20 * math.log10(peak), 3),
        rms_dbfs=round(10 * math.log10(squares / frames), 3),
        active_start_seconds=int(active[0]) * 0.01,
        active_end_seconds=(int(active[-1]) + 1) * 0.01,
        energy_peak_seconds=round((int(np.argmax(windows)) + 0.5) * 0.01, 4),
        duration_seconds=round(frames / rate, 4),
        channels=channels,
    )


def frames(movie, parts, marks, items, total, folder, deep, stop, cb):
    import csv

    cap = cv2.VideoCapture(str(movie))
    need(cap.isOpened(), "Q2 · Không mở được bản dựng để kiểm tra khung hình.")
    fps = cap.get(cv2.CAP_PROP_FPS)
    mp4 = movie.suffix.lower() == ".mp4"
    need(math.isfinite(fps) and fps > 0, "B1 · Không đọc được tốc độ khung hình.")
    expected = max(1, round(total * fps))
    wanted = {0, expected - 1}
    clocks = {ep: start for start, ep in marks}
    for _, ep, s in parts:
        a = clocks[ep] + s["start"]
        for frac in (0.15, 0.5, 0.90):
            wanted.add(round((a + frac * (s["end"] - s["start"])) * fps))
    if deep:
        for c in items:
            wanted.add(round((c["start"] + c["end"]) * fps / 2))
    if not deep or len(wanted) < 10:
        wanted.update(np.linspace(0, expected - 1, min(12, expected), dtype=int).tolist())
    wanted = sorted({min(expected - 1, max(0, x)) for x in wanted})
    if not deep and len(wanted) > 18:
        wanted = [wanted[i] for i in np.linspace(0, len(wanted) - 1, 18, dtype=int)]
    targets = set(wanted)
    gallery = {wanted[i] for i in np.linspace(0, len(wanted) - 1, min(len(wanted), 12), dtype=int)}
    rows = []
    images = []
    count = 0

    def measure(n):
        ok, image = cap.retrieve()
        need(ok and image is not None, f"Q2 · Lỗi giải mã khung {n}.")
        h, w = image.shape[:2]
        ratio = min(320 / w, 180 / h)
        small = cv2.resize(
            image, (max(1, round(w * ratio)), max(1, round(h * ratio))), interpolation=cv2.INTER_AREA
        )
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        level = float(gray.mean())
        detail = float(cv2.Laplacian(gray, cv2.CV_32F).var())
        why = "gần đen" if level < 6 else "gần trắng" if level > 250 else "ít chi tiết" if detail < 4 else ""
        rows.append((n, round(n / fps, 4), round(level, 2), round(detail, 2), why))
        if n in gallery:
            canvas = np.full((208, 320, 3), 20, np.uint8)
            y = (180 - small.shape[0]) // 2
            x = (320 - small.shape[1]) // 2
            canvas[y : y + small.shape[0], x : x + small.shape[1]] = small
            cv2.putText(
                canvas,
                f"#{n}   {n/fps:.3f}s",
                (10, 198),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.51,
                (199, 230, 230),
                1,
                cv2.LINE_AA,
            )
            images.append(canvas)

    try:
        if deep:
            while cap.grab():
                if count % 120 == 0:
                    check_cancelled(stop)
                    cb(0.975, "Shotcraft · đọc phim đã xuất · khung " + str(count))
                if count in targets:
                    measure(count)
                count += 1
            if mp4:
                need(
                    abs(count - expected) <= 1,
                    f"B1 · Giải mã được {count}/{expected} khung. Kiểm tra video và xuất lại.",
                )
        else:
            for n in wanted:
                check_cancelled(stop)
                cap.set(cv2.CAP_PROP_POS_FRAMES, n)
                if cap.grab():
                    measure(n)
    finally:
        cap.release()
    need(images, "Q2 · Chưa đọc được mẫu hình nào.")
    with (folder / "Shotcraft_khung_hinh.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Khung", "Giây theo FPS", "Sáng trung bình", "Phương sai Laplace", "Cần đối chiếu"])
        writer.writerows(rows)
    while len(images) % 3:
        images.append(np.zeros_like(images[0]))
    montage = np.vstack([np.hstack(images[j : j + 3]) for j in range(0, len(images), 3)])
    ok, jpg = cv2.imencode(".jpg", montage, [cv2.IMWRITE_JPEG_QUALITY, 90])
    need(ok, "Không tạo được bảng khung hình.")
    (folder / "Shotcraft_xem_nhanh.jpg").write_bytes(jpg.tobytes())
    return dict(
        fps=round(float(fps), 5),
        decoded=count if deep else None,
        measured=len(rows),
        requested=len(wanted),
        flags=[f"Q2 · khung {n} ({t}s) · {why}" for n, t, _, _, why in rows if why],
    )


def finish(b, paths, folder, items, parts, marks, total, cb, stop, display_items=None):
    from batch741 import row

    o = b["opts"]
    deep = o["shotcraft744"] == "deep"
    notes = []
    evidence = {}
    labels = []
    cb(0.968, "Shotcraft · đối chiếu tệp xuất với timeline")
    if o["format"] != "video":
        srt = next(folder.glob("*.srt"))
        cues = parse_subtitles(srt.read_text(encoding="utf-8-sig"))
        checked_cues = items if display_items is None else display_items
        need(len(cues) == len(checked_cues), "B2 · SRT thiếu hoặc thừa câu.")
        for i, (a, z) in enumerate(zip(cues, checked_cues), 1):
            need(all(abs(a[k] - z[k]) <= 0.0011 for k in ("start", "end")), f"B2 · Sai mốc câu {i} của SRT.")
            need(a["text"].split() == z["text"].split(), f"B2 · Khác nội dung câu {i} của SRT.")
        evidence.update(srt_sha256=digest(srt))
        labels.append(f"{len(items)} câu SRT khớp")
    if o["format"] != "srt":
        movie = next(f for f in folder.iterdir() if f.suffix in (".mp4", ".mkv"))
        samples = frames(movie, parts, marks, items, total, folder, deep, stop, cb)
        notes.extend(samples.pop("flags"))
        if samples["requested"] > samples["measured"]:
            notes.append("Q2 · Có khung chưa đọc được. Kiểm tra tốc độ khung biến đổi.")
        evidence["frames"] = samples
        labels.append(f'{samples["measured"]} khung đo hình')
        if deep:
            cb(0.985, "Shotcraft · đo năng lượng trên tiếng thành phẩm")
            try:
                stats = final_audio(movie, total, stop)
                evidence["audio"] = stats
                if stats["sample_peak_dbfs"] > -0.1:
                    notes.append("A6 · Đỉnh âm sát hoặc vượt 0 dBFS. Nghe thử và giảm âm lượng nếu rè.")
                if stats["rms_dbfs"] < -42:
                    notes.append("A6 · Tiếng thành phẩm nhỏ.")
                labels.append(f'đỉnh {stats["sample_peak_dbfs"]:.1f} dBFS')
            except ValueError as exc:
                if "Audio is empty or silent" not in str(exc):
                    raise
                need(
                    o["mode"] == "vietsub" or not o["voice_gain"], "A6 · Thành phẩm im lặng dù đã bật giọng."
                )
                notes.append("A6 · Thành phẩm im lặng, kiểm tra âm gốc.")
            except (subprocess.SubprocessError, OSError, IndexError) as exc:
                raise ValueError(
                    "Shotcraft · A6 · Không đo được tiếng bản xuất. Kiểm tra FFmpeg và rãnh âm."
                ) from exc
    result = report("B2 · A6 · Q2", " · ".join(labels), notes, **evidence)
    checks = [
        dict(episode=j, stages={k: x for k, x in row(b, q).get("qc744", {}).items() if k != "8"})
        for j, q in zip([e for _, e in marks], paths)
    ]
    output = dict(
        shotcraft="Vincentwei1021/video-shotcraft @ 94b137823f3ecc727b72b15bab47877f99f4d2b2",
        level=o["shotcraft744"],
        duration=total,
        episodes=checks,
        final=result,
        limitation="Đối chiếu tên, tính đúng của lời, chủ ý cảnh tối, độ rõ phụ đề và chất lượng giọng cần người xem. Thời gian khung MKV dùng FPS trung bình.",
    )
    (folder / "Shotcraft_bao_cao.json.txt").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8-sig"
    )
    import deep_anime753 as _da_ver
    lines = [f"SHOTCRAFT  /  REVIEW STUDIO {_da_ver.ENGINE_VERSION}", "Kiểm tra tại máy · " + o["shotcraft744"], ""]
    for check in checks:
        lines.append("Tập " + str(check["episode"]))
        for k, x in check["stages"].items():
            lines.extend(
                [
                    f'  {k} · {x["code"]} · {x["summary"]} · {x["count"]} lưu ý',
                    *("    " + t for t in x["notes"]),
                ]
            )
    lines.extend(["Bước 8 · " + result["summary"], *notes, output["limitation"]])
    (folder / "Shotcraft_bao_cao.txt").write_text("\n".join(lines), encoding="utf-8-sig")
    return result
