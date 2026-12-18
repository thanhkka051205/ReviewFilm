"""Local raster OCR. One tessdata instance per task, never call the network."""

import hashlib, os, re, unicodedata

os.environ.setdefault("OMP_THREAD_LIMIT", "2")
from pathlib import Path
from config import check_cancelled, RenderCancelledError

ROOT = Path(__file__).resolve().parent / "vendor" / "ocr742"
CODES = {"vi": "vie", "ja": "jpn", "zh": "chi_sim", "ko": "kor", "en": "eng"}


def installed():
    try:
        from tesserocr import PyTessBaseAPI

        return all((ROOT / (c + ".traineddata")).is_file() for c in CODES.values())
    except (ImportError, OSError):
        return False


def regions(image):
    # Limit the high contrast pass to bands of subtitle-sized glyphs.
    import cv2, numpy as np

    h, w = image.shape[:2]
    b, g, r = cv2.split(image)
    mask = (
        (g > 169) & (r > 169) & (((b > 157) & ((np.maximum(r, g).astype("int16") - b) < 64)) | (b < 115))
    ).astype("uint8") * 255
    # Avoid connecting white letters to yellow graphics behind their outline.
    white = (np.minimum(np.minimum(r, g), b) > 139).astype("uint8") * 255
    from ocr743 import isolate

    numw, labels_w, stats_w, _ = cv2.connectedComponentsWithStats(white, 8)
    band = isolate(image, white, stats_w, labels_w)
    if band is not None:
        return band
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    from ocr743 import isolate

    line743 = isolate(image, mask, stats, labels)
    if line743 is not None:
        return line743
    ok = np.zeros(num, dtype=np.uint8)
    valid = []
    for j, (x, y, sw, sh, area) in enumerate(stats[1:], 1):
        if sw <= w * 0.087 and sh <= w * 0.092 and area >= 2 and area < 0.0032 * w * w:
            ok[j] = 255
            if sh >= max(5, w * 0.009) and area > 6:
                valid.append((x, y, sw, sh))
    if not valid:
        return None
    clean = ok[labels]
    # Keep nearby punctuation and accents, including detached Vietnamese marks.
    line = cv2.dilate(clean, cv2.getStructuringElement(cv2.MORPH_RECT, (max(5, w // 42), max(3, w // 105))))
    cnt, _ = cv2.findContours(line, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = [cv2.boundingRect(c) for c in cnt]
    boxes = [
        (x, y, b, a)
        for x, y, b, a in boxes
        if b >= w * 0.037 and a >= w * 0.015 and a < w * 0.18 and b * a < w * h * 0.93
    ]
    if not boxes:
        return None
    left = max(0, min(x for x, y, b, a in boxes) - 5)
    top = max(0, min(y for x, y, b, a in boxes) - 4)
    right = min(w, max(x + b for x, y, b, a in boxes) + 5)
    bot = min(h, max(y + a for x, y, b, a in boxes) + 4)
    return cv2.copyMakeBorder(
        255 - clean[top:bot, left:right], 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255
    )


def decode(api, im):
    from PIL import Image
    import cv2

    if im is None or not im.size:
        return "", 0
    if im.shape[1] < 1000:
        im = cv2.resize(im, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
    api.SetImage(Image.fromarray(im))
    raw = unicodedata.normalize("NFC", " ".join(api.GetUTF8Text().split()))
    confidence = api.MeanTextConf()
    if not re.search(r"[^\W\d_]", raw) or len(raw) > 220:
        return "", 0
    return raw, confidence


def read_frame(api, path, quality):
    import cv2, numpy as np

    im = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    if im is None:
        raise ValueError("Không đọc được ảnh " + path.name)
    layer = regions(im)
    text, score = decode(api, layer)
    if (layer is not None and score < 53) or quality == "accurate":
        # The secondary pass also handles colored letters and dark captions on white.
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        other, prob = decode(api, gray)
        if prob > max(score, 74):
            text, score = other, prob
    from ocr743 import bad_shape, clean

    text = clean(text)
    if score < 53 or (
        score < 70
        and (bad_shape(text) or (len(text) < 4 and not re.search("[đơưăạ-ỹぁ-ヿ一-鿿가-힣]", text, re.I)))
    ):
        return "", score
    return text, score


def read(video, work, duration, lang, quality, region, stop, cb):
    from subtitle732 import read_json, atomic_json, sample_cues, acquired, OCR_LOCK
    from hardsub731 import sample_frames
    from cpu738 import slot
    from tesserocr import PyTessBaseAPI, PSM

    step = {"fast": 0.75, "balanced": 0.5, "accurate": 0.25}[quality]
    with acquired(OCR_LOCK, stop), slot(stop):
        frames = sample_frames(
            video, work, duration, step, region == "full", stop, lambda v, t: cb(v * 0.22, t) if cb else None
        )
        if not frames:
            raise ValueError("FFmpeg không trích được ảnh.")
        if lang == "auto":
            lang = language_probe(frames, stop, cb)
        if lang not in CODES:
            raise ValueError("Hãy chọn ngôn ngữ OCR có trong bộ cài.")
        code = CODES[lang]
        cache = work / "ocr742"
        cache.mkdir(exist_ok=True)
        rows = []
        weak = []
        hits = 0
        with PyTessBaseAPI(path=str(ROOT), lang=code, psm=PSM.SINGLE_BLOCK) as api:
            for i, (ts, path) in enumerate(frames, 1):
                check_cancelled(stop)
                signature = hashlib.sha256(
                    (code + quality + "ocr743.5").encode() + path.read_bytes()
                ).hexdigest()
                dest = cache / (signature + ".json")
                value = read_json(dest)
                if value is None:
                    value = read_frame(api, path, quality)
                    atomic_json(dest, value)
                else:
                    hits += 1
                text, score = value
                if score and score < 60:
                    weak.append(round(ts, 3))
                rows.append((ts, text))
                if cb and (i % 12 == 1 or i == len(frames)):
                    cb(
                        0.13 + 0.86 * i / len(frames),
                        f"Đọc chữ {lang} · {i}/{len(frames)} ảnh · dùng lại {hits}",
                    )
        from ocr743 import recover

        samples = sample_cues(rows, duration, step)
        result, check = recover(samples)
        atomic_json(work / "ocr743_audit.json", dict(samples=samples, review=check))
        if duration >= 60 and result:
            short = sum(c["end"] - c["start"] <= step * 1.12 for c in result)
            visible = sum(c["end"] - c["start"] for c in result)
            if short > len(result) * 0.63 or visible < duration * 0.038:
                raise ValueError(
                    "Chữ hình quá rời rạc hoặc thưa. Xem ocr743_audit.json, thử vùng khác hoặc Paddle."
                )
        atomic_json(
            work / "screen742.json",
            dict(
                engine="tesserocr",
                lang=lang,
                region=region,
                step=step,
                frames=len(rows),
                reused=hits,
                weak=weak,
                count=len(result),
            ),
        )
        if not result or (duration > 90 and len(result) < max(2, duration / 100)):
            raise ValueError("Quá ít chữ. Đổi ngôn ngữ OCR, vùng đọc, dùng Paddle trực tiếp hoặc nhập SRT.")
        return result


def acquire(video, work, duration, lang, quality, engine, region, stop, cb):
    import subtitle732 as s
    from source738 import deterministic

    if lang == "zh-tw":
        lang = "zh"
    status = s.local_status()
    if lang == "auto" and (engine == "paddle" or not installed()):
        lang = "vi"
    choices = []
    if engine == "smart":
        if installed():
            choices.append("raster")
        if status["vse"] and lang != "auto":
            choices.append("paddle")
        if status["tesseract"] and not installed():
            choices.append("tesseract")
    else:
        choices = [engine]
    problems = []
    for pick in choices:
        try:
            if cb:
                cb(0.01, "Đọc chữ bằng " + pick + " · bỏ qua VideoSubFinder")
            if pick == "raster":
                cues = read(video, work, duration, lang, quality, region, stop, cb)
                label = "FFmpeg + Tesseract 7.43"
            elif pick == "paddle":
                cues = s.run_vse(video, work, duration, lang, quality, region, stop, cb, direct=True)
                label = "PaddleOCR trực tiếp"
            else:
                cues = s.run_tesseract(video, work, duration, lang, quality, region, stop, cb)
                label = "Tesseract CLI"
            if not cues:
                raise ValueError("Không có câu hợp lệ.")
            from ocr743 import corrupt

            if corrupt(cues):
                raise ValueError("OCR có nhiều mảnh chữ hỏng. Kiểm tra ngôn ngữ và vùng đọc.")
            return cues, label + " · mốc lấy mẫu"
        except RenderCancelledError:
            raise
        except Exception as exc:
            if deterministic(exc):
                raise
            problems.append(pick + ": " + str(exc)[:240])
    raise ValueError(
        "Không lấy được chữ hình. Chạy CAI_OCR_742.bat, chỉnh vùng/ngôn ngữ hoặc nhập SRT từ Subtitle Edit. "
        + " | ".join(problems)
    )


def language_probe(frames, stop, cb=None):
    """Compare OCR from multiple writing systems on the same sparse candidate bands."""
    import cv2, numpy as np
    from tesserocr import PyTessBaseAPI, PSM
    from viet742 import vietnamese

    if not frames:
        return "vi"
    seen = set()
    candidates = []
    for i in range(min(100, len(frames))):
        check_cancelled(stop)
        _, path = frames[int((i + 0.5) * len(frames) / min(100, len(frames)))]
        masked = regions(cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR))
        if masked is None:
            continue
        h = hashlib.sha256(masked.tobytes()).digest()
        if h not in seen:
            seen.add(h)
            candidates.append(masked)
        if len(candidates) >= 7:
            break
    if not candidates:
        return "vi"
    scores = {}
    scripts = {"ja": "[ぁ-ヿ]", "ko": "[가-힣]", "zh": "[一-鿿]", "en": "[a-zA-Z]"}
    for lang, code in CODES.items():
        if cb:
            cb(0.1, "Dò ngôn ngữ chữ · thử " + lang)
        with PyTessBaseAPI(path=str(ROOT), lang=code, psm=PSM.SINGLE_BLOCK) as api:
            score = 0
            for layer in candidates:
                check_cancelled(stop)
                txt, conf = decode(api, layer)
                if conf < 40:
                    continue
                likely = vietnamese(txt) if lang == "vi" else bool(re.search(scripts[lang], txt))
                score += conf + (25 if likely and lang in ("ja", "vi", "ko") else 7 if likely else -25)
            scores[lang] = score
    return max(scores, key=scores.get)
