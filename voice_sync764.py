"""Verify actual local narration; text-only fixtures are not media QA."""
from difflib import SequenceMatcher
import math
import re
import unicodedata

CPS = 18


def tokens(s):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", str(s)).casefold())


def compare_voice(expected, heard, duration):
    want = tokens(expected)
    spans = []
    prior = 0.
    if not want or not math.isfinite(duration) or duration <= 0:
        return dict(status="NOT_CHECKED", reason="Thiếu lời hoặc thời lượng để đối chiếu.")
    for raw, a, b in heard:
        t = tokens(raw)
        if not t:
            continue
        if (len(t) != 1 or not math.isfinite(a) or not math.isfinite(b)
            or a < prior - .035 or a < -.035 or b > duration + .035 or b <= a):
            return dict(status="NOT_CHECKED", reason="ASR không trả mốc từ hợp lệ.")
        a, b = max(0., a, prior), min(b, duration)
        if b <= a:
            return dict(status="NOT_CHECKED", reason="Mốc từ ASR không hợp lệ.")
        spans.append((t[0], a, b))
        prior = b
    got = [x[0] for x in spans]
    if want != got:
        diffs = [{"expected": want[i:j], "heard": got[k:l]}
                 for op, i, j, k, l in SequenceMatcher(None, want, got, autojunk=False).get_opcodes()
                 if op != "equal"]
        return dict(status="FAIL", reason="Từ nghe được không khớp lời.", differences=diffs)
    rate = len(spans) * 60 / (spans[-1][2] - spans[0][1])
    return dict(status="PASS", words=spans, syllables_per_min=round(rate, 2),
                scope="ASR xác minh từ và mốc từ, không xác nhận âm vị.")


def audit_wav(path, expected, duration, model, stop):
    from config import check_cancelled, RenderCancelledError
    try:
        from faster_whisper import WhisperModel
        from script_generator import _ASR_LOCK, _subtitle_whisper_engine
        from cpu738 import slot
        with _ASR_LOCK, slot(stop):
            check_cancelled(stop)
            engine = _subtitle_whisper_engine(WhisperModel, model, "cpu", "balanced", force_local=True)
            stream, _ = engine.transcribe(str(path), language="vi", word_timestamps=True,
                                          condition_on_previous_text=False, beam_size=3, vad_filter=False)
            words = []
            for part in stream:
                check_cancelled(stop)
                words.extend((w.word, float(w.start), float(w.end)) for w in part.words or ())
        return compare_voice(expected, words, duration)
    except RenderCancelledError:
        raise
    except Exception as exc:
        return dict(status="NOT_CHECKED", reason=f"ASR cục bộ không xác minh được WAV: {type(exc).__name__}")


def caption_speed(text, start, end):
    chars = len(unicodedata.normalize("NFC", " ".join(text.split())))
    return chars / (end - start) if end > start else math.inf


def measured_display_cues(text, words, *, origin, tempo, bound_end, cps=CPS):
    if not words or not math.isfinite(tempo) or tempo <= 0:
        return None
    visible = text.split()
    n = len(visible)
    if n != len(words) or any(tokens(t) != [w[0]] for t, w in zip(visible, words)):
        return None
    starts = [math.ceil((origin + w[1] / tempo) * 1000 - 1e-7) for w in words]
    ends = [math.ceil((origin + w[2] / tempo) * 1000 - 1e-7) for w in words]
    bound = math.floor(bound_end * 1000 + 1e-7)
    if starts[0] < 0 or ends[-1] > bound or any(a > b for a, b in zip(starts, starts[1:])):
        return None
    best = {n: (0, 0, None)}
    for i in reversed(range(n)):
        for j in range(i + 1, min(n, i + 20) + 1):
            if j not in best:
                continue
            txt = " ".join(visible[i:j])
            chars = len(unicodedata.normalize("NFC", txt))
            if chars > 84:
                break
            end = max(ends[j - 1], starts[i] + 500, starts[i] + math.ceil(chars * 1000 / cps))
            if end > min(starts[i] + 6500, starts[j] if j < n else bound):
                continue
            cand = (best[j][0] + 1, best[j][1] + int(not txt.endswith((".", ",", "!", "?", "…"))), (j, end, txt))
            if i not in best or cand[:2] < best[i][:2]:
                best[i] = cand
    if 0 not in best:
        return None
    out, i = [], 0
    while i < n:
        j, end, txt = best[i][2]
        out.append(dict(text=txt, start=starts[i] / 1000, end=end / 1000))
        i = j
    return out
