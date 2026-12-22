"""v7.46 Deep OCR Subtitle Cleaner & OP/ED Trailer Stripper.

Fixes the exact issues found in real Anime VietSub OCR output (e.g., Kyoufu Collector Ep 2):
1. Detects & removes Opening (OP), Ending (ED), next-episode trailer, and NHK logo cues
   BEFORE scene/script generation.
2. Removes pure symbol/single-character OCR blips, high-noise garbage lines, and reversed
   fade/mirror OCR strings (e.g., 'nềyugn iời ót ioS', 'uếihc gnóhP').
3. Collapses rapid-fire 0.5s OCR flicker duplicates, keeping the cleanest cue.
4. Repairs common Vietnamese OCR typos and anime character names.
5. Provides a TTS-safe text sanitizer so VieNeu never crashes on corrupt OCR tokens.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from typing import Iterable


@dataclass
class Cue:
    start: float
    end: float
    text: str


# Common OCR character/word misreads in Vietnamese anime hardsubs.
OCR_WORD_FIXES: list[tuple[str, str]] = [
    (r"\bEushigi\b", "Fushigi"),
    (r"\bJ[ïîìí]immy(?:-san)?\b", "Jimmy"),
    (r"\bJimmwy\b", "Jimmy"),
    (r"\blz(?:umi|u?mni)\b", "Izumi"),
    (r"\bIzưmi\b", "Izumi"),
    (r"\b(?:Savurit|Sayutril)\b", "Sayuri"),
    (r"\bKr?irr?ko\b", "Kiriko"),
    (r"\bH[ỉìí]mitsu\b", "Himitsu"),
    (r"\bN\s*nokả-chan\b", "Nanoka-chan"),
    (r"\bNano\s*a-\s*han\b", "Nanoka-chan"),
    (r"\bthông\s+mỉnh\b", "thông minh"),
    (r"\bmấy\s+tắm\b", "mấy tấm"),
    (r"\blưng\s+linh\b", "lung linh"),
    (r"\bnhí\s*,", "nhỉ,"),
    (r"\bnứa\s+đêm\b", "nửa đêm"),
    (r"\brên\s+rí\b", "rên rỉ"),
    (r"\bbắt\s+thường\b", "bất thường"),
    (r"\bchêt\s+người\b", "chết người"),
    (r"\btrừm\s+mũ\s+đen\b", "trùm mũ đen"),
    (r"\bphán\s+chiếu\b", "phản chiếu"),
    (r"\bphán\s+chiêu\b", "phản chiếu"),
    (r"\bphán\s+đối\b", "phản đối"),
    (r"\bvị\s+thân\b", "vị thần"),
    (r"\bbị\s+nguyên\b", "bị nguyền"),
    (r"\blời\s+nguyên\b", "lời nguyền"),
    (r"\bnguyên\s+rửa\b", "nguyền rủa"),
    (r"\bxin\s+lôi\b", "xin lỗi"),
    (r"\bTính\s+táo\b", "Tỉnh táo"),
    (r"\bchỉ\s+mang\b", "chị mang"),
    (r"\bem\s+cảm\s+ơn\s+chỉ\b", "Em cảm ơn chị"),
    (r"\bkhông\s+tỉn\b", "không tin"),
    (r"\bcứ\s+đúng\b", "có đúng"),
    (r"\bmặc\s+bây\b", "mắc bẫy"),
    (r"\bRất\s+cuộc\b", "Rốt cuộc"),
    (r"\bnhự\s+họ\b", "như họ"),
    (r"\bxưông\b", "xuống"),
    (r"\bcái\s+hô\b", "cái hố"),
    (r"\bmuôn\s+biệt\b", "muốn biết"),
    (r"\bmuôn\s+cứu\b", "muốn cứu"),
    (r"\bđêu\s+làm\s+bằng\s+gô\b", "đều làm bằng gỗ"),
    (r"\bchưa\s+tốt\b", "chưa tốt"),
    (r"\bcứa\s+rôi\s+rà\b", "cửa rồi mà"),
    (r"\bbô\s+mẹ\b", "bố mẹ"),
    (r"\bThói\s+đi\b", "Thôi đi"),
    (r"\btrò\s+đừa\b", "trò đùa"),
    (r"\bngớ\s+ngấn\b", "ngớ ngẩn"),
    (r"\bđọc\s+tôi\b", "đọc tôi"),
    (r"\bđã\s+đủ\s+bảy\s+ngày\b", "đã đủ bảy ngày"),
    (r"\bcô\s+bé\s+ấy\b", "cô bé ấy"),
    (r"\bthành\s+phó\b", "thành phố"),
    (r"\bbí\s+ân\b", "bí ẩn"),
    (r"\bnôi\s+giận\b", "nổi giận"),
    (r"\bđình\s+chí\b", "đình chỉ"),
    (r"\bđính\s+lời\s+nguyền\b", "dính lời nguyền"),
    (r"\bthế\s+giới\s+phản\s+chi\b", "thế giới phản chiếu"),
    (r"\bThể\s+giới\s+phản\s+chiếu\s+ưÈ\b", "Thế giới phản chiếu ư?"),
    (r"\bkhông\s+sao\s+chứt\b", "không sao chứ?"),
    (r"\bSao\s+cơ€\?\b", "Sao cơ?"),
    (r"(?i)(?:đài\s+)?\bNHK\b", "đài truyền hình Nhật Bản"),
]

_GARBAGE_CHARS_RE = re.compile(r"[#°ˆ˜€£ŸŒƑ§¶¤¢¥~`^|\\/<>{}\[\]]")
_REVERSED_HINT_RE = re.compile(
    r"\b(?:nềyugn|péhc|uếihc|uêihc|gnóhP|ioS|ihG|iời|nằg|gnôhk|gnụhk|tậht)\b",
    re.I,
)
_LOGO_LINE_RE = re.compile(r"(#8lF|nhk\s*$|^copyright|^subteam|^vietsub|^animet)", re.I)


def parse_srt_time(ts: str) -> float:
    ts = ts.strip().replace(".", ",")
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def fmt_srt_time(sec: float) -> str:
    n = max(0, round(float(sec) * 1000))
    return f"{n // 3600000:02d}:{(n // 60000) % 60:02d}:{(n // 1000) % 60:02d},{n % 1000:03d}"


def parse_srt(content: str) -> list[Cue]:
    cues: list[Cue] = []
    blocks = re.split(r"\r?\n\s*\r?\n", content.strip())
    for b in blocks:
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        if not lines:
            continue
        t_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if t_idx < 0:
            continue
        a, z = [x.strip() for x in lines[t_idx].split("-->", 1)]
        txt = " ".join(lines[t_idx + 1 :]).strip()
        if not txt:
            continue
        try:
            start, end = parse_srt_time(a), parse_srt_time(z)
        except ValueError:
            continue
        if end <= start:
            continue
        cues.append(Cue(start=start, end=end, text=txt))
    return cues


def format_srt(cues: Iterable[Cue]) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        out.append(f"{i}\n{fmt_srt_time(c.start)} --> {fmt_srt_time(c.end)}\n{c.text.strip()}")
    return "\n\n".join(out) + ("\n" if out else "")


def sanitize_for_tts(text: str) -> str:
    """Strip non-speakable OCR symbols so TTS never fails or produces garbage audio."""
    t = str(text or "")
    t = _GARBAGE_CHARS_RE.sub(" ", t)
    t = t.replace("“", '"').replace("”", '"').replace("…", "...").replace("‘", "'").replace("’", "'")
    t = re.sub(r"\s*[\(\)\[\]]\s*", " ", t)
    t = re.sub(r"[\"']+", " ", t)
    for pat, repl in OCR_WORD_FIXES:
        t = re.sub(pat, repl, t, flags=re.I)
    t = re.sub(r"\s+([,.?!:;])", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def noise_score(text: str) -> float:
    """Return 0.0 (clean) to 1.0 (pure OCR garbage)."""
    raw = str(text or "").strip()
    if not raw:
        return 1.0
    if _REVERSED_HINT_RE.search(raw) or _LOGO_LINE_RE.search(raw):
        return 1.0
    if re.search(r"\?[,.]|[a-zÀ-ỹ]\.[a-zÀ-ỹ]|g-\.|\b[a-z]{1,2}\s+[a-z]{1,2}$", raw, re.I) and len(raw) <= 28:
        return 0.65
    if False:
        return 1.0
    bad_chars = len(_GARBAGE_CHARS_RE.findall(raw))
    letters = len(re.findall(r"[A-Za-zÀ-ỹ]", raw))
    non_space = max(1, len(re.sub(r"\s+", "", raw)))
    if letters < 2:
        return 1.0
    # Detect random mixed-case gibberish bursts like 'giŸFé', 'mpt8ìm', 'tpriđ'
    weird_tokens = 0
    tokens = re.findall(r"\S+", raw)
    for tok in tokens:
        # Case-sensitive mid-word uppercase (e.g. 'ậBìm', 'giŸFé', 'đụ') or digits inside letters ('mpt8ìm')
        if re.search(r"[a-zà-ỹ][A-Z]|[A-Za-z]\d[A-Za-z]|\d[A-Za-zà-ỹ]{2}|[bcdfghjklmnpqrstvwxzđ]{3,}|[bcdfghjklmnpqrstvwxz]đ|đ[bcdfghjklmnpqrstvwxz]", tok):
            if not re.search(r"^(?:nghi|nghê|nghệ|nghị|nghĩ|nghề|nghiê|chuy|truy|thuy|khuy|nhuy|nguy|khuấ|xuyê|tuyệ|huyế)", tok, re.I):
                weird_tokens += 1
        elif len(tok) >= 4 and not re.search(r"[aeiouyáàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ]", tok, re.I):
            weird_tokens += 1
    ratio_bad = bad_chars / non_space
    ratio_weird = weird_tokens / max(1, len(tokens))
    if weird_tokens >= 1 and len(tokens) <= 5:
        return max(0.5, min(1.0, ratio_bad * 3.0 + ratio_weird * 1.2))
    return min(1.0, ratio_bad * 3.0 + ratio_weird * 1.0)


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9à-ỹ]+", "", text.lower())


def detect_op_ed_zones(cues: list[Cue], total_duration: float | None = None) -> list[tuple[float, float, str]]:
    """Detect Opening (OP), Ending (ED), and trailer/logo zones automatically from cue gaps + noise."""
    if not cues:
        return []
    total = float(total_duration or cues[-1].end)
    zones: list[tuple[float, float, str]] = []

    # 1. Opening (OP): look for a 45–130s sparse/noisy gap inside the first 4 minutes
    early = [c for c in cues if c.start <= min(260.0, total * 0.35)]
    if len(early) >= 2:
        # Mark noisy short blips (<=1.0s and <=5 chars) inside first 2:40 as skippable during gap detection
        speech_early = [c for c in early if not (c.end - c.start <= 1.0 and len(c.text.strip()) <= 5)]
        for a, b in zip(speech_early, speech_early[1:]):
            gap = b.start - a.end
            if 45.0 <= gap <= 135.0 and a.end <= 150.0 and b.start <= 240.0:
                zones.append((round(a.end, 3), round(b.start, 3), "OP/Trailer đầu"))
                break

    # 2. Ending (ED) & Logo: look for final tail gap >= 35s or noisy logo cues near end
    late_start = max(0.0, total - 240.0)
    speech_late = [
        c for c in cues
        if c.start >= late_start and noise_score(c.text) < 0.65 and len(c.text.strip()) >= 4
    ]
    if speech_late:
        last_real = speech_late[-1]
        if total - last_real.end >= 35.0:
            zones.append((round(last_real.end, 3), round(total + 5.0, 3), "ED/Trailer cuối"))

    return zones


def _in_zones(cue: Cue, zones: list[tuple[float, float, str]]) -> bool:
    mid = (cue.start + cue.end) / 2.0
    return any(a <= mid <= b for a, b, _ in zones)


def clean_cues(
    cues: list[Cue],
    total_duration: float | None = None,
    strip_op_ed: bool = True,
    extra_zones: list[tuple[float, float]] | None = None,
) -> tuple[list[Cue], dict]:
    """Full cleaning pipeline: OP/ED cut -> noise filter -> OCR typo fix -> flicker dedupe."""
    stats = {
        "input_cues": len(cues),
        "op_ed_zones": [],
        "removed_op_ed": 0,
        "removed_noise": 0,
        "removed_duplicates": 0,
        "output_cues": 0,
    }
    zones: list[tuple[float, float, str]] = []
    if strip_op_ed:
        zones.extend(detect_op_ed_zones(cues, total_duration=total_duration))
    for a, b in (extra_zones or []):
        zones.append((float(a), float(b), "custom"))
    stats["op_ed_zones"] = [(a, b, lbl) for a, b, lbl in zones]

    stage1: list[Cue] = []
    for c in cues:
        if zones and _in_zones(c, zones):
            stats["removed_op_ed"] += 1
            continue
        raw = c.text.strip()
        ns = noise_score(raw)
        if ns >= 0.42:
            stats["removed_noise"] += 1
            continue
        cleaned = sanitize_for_tts(raw)
        if len(re.findall(r"[A-Za-zÀ-ỹ]", cleaned)) < 2:
            stats["removed_noise"] += 1
            continue
        # Remove short <=0.6s OCR flicker scraps that still have bad punctuation or <=4 chars
        if (c.end - c.start) <= 0.6 and len(cleaned) <= 6 and not re.match(r"^(Hả|Ừ|Dạ|À|Vâng|Không|Mẹ|Chị|Ông|Ê)[.?!]?$", cleaned, re.I):
            stats["removed_noise"] += 1
            continue
        stage1.append(Cue(start=c.start, end=c.end, text=cleaned))

    # Collapse rapid-fire OCR flicker duplicates within 2.5 seconds
    deduped: list[Cue] = []
    for c in stage1:
        if deduped:
            prev = deduped[-1]
            gap = c.start - prev.end
            if gap <= 2.5:
                k1, k2 = _norm_key(prev.text), _norm_key(c.text)
                if k1 and k2:
                    sim = SequenceMatcher(None, k1, k2).ratio()
                    is_sub = (k1 in k2 or k2 in k1) and min(len(k1), len(k2)) >= 5
                    if sim >= 0.68 or is_sub:
                        # Keep whichever string is cleaner & fuller
                        score_prev = (1.0 - noise_score(prev.text), len(prev.text))
                        score_curr = (1.0 - noise_score(c.text), len(c.text))
                        if score_curr >= score_prev:
                            prev.text = c.text
                        prev.end = max(prev.end, c.end)
                        stats["removed_duplicates"] += 1
                        continue
        deduped.append(c)

    stats["output_cues"] = len(deduped)
    return deduped, stats


def clean_srt_text(content: str, total_duration: float | None = None, strip_op_ed: bool = True) -> tuple[str, dict]:
    cues = parse_srt(content)
    cleaned, stats = clean_cues(cues, total_duration=total_duration, strip_op_ed=strip_op_ed)
    return format_srt(cleaned), stats
