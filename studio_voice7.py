"""Audio integration for the bundled CIT core and external voiceovers."""

from pathlib import Path
from tempfile import TemporaryDirectory
from functools import lru_cache
import json, re, unicodedata
import numpy as np
import soundfile as sf
from config import check_cancelled, run_cancellable_subprocess
import studio_quota as quota

TURBO = "VieNeu-TTS v3 Turbo"
NANO = "VieNeu-TTS v3 Nano"
CATALOG = json.loads(Path(__file__).with_name("voice_catalog.json").read_text(encoding="utf-8"))
SAMPLES = json.loads(Path(__file__).with_name("genre_samples.json").read_text(encoding="utf8"))
NATIVE = ("vieneu_tts", "vieneu_clone")
CIT = NATIVE
FITTED = (*CIT, "external")


def pace(samples):
    """Cut only model padding and long near-silent gaps at 24 kHz."""
    data = np.asarray(samples, dtype=np.float32).reshape(-1)
    if not len(data) or not np.isfinite(data).all():
        raise ValueError("Dữ liệu giọng bị lỗi.")
    peaks = np.max(np.abs(np.pad(data, (0, (-len(data)) % 240)).reshape(-1, 240)), axis=1)
    voiced = np.flatnonzero(peaks > max(0.0008, float(peaks.max()) * 0.004))
    if not len(voiced):
        raise ValueError("Tệp chỉ chứa khoảng lặng.")
    a = max(0, int(voiced[0] - 1) * 240)
    parts = []
    for i in np.flatnonzero(np.diff(voiced) > 92):
        parts.append(data[a : (voiced[i] + 31) * 240])
        a = (voiced[i + 1] - 30) * 240
    parts.append(data[a : (voiced[-1] + 2) * 240])
    return np.concatenate(parts)


@lru_cache(maxsize=1)
def load_engine(model, threads):
    from vieneu import Vieneu

    quota.progress(f"Nạp {model} · Lần đầu cần mạng để tải dữ liệu.")
    if model == NANO:
        return Vieneu(mode="v3nano", threads=threads, steps=12)
    return Vieneu(mode="v3turbo", backend="onnx", device="cpu", precision="int8", threads=threads)


def synthesize(text, voice, ref, dest, cancel, speed=1, model=TURBO, threads=0, memory=None):
    from tts_omnivoice import _read_audio, _VIENEU_LOCK

    if memory is None:
        memory = {}
    from cpu738 import enabled, inference_threads, slot
    if enabled():threads=inference_threads()
    with _VIENEU_LOCK, slot(cancel):
        check_cancelled(cancel)
        tts = load_engine(model, threads)
        if ref:
            key = (model, ref)
            if key not in memory:
                sample = dest.with_suffix(".sample.wav")
                run_cancellable_subprocess(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-y",
                        "-nostdin",
                        "-i",
                        str(ref),
                        "-vn",
                        "-t",
                        "30",
                        "-ac",
                        "1",
                        "-ar",
                        str(tts.sample_rate),
                        str(sample),
                    ],
                    cancel_event=cancel,
                    timeout=40,
                )
                if sf.info(sample).duration < 2.5:
                    raise ValueError("Mẫu quá ngắn (tối thiểu 2,5 giây). Nên dùng 5–15 giây nói rõ, trọn câu, không nhạc.")
                emb, code = tts.encode_reference(str(sample), denoise=True)
                memory[key] = {"speaker_emb": emb, ("style" if model == NANO else "codes"): code}
            voice = memory[key]
        elif voice not in CATALOG[model]:
            raise ValueError(
                f"Giọng {voice} không có trong {model}. Nếu là giọng lưu riêng, hãy mở đúng model trong CIT và nạp lại giọng."
            )
        for attempt in range(2):
            check_cancelled(cancel)
            data = tts.infer(text, voice=voice, temperature=0.72 if attempt else 0.8)
            check_cancelled(cancel)
            if not len(data) or not np.isfinite(data).all():
                continue
            src = dest.with_suffix(".native.wav")
            sf.write(src, data, tts.sample_rate)
            audio, _ = _read_audio(src, dest, cancel, tempo=speed)
            try:
                audio = pace(audio)
            except ValueError:
                continue
            sec = len(audio) / 24000
            n = len(text.split())
            if sec > 0.14 and (n < 5 or n / (9 * speed) <= sec <= n / (1.25 * speed) + 1):
                return audio, sec
    raise ValueError(
        "Đã thử lại riêng câu này, âm thanh vẫn quá ngắn, quá dài hoặc trống. Kiểm tra cách đọc tên và câu kể."
    )


def normalize(text):
    return "".join(
        c for c in unicodedata.normalize("NFC", re.sub(r"<[^>]*>|\{[^}]*\}", "", text)).casefold() if c.isalnum()
    )


def match_lines(lines, cues, duration):
    """Map approved sentence boundaries onto word or SRT ranges, checking every line."""
    from rapidfuzz.distance import Levenshtein

    words = [normalize(x) for x in lines]
    if not all(words):
        raise ValueError("Có câu chỉ chứa dấu câu.")
    clock = []
    tokens = []
    end = 0
    for row in cues:
        a, b = float(row["start"]), float(row["end"])
        token = normalize(row["text"])
        if not token:
            continue
        if not (0 <= a < b <= duration + 0.08 and a >= end - 0.035) or len(clock) + len(token) > 100000:
            raise ValueError("SRT bản thu chồng mốc, vượt thời lượng hoặc quá dài.")
        a = max(end, a)
        end = min(duration, b)
        if end <= a:
            raise ValueError("Mốc giọng không đủ dài.")
        tokens.append(token)
        clock.extend(
            (a + (end - a) * i / len(token), a + (end - a) * (i + 1) / len(token)) for i in range(len(token))
        )
    expected, got = "".join(words), "".join(tokens)
    if (
        not got
        or not 0.8 <= len(got) / len(expected) <= 1.2
        or Levenshtein.normalized_similarity(expected, got, score_cutoff=0.82) < 0.82
    ):
        raise ValueError("Lời bản thu không khớp kịch bản. Dùng đúng SRT lời kể, không dùng phụ đề phim.")
    starts = np.full(len(expected), -1, dtype=int)
    for tag, i, j, u, v in Levenshtein.opcodes(expected, got):
        if tag == "equal":
            starts[i:j] = np.arange(u, v)
    offsets = np.cumsum([len(w) for w in words])
    bounds = [0]
    for hi in offsets[:-1]:
        left = starts[max(0, hi - 8) : hi]
        right = starts[hi : hi + 8]
        if not (left >= 0).any() or not (right >= 0).any():
            raise ValueError("Không xác định được điểm ngắt. Dùng SRT mỗi câu một mốc.")
        bounds.append((int(left[left >= 0][-1]) + 1 + int(right[right >= 0][0])) // 2)
    bounds.append(len(got))
    result = []
    for i, (x, y) in enumerate(zip(bounds, bounds[1:])):
        if y <= x or Levenshtein.normalized_similarity(words[i], got[x:y]) < (0.75 if len(words[i]) > 8 else 0.88):
            raise ValueError(f"Câu {i + 1} sai hoặc thiếu lời. Kiểm tra bản thu và SRT.")
        result.append((clock[x][0], clock[y - 1][1]))
    return result


def recognize(path, language, model, stop):
    from faster_whisper import WhisperModel
    from script_generator import _ASR_LOCK

    with _ASR_LOCK:
        check_cancelled(stop)
        pcm = path.with_suffix(".pcm")
        run_cancellable_subprocess(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-ar", "16000", "-ac", "1", "-f", "f32le", str(pcm)],
            cancel_event=stop,
        )
        engine = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=4)
        rows, _ = engine.transcribe(
            np.fromfile(pcm, dtype="<f4"),
            language=language,
            word_timestamps=True,
            condition_on_previous_text=False,
            beam_size=3,
        )
        words = []
        for row in rows:
            check_cancelled(stop)
            words.extend(dict(text=w.word, start=w.start, end=w.end) for w in row.words or [] if w.end > w.start)
        return words


def align(script, cfg, review, folder, stop, progress, location):
    from script_generator import parse_srt_file
    from tts_omnivoice import _read_audio

    lines = script.segments
    with TemporaryDirectory(dir=folder) as tmp:
        track = Path(tmp) / "voice.wav"
        quota.progress("Đối chiếu bản thu ngoài với từng câu đã duyệt")
        run_cancellable_subprocess(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-nostdin",
                "-i",
                str(cfg.ref_audio),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "24000",
                str(track),
            ],
            cancel_event=stop,
        )
        with sf.SoundFile(track) as src:
            secs = len(src) / 24000
            if cfg.external_srt:
                cues = parse_srt_file(Path(cfg.external_srt))
            else:
                quota.progress("Whisper đang lấy mốc từ trong bản thu ngoài")
                cues = recognize(
                    track, script.language, review.whisper_model if review else "large-v3-turbo", stop
                )
            spans = match_lines([s.narration_text for s in lines], cues, secs)
            for n, (seg, (start, end)) in enumerate(zip(lines, spans)):
                check_cancelled(stop)
                a = max(start - 0.12, (spans[n - 1][1] + start) / 2 if n else 0)
                b = min(end + 0.12, (end + spans[n + 1][0]) / 2 if n + 1 < len(lines) else secs)
                src.seek(round(a * 24000))
                audio = src.read(round(b * 24000) - src.tell(), dtype="float32")
                if len(audio) < 2400:
                    raise ValueError(f"Mốc quá ngắn ở câu {n + 1}.")
                if abs(cfg.speed - 1) > 0.001:
                    temp = Path(tmp) / "line.wav"
                    sf.write(temp, audio, 24000)
                    audio, _ = _read_audio(temp, Path(tmp) / "tempo.wav", stop, tempo=cfg.speed)
                audio = pace(audio)
                duration = len(audio) / 24000
                if duration < 0.14:
                    raise ValueError(f"Câu {n + 1} chỉ có khoảng lặng.")
                raw, meta = location(seg)
                raw.parent.mkdir(exist_ok=True, parents=True)
                marks = [
                    dict(
                        text=seg.narration_text,
                        start_offset=0,
                        end_offset=duration,
                        recording_in=start,
                        recording_out=end,
                    )
                ]
                if seg.pause_ms:
                    audio = np.pad(audio, (0, round(seg.pause_ms * 24)))
                sf.write(raw, audio, 24000)
                meta.write_text(json.dumps(marks, ensure_ascii=False), encoding="utf8")
                progress(n, (raw, len(audio) / 24000, marks))
