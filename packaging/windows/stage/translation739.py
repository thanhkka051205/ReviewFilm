"""Local subtitle translation with M2M100 / CTranslate2 on CPU.

Importing this module never downloads anything and never imports PyTorch or
Transformers.  The optional installer builds an INT8 model in a separate venv.
Translations are drafts: glossary checks identify omissions; they do not prove
meaning or automatically rewrite character names.

Tokenizer contract verified against the official M2M100Tokenizer implementation:
https://github.com/huggingface/transformers/blob/v4.48.3/src/transformers/models/m2m_100/tokenization_m2m_100.py
Encoder: [__source_language__] + SentencePiece pieces + [</s>].
Decoder: target_prefix=[__target_language__].  The returned prefix is removed
before decoding.  See https://opennmt.net/CTranslate2/guides/transformers.html#m2m-100
"""
from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import threading
import unicodedata


BASE = Path(__file__).resolve().parent
MODEL_ID = "facebook/m2m100_418M"
MODEL_DIR = BASE / "vendor" / "translation739" / "m2m100_418M"
READY_FILE = "studio_translation739.ready.json"
REQUIRED_FILES = ("model.bin", "config.json", "shared_vocabulary.json", "sentencepiece.bpe.model")
MIN_MODEL_BYTES = 32 * 1024 * 1024
MAX_SOURCE_PIECES = 512
MAX_OUTPUT_PIECES = 768
MAX_ROWS = 20000
LANGUAGES = frozenset(
    "af am ar ast az ba be bg bn br bs ca ceb cs cy da de el en es et fa ff fi fr fy ga gd "
    "gl gu ha he hi hr ht hu hy id ig ilo is it ja jv ka kk km kn ko lb lg ln lo lt lv mg "
    "mk ml mn mr ms my ne nl no ns oc or pa pl ps pt ro ru sd si sk sl so sq sr ss su sv "
    "sw ta th tl tn tr uk ur uz vi wo xh yi yo zh zu".split()
)
_ALIASES = {"zh-cn": "zh", "zh-tw": "zh", "zh-hans": "zh", "zh-hant": "zh",
            "vi-vn": "vi", "en-us": "en", "en-gb": "en", "ja-jp": "ja", "ko-kr": "ko"}
_LANG_TOKENS = frozenset(f"__{x}__" for x in LANGUAGES)
_LOCK = threading.RLock()
_CACHE = None
_LAST_ERROR = None


class TranslationUnavailable(RuntimeError):
    pass


class TranslationValidationError(ValueError):
    pass


def model_directory(value=None):
    return Path(value or os.environ.get("REVIEW_TRANSLATION_MODEL") or MODEL_DIR).expanduser().resolve()


def normalize_language(value):
    language = str(value or "").strip().lower().replace("_", "-")
    language = _ALIASES.get(language, language)
    if language in {"", "auto", "automatic"}:
        raise TranslationValidationError("M2M100 cần chọn ngôn ngữ lời thoại gốc; không dùng Tự động khi dịch.")
    if language not in LANGUAGES:
        raise TranslationValidationError(f"M2M100 chưa hỗ trợ mã ngôn ngữ: {language}.")
    return language


def _normalize_text(value):
    return unicodedata.normalize("NFC", value).strip()


def _dependency_available(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _read_manifest(directory):
    marker = directory / READY_FILE
    if not marker.is_file() or marker.stat().st_size > 1024 * 1024:
        raise TranslationUnavailable("Chưa có mô hình dịch đã cài xong. Chạy CAI_DICH_CPU_739.bat một lần có mạng.")
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise TranslationUnavailable("Thông tin cài mô hình dịch bị lỗi; chạy lại CAI_DICH_CPU_739.bat --rebuild.") from exc
    if (not isinstance(data, dict) or data.get("schema") != 1
            or data.get("model_id") != MODEL_ID or data.get("engine") != "ctranslate2"
            or data.get("quantization") != "int8" or data.get("device") != "cpu"
            or data.get("tokenizer_verified") is not True
            or not isinstance(data.get("smoke_test"), dict)
            or data["smoke_test"].get("ok") is not True
            or not re.fullmatch(r"[0-9a-f]{40}", str(data.get("source_revision", "")))):
        raise TranslationUnavailable("Mô hình dịch chưa qua bước kiểm tra cài đặt. Chạy CAI_DICH_CPU_739.bat --rebuild.")
    files = data.get("files")
    if not isinstance(files, dict):
        raise TranslationUnavailable("Thiếu danh sách tệp của mô hình dịch.")
    for name in REQUIRED_FILES:
        entry = files.get(name)
        path = directory / name
        if (not isinstance(entry, dict) or not isinstance(entry.get("size"), int)
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256", "")))
                or not path.is_file() or path.stat().st_size != entry["size"]):
            raise TranslationUnavailable(f"Tệp mô hình dịch thiếu hoặc thay đổi: {name}. Cài lại mô hình dịch.")
        minimum = MIN_MODEL_BYTES if name == "model.bin" else 10000 if name == "sentencepiece.bpe.model" else 2
        if path.stat().st_size < minimum:
            raise TranslationUnavailable(f"Tệp mô hình dịch không đầy đủ: {name}.")
    return data


def _fingerprint(directory):
    return (str(directory), tuple((name, (directory / name).stat().st_size,
                                   (directory / name).stat().st_mtime_ns)
                                  for name in (*REQUIRED_FILES, READY_FILE)))


def status(model_dir=None):
    """Cheap availability check; native model hashes are verified on first load.

    `model_ready` means the installer completed its CPU smoke test and all files
    have the recorded sizes.  It is not a translation-accuracy certification.
    """
    directory = model_directory(model_dir)
    runtime = {name: _dependency_available(name) for name in ("ctranslate2", "sentencepiece")}
    installed = all(runtime.values())
    result = dict(engine="m2m100", name="M2M100 · CPU", installed=installed,
                  model_ready=False, ready=False, model_dir=str(directory), runtime=runtime,
                  local_only=True, cpu_only=True, requires_review=True,
                  setup="CAI_DICH_CPU_739.bat", verification="not_loaded", detail="")
    try:
        manifest = _read_manifest(directory)
        key = _fingerprint(directory)
        result.update(model_ready=True, source_revision=manifest["source_revision"],
                      verification="installer_smoke_test_and_file_sizes")
        if _LAST_ERROR and _LAST_ERROR[0] == key:
            result["detail"] = _LAST_ERROR[1]
        elif not installed:
            missing = ", ".join(name for name, available in runtime.items() if not available)
            result["detail"] = f"Thiếu {missing}. Chạy CAI_DICH_CPU_739.bat để bổ sung bộ chạy dịch."
        else:
            result.update(ready=True, detail="Dịch cục bộ trên CPU. Bản dịch cần đối chiếu nội dung và tên riêng.")
    except (TranslationUnavailable, OSError) as exc:
        result["detail"] = str(exc)
    return result


def _cancel(stop):
    from config import check_cancelled
    check_cancelled(stop)


@contextmanager
def _engine_lock(stop):
    _cancel(stop)
    while not _LOCK.acquire(timeout=0.2):
        _cancel(stop)
    try:
        _cancel(stop)
        yield
    finally:
        _LOCK.release()


def clear_cache():
    """Release the model only after active translation has completed."""
    global _CACHE, _LAST_ERROR
    with _LOCK:
        _CACHE = None
        _LAST_ERROR = None


def _sha256(path, stop=None):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            _cancel(stop)
            part = stream.read(4 * 1024 * 1024)
            if not part:
                break
            digest.update(part)
    return digest.hexdigest()


def _load_engine(directory, stop=None):
    """Caller owns _LOCK.  No network-capable model loader is used here."""
    global _CACHE, _LAST_ERROR
    manifest = _read_manifest(directory)
    key = _fingerprint(directory)
    if _CACHE and _CACHE["key"] == key:
        return _CACHE
    ready = status(directory)
    if not ready["ready"]:
        raise TranslationUnavailable(ready["detail"])
    for name in REQUIRED_FILES:
        if _sha256(directory / name, stop) != manifest["files"][name]["sha256"]:
            error = f"Tệp mô hình dịch không khớp mã kiểm tra: {name}. Chạy lại bộ cài dịch."
            _LAST_ERROR = (key, error)
            raise TranslationUnavailable(error)
    from cpu738 import inference_threads, slot
    try:
        with slot(stop):
            ct2 = importlib.import_module("ctranslate2")
            spm = importlib.import_module("sentencepiece")
            tokenizer = spm.SentencePieceProcessor(model_file=str(directory / "sentencepiece.bpe.model"))
            translator = ct2.Translator(str(directory), device="cpu", compute_type="int8",
                                        inter_threads=1, intra_threads=inference_threads())
            _cancel(stop)
    except Exception as exc:
        from config import RenderCancelledError
        if isinstance(exc, RenderCancelledError):
            raise
        error = f"Không nạp được bộ dịch CPU: {exc}. Đóng Studio rồi kiểm tra CAI_DICH_CPU_739.bat --check."
        _LAST_ERROR = (key, error)
        raise TranslationUnavailable(error) from exc
    _LAST_ERROR = None
    _CACHE = dict(key=key, translator=translator, tokenizer=tokenizer, translations=OrderedDict())
    return _CACHE


def _encode_source(tokenizer, source, language):
    pieces = list(tokenizer.encode(source, out_type=str))
    if not pieces:
        raise TranslationValidationError("Câu nguồn không có nội dung để dịch.")
    if len(pieces) > MAX_SOURCE_PIECES:
        raise TranslationValidationError(
            f"Câu nguồn vượt {MAX_SOURCE_PIECES} token. Tách câu phụ đề trước khi dịch; nội dung chưa bị cắt bớt."
        )
    return [f"__{language}__", *pieces, "</s>"]


def _decode_result(tokenizer, result, language):
    if not getattr(result, "hypotheses", None):
        raise TranslationValidationError("Bộ dịch không trả về câu dịch. Phụ đề hiện có được giữ nguyên.")
    tokens = list(result.hypotheses[0])
    if not tokens or tokens[0] != f"__{language}__":
        raise TranslationValidationError("Bộ dịch trả sai mã ngôn ngữ đích; chưa lưu kết quả.")
    if tokens[-1] != "</s>":
        raise TranslationValidationError("Câu dịch chưa kết thúc hoặc chạm giới hạn độ dài; chưa lưu kết quả.")
    body = tokens[1:-1]
    if any(token in _LANG_TOKENS for token in body):
        raise TranslationValidationError("Câu dịch chứa mã đổi ngôn ngữ bất thường; cần thử lại câu này.")
    warnings = []
    if "<unk>" in body:
        warnings.append("Bộ dịch gặp từ không nhận diện; cần đối chiếu câu nguồn.")
    body = [token for token in body if token not in {"<s>", "<pad>"}]
    text = _normalize_text(tokenizer.decode(body))
    if not text:
        raise TranslationValidationError("Bộ dịch trả về câu trống; phụ đề hiện có được giữ nguyên.")
    return text, warnings


def _glossary_pairs(glossary):
    if glossary is None or glossary == "":
        return []
    if isinstance(glossary, str):
        rows = []
        for line in glossary.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"\s*(?:=>|→|=)\s*", line, maxsplit=1)
            if len(parts) != 2:
                raise TranslationValidationError("Mỗi dòng từ điển cần có dạng: tên gốc = tên tiếng Việt.")
            rows.append({"source": parts[0], "target": parts[1]})
    elif isinstance(glossary, dict):
        rows = [{"source": key, "target": value} for key, value in glossary.items()]
    elif isinstance(glossary, (list, tuple)):
        rows = glossary
    else:
        raise TranslationValidationError("Từ điển tên riêng không đúng định dạng.")
    if len(rows) > 2000:
        raise TranslationValidationError("Từ điển vượt 2.000 mục; hãy chia theo phim hoặc mùa.")
    pairs = []
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get("source"), str)
                or not isinstance(row.get("target"), str)):
            raise TranslationValidationError("Mỗi mục từ điển cần source và target là chuỗi.")
        source, target = _normalize_text(row["source"]), _normalize_text(row["target"])
        if not source or not target or max(len(source), len(target)) > 500:
            raise TranslationValidationError("Tên gốc và tên tiếng Việt phải có nội dung, tối đa 500 ký tự.")
        pairs.append((source, target))
    return pairs


def _contains_term(text, term):
    text, term = unicodedata.normalize("NFC", text).casefold(), unicodedata.normalize("NFC", term).casefold()
    # Chinese/Japanese text has no required word spaces.  Latin names use word
    # boundaries so e.g. 'Anna' does not spuriously match 'Hannah'.
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]", term):
        return term in text
    return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text) is not None


def _validate_rows(rows):
    if not isinstance(rows, (list, tuple)) or len(rows) > MAX_ROWS:
        raise TranslationValidationError(f"Danh sách dịch phải có tối đa {MAX_ROWS:,} câu.")
    validated, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) not in (str, int):
            raise TranslationValidationError("Mỗi câu dịch phải có mã id là chữ hoặc số nguyên.")
        identity = row["id"]
        if isinstance(identity, str) and not identity.strip():
            raise TranslationValidationError("Mã câu dịch không được để trống.")
        typed_id = (type(identity), identity)
        if typed_id in seen:
            raise TranslationValidationError(f"Trùng mã câu dịch: {identity}.")
        seen.add(typed_id)
        if not isinstance(row.get("source"), str):
            raise TranslationValidationError(f"Câu {identity} thiếu nội dung nguồn.")
        source = _normalize_text(row["source"])
        if not source or len(source) > 20000:
            raise TranslationValidationError(f"Câu {identity} trống hoặc quá dài; tách câu trước khi dịch.")
        validated.append((identity, source))
    return validated


def translate_rows(rows, source_language, target_language="vi", glossary=None, stop=None, cb=None, *, model_dir=None):
    """Return one {id, text, warnings} per input {id, source}, in the same order.

    No input mutation or file writes.  Exceptions discard the in-flight result;
    callers must commit only a complete returned list.  cb(fraction, message)
    uses 0..1. Cancellation is checked while waiting and between small batches;
    a running native beam-search batch finishes before cancellation is raised.
    """
    _cancel(stop)
    validated = _validate_rows(rows)
    source_language = normalize_language(source_language)
    target_language = normalize_language(target_language)
    pairs = _glossary_pairs(glossary)
    if not validated:
        return []
    if source_language == target_language:
        translated = {source: (source, []) for _, source in validated}
        if cb:
            cb(1.0, "Nguồn đã cùng ngôn ngữ đích")
    else:
        from cpu738 import inference_threads, slot
        with _engine_lock(stop):
            if cb:
                cb(0.0, "Nạp bộ dịch M2M100 trên CPU")
            engine = _load_engine(model_directory(model_dir), stop)
            cache = engine["translations"]
            translated, pending = {}, []
            for _, source in validated:
                if source in translated:
                    continue
                cache_key = (source_language, target_language, source)
                if cache_key in cache:
                    translated[source] = cache[cache_key]
                    cache.move_to_end(cache_key)
                else:
                    # Validate every source before running a batch.  Nothing is
                    # truncated at the tokenizer or CTranslate2 layer.
                    tokens = _encode_source(engine["tokenizer"], source, source_language)
                    translated[source] = None
                    pending.append((source, tokens))
            batch_size = 2 if inference_threads() < 4 else 4
            total = len(pending)
            for offset in range(0, total, batch_size):
                _cancel(stop)
                batch = pending[offset:offset + batch_size]
                with slot(stop):
                    results = engine["translator"].translate_batch(
                        [tokens for _, tokens in batch],
                        target_prefix=[[f"__{target_language}__"] for _ in batch],
                        beam_size=4, max_batch_size=batch_size,
                        max_input_length=0, max_decoding_length=MAX_OUTPUT_PIECES,
                        return_end_token=True,
                    )
                _cancel(stop)
                if len(results) != len(batch):
                    raise TranslationValidationError("Bộ dịch trả thiếu câu; kết quả chưa được lưu.")
                for (source, _), output in zip(batch, results):
                    text, warnings = _decode_result(engine["tokenizer"], output, target_language)
                    if text.casefold() == source.casefold() and len(source) > 8:
                        warnings.append("Câu dịch giống nguyên văn câu nguồn; cần đối chiếu ngôn ngữ.")
                    translated[source] = (text, warnings)
                    cache_key = (source_language, target_language, source)
                    cache[cache_key] = (text, warnings)
                    cache.move_to_end(cache_key)
                    while len(cache) > 1024:
                        cache.popitem(last=False)
                if cb:
                    cb(min(1.0, (offset + len(batch)) / max(1, total)),
                       f"Dịch CPU · {min(offset + len(batch), total)}/{total} câu mới")
            if not pending and cb:
                cb(1.0, "Dùng lại bản dịch đã tính trong phiên này")
    _cancel(stop)
    answer = []
    for identity, source in validated:
        text, inherited_warnings = translated[source]
        warnings = list(inherited_warnings)
        for original, expected in pairs:
            if _contains_term(source, original) and not _contains_term(text, expected):
                warnings.append(f'Tên/thuật ngữ cần đối chiếu: "{original}" → "{expected}".')
        answer.append(dict(id=identity, text=text, warnings=warnings))
    return answer


if __name__ == "__main__":
    print(json.dumps(status(), ensure_ascii=False, indent=2))
