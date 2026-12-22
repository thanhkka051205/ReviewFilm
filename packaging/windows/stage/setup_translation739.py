"""One-time optional M2M100 CPU installer; conversion stays in its own venv.

The Studio environment receives only SentencePiece and, if missing/too old,
CTranslate2. Its existing Torch, Paddle and Transformers are not changed.
Model weights come from the official facebook/m2m100_418M repository; a resolved
Hub commit is recorded. No model is declared ready until tokenizer equivalence,
real CPU inference, hashes and a Studio-runtime inference have succeeded.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import gc
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from uuid import uuid4


BASE = Path(__file__).resolve().parent
ENV_DIR = BASE / ".venv_translation739"
MODEL_PARENT = BASE / "vendor" / "translation739"
MODEL_DIR = MODEL_PARENT / "m2m100_418M"
MODEL_ID = "facebook/m2m100_418M"
DEFAULT_CT2 = "4.6.0"
CONVERTER_PACKAGES = ("transformers==4.57.6", "huggingface-hub==0.36.0",
                      "sentencepiece>=0.2.0,<0.3", "protobuf>=4.25,<6", "accelerate==1.7.0")


def _python_path(directory):
    return Path(directory) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _run(args, *, env=None, capture=False, timeout=None):
    args = [str(value) for value in args]
    if not capture:
        print(">>", subprocess.list2cmdline(args), flush=True)
    return subprocess.run(args, cwd=BASE, check=True, env=env,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL)


def _inspect_python(command):
    code = "import json,struct,sys;print(json.dumps({'version':list(sys.version_info[:3]),'bits':struct.calcsize('P')*8,'exe':sys.executable,'prefix':sys.prefix,'base':sys.base_prefix}))"
    try:
        result = _run([*command, "-c", code], capture=True, timeout=10)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        if data.get("bits") != 64:
            return None
        return data
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def choose_python():
    """Probe executable commands, not stale py-launcher registration paths."""
    candidates = [[sys.executable]]
    if os.name == "nt" and shutil.which("py"):
        candidates += [["py", f"-3.{minor}"] for minor in (12, 11, 10)]
    for name in ("python3.12", "python3.11", "python3.10", "python3", "python"):
        path = shutil.which(name)
        if path:
            candidates.append([path])
    for command in candidates:
        info = _inspect_python(command)
        if info and tuple(info["version"][:2]) in {(3, 10), (3, 11), (3, 12)}:
            return info["exe"]
    raise RuntimeError("Cần Python 3.10, 3.11 hoặc 3.12 x64 còn hoạt động để tạo môi trường dịch riêng.")


def studio_python(explicit=None):
    candidate = Path(explicit).expanduser().resolve() if explicit else _python_path(BASE / ".venv")
    if not candidate.is_file():
        # A user may use another venv; never install into a global interpreter.
        if not explicit and sys.prefix != sys.base_prefix and Path(sys.prefix).resolve() != ENV_DIR.resolve():
            candidate = Path(sys.executable)
        else:
            raise RuntimeError("Chưa có .venv của Studio. Chạy bộ cài Studio trước, hoặc dùng --runtime-python đường_dẫn_python_trong_venv.")
    info = _inspect_python([str(candidate)])
    if not info or info["prefix"] == info["base"]:
        raise RuntimeError("Python của Studio không hoạt động hoặc không phải môi trường ảo. Bộ cài không sửa Python hệ thống.")
    return Path(info["exe"])


def _package_version(python, name):
    code = "import importlib.metadata as m,sys\ntry: print(m.version(sys.argv[1]))\nexcept m.PackageNotFoundError: print('')"
    return _run([python, "-c", code, name], capture=True, timeout=15).stdout.strip()


def _version_tuple(value):
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", str(value))
    return tuple(map(int, match.groups())) if match else (0, 0, 0)


def _prepare_runtime(python, environment):
    version = _package_version(python, "ctranslate2")
    if _version_tuple(version) < (4, 6, 0):
        _run([python, "-m", "pip", "install", "--only-binary=:all:", f"ctranslate2=={DEFAULT_CT2}"], env=environment)
        version = _package_version(python, "ctranslate2")
    if not re.fullmatch(r"4\.\d+\.\d+(?:\.post\d+)?", version):
        raise RuntimeError(f"Bộ dịch cần CTranslate2 4.x ổn định. Bản hiện tại: {version or 'chưa cài'}.")
    if not _package_version(python, "sentencepiece"):
        _run([python, "-m", "pip", "install", "--only-binary=:all:", "sentencepiece>=0.2.0,<0.3"], env=environment)
    _run([python, "-c", "import ctranslate2,sentencepiece;print('Runtime CPU:',ctranslate2.__version__,sentencepiece.__version__)"], env=environment)
    return version


def _setup_environment():
    env = os.environ.copy()
    env.update(CUDA_VISIBLE_DEVICES="-1", HIP_VISIBLE_DEVICES="-1", ROCR_VISIBLE_DEVICES="-1",
               TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="0", TRANSFORMERS_OFFLINE="0",
               HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    return env


@contextmanager
def _installation_lock():
    MODEL_PARENT.mkdir(parents=True, exist_ok=True)
    stream = (MODEL_PARENT / ".install.lock").open("a+b")
    locked = False
    try:
        stream.seek(0)
        if stream.read(1) == b"":
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except OSError as exc:
            raise RuntimeError("Bộ cài dịch khác đang chạy; chờ phiên đó hoàn tất.") from exc
        yield
    finally:
        if locked:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        stream.close()


def _runtime_check(python, directory, environment):
    offline_environment = environment.copy()
    offline_environment.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    code = ("import json,sys;import translation739 as t;"
            "rows=t.translate_rows([{'id':'setup','source':'Hello, how are you?'}],'en','vi',model_dir=sys.argv[1]);"
            "print(json.dumps({'cpu_inference':True,'translation':rows[0]['text'],'note':'Smoke test only; not an accuracy certificate'},ensure_ascii=False))")
    _run([python, "-c", code, directory], env=offline_environment)


def _publish_model(stage, destination):
    """Replace only after checks. Keep the previous model for rollback."""
    backup = None
    if destination.exists():
        backup = destination.with_name(destination.name + ".backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6])
        destination.rename(backup)
    try:
        stage.rename(destination)
    except Exception:
        if backup is not None and backup.exists() and not destination.exists():
            backup.rename(destination)
        raise
    return backup


def install(*, runtime_python=None, rebuild=False, check=False):
    environment = _setup_environment()
    main_python = studio_python(runtime_python)
    if check:
        _runtime_check(main_python, MODEL_DIR, environment)
        return
    print("Dịch offline trên CPU · tải mô hình một lần có mạng. Hãy đóng Studio khi cài.", flush=True)
    print("Môi trường chuyển đổi riêng; không thay Torch/Paddle của Studio. Cần vài GB dung lượng trống.", flush=True)
    with _installation_lock():
        ct2_version = _prepare_runtime(main_python, environment)
        from translation739 import _read_manifest
        if not rebuild:
            try:
                _read_manifest(MODEL_DIR)
            except (RuntimeError, OSError):
                pass
            else:
                _runtime_check(main_python, MODEL_DIR, environment)
                print("Mô hình hiện có dùng được; không tải lại.", flush=True)
                return
        python = _python_path(ENV_DIR)
        if python.exists():
            info = _inspect_python([str(python)])
            if not info or tuple(info["version"][:2]) not in {(3, 10), (3, 11), (3, 12)}:
                raise RuntimeError(".venv_translation739 cũ không hoạt động. Đổi tên thư mục môi trường dịch đó rồi chạy lại; .venv của Studio được giữ nguyên.")
        else:
            _run([choose_python(), "-m", "venv", ENV_DIR], env=environment)
        _run([python, "-m", "pip", "install", "--upgrade", "pip"], env=environment)
        _run([python, "-m", "pip", "install", "--only-binary=:all:", "torch==2.6.0",
              "--index-url", "https://download.pytorch.org/whl/cpu"], env=environment)
        _run([python, "-m", "pip", "install", "--only-binary=:all:",
              f"ctranslate2=={ct2_version}", *CONVERTER_PACKAGES], env=environment)
        _run([python, "-m", "pip", "check"], env=environment)
        build_root = Path(tempfile.mkdtemp(prefix=".m2m100-build-", dir=MODEL_PARENT))
        stage = build_root / "model"
        try:
            _run([python, __file__, "--convert-worker", str(stage)], env=environment)
            _runtime_check(main_python, stage, environment)
            backup = _publish_model(stage, MODEL_DIR)
            print("Đã cài bộ dịch CPU. Từ lần sau, dịch không cần mạng.", flush=True)
            print("Kết quả vẫn là bản dịch máy cần đối chiếu; kiểm tra cài đặt không chứng nhận mọi câu Vietsub.", flush=True)
            if backup:
                print("Bản mô hình trước được giữ tại:", backup, flush=True)
        finally:
            shutil.rmtree(build_root, ignore_errors=True)


def _hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def convert_worker(destination):
    """Private worker. This is the only path importing conversion frameworks."""
    if Path(sys.prefix).resolve() != ENV_DIR.resolve():
        raise RuntimeError("Chuyển đổi mô hình chỉ được chạy trong .venv_translation739.")
    destination = Path(destination).resolve()
    if not destination.is_relative_to(MODEL_PARENT.resolve()) or destination == MODEL_DIR.resolve():
        raise RuntimeError("Thư mục chuyển đổi phải là thư mục tạm riêng của bộ cài.")
    if struct.calcsize("P") != 8:
        raise RuntimeError("Bộ chuyển đổi cần Python x64.")
    import ctranslate2
    import huggingface_hub
    import sentencepiece
    import torch
    import transformers
    import huggingface_hub.file_download as _hf_dl
    _hf_dl.are_symlinks_supported = lambda *a, **kw: False
    os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    from huggingface_hub import HfApi, snapshot_download
    from ctranslate2.converters import TransformersConverter
    from translation739 import (READY_FILE, REQUIRED_FILES, _encode_source,
                                _decode_result, _normalize_text)

    if torch.version.cuda is not None:
        raise RuntimeError("Môi trường chuyển đổi có Torch CUDA; cần bản CPU từ download.pytorch.org/whl/cpu.")
    torch.set_num_threads(max(1, min(8, os.cpu_count() or 1)))
    api = HfApi()
    information = api.model_info(MODEL_ID, revision="main")
    revision = information.sha
    if not re.fullmatch(r"[0-9a-f]{40}", str(revision)):
        raise RuntimeError("Không xác nhận được phiên bản mô hình nguồn từ Hugging Face.")
    names = {item.rfilename for item in information.siblings}
    weight_name = "model.safetensors" if "model.safetensors" in names else "pytorch_model.bin"
    if weight_name not in names:
        raise RuntimeError("Mô hình upstream đã thay cấu trúc tệp; dừng để tránh cài sai bộ trọng số.")
    print("Tải mô hình chính thức:", MODEL_ID, "· commit", revision, flush=True)
    source = Path(snapshot_download(
        repo_id=MODEL_ID, revision=revision, cache_dir=str(MODEL_PARENT / "download_cache"),
        allow_patterns=[weight_name, "config.json", "generation_config.json", "tokenizer_config.json",
                        "special_tokens_map.json", "vocab.json", "sentencepiece.bpe.model", "README.md", "LICENSE"],
    ))
    # Once the known revision is present, conversion itself is strictly local.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    official = transformers.AutoTokenizer.from_pretrained(str(source), local_files_only=True, trust_remote_code=False)
    spm = sentencepiece.SentencePieceProcessor(model_file=str(source / "sentencepiece.bpe.model"))
    examples = {"en": "Hello, how are you?", "vi": "Tên nhân vật: Nguyễn Ánh. Tôi đã hiểu rồi!",
                "ja": "こんにちは。あなたの名前は何ですか？", "zh": "你好，你叫什么名字？"}
    for language, raw in examples.items():
        text = _normalize_text(raw)
        official.src_lang = language
        expected = official.convert_ids_to_tokens(official.encode(text))
        actual = _encode_source(spm, text, language)
        if expected != actual:
            raise RuntimeError(f"Bộ tách từ không khớp tokenizer chính thức ở ngôn ngữ {language}.")
    print("Chuyển sang CTranslate2 INT8 trên CPU…", flush=True)
    converter = TransformersConverter(str(source), copy_files=["sentencepiece.bpe.model"],
                                       low_cpu_mem_usage=True, trust_remote_code=False)
    converter.convert(str(destination), quantization="int8")
    del converter
    gc.collect()
    translator = ctranslate2.Translator(str(destination), device="cpu", compute_type="int8",
                                       inter_threads=1, intra_threads=max(1, min(4, os.cpu_count() or 1)))
    native = translator.translate_batch([_encode_source(spm, examples["en"], "en")],
                                        target_prefix=[["__vi__"]], beam_size=4,
                                        max_input_length=0, max_decoding_length=768, return_end_token=True)
    output, warnings = _decode_result(spm, native[0], "vi")
    if output.casefold() == examples["en"].casefold() or warnings:
        raise RuntimeError("Bộ dịch đã chạy nhưng câu thử chưa hợp lệ; không đánh dấu sẵn sàng.")
    if getattr(translator, "device", None) != "cpu":
        raise RuntimeError("Bộ dịch không chạy trên CPU như yêu cầu.")
    del translator
    gc.collect()
    record = {
        "schema": 1, "model_id": MODEL_ID, "source_revision": revision, "model_license": "MIT",
        "model_url": "https://huggingface.co/" + MODEL_ID,
        "engine": "ctranslate2", "engine_version": ctranslate2.__version__,
        "transformers_version": transformers.__version__, "huggingface_hub_version": huggingface_hub.__version__,
        "quantization": "int8", "device": "cpu", "tokenizer_verified": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "smoke_test": {"ok": True, "source_language": "en", "target_language": "vi", "output": output,
                       "scope": "One CPU inference and tokenizer parity; not semantic accuracy certification"},
        "files": {name: {"size": (destination / name).stat().st_size, "sha256": _hash(destination / name)}
                  for name in REQUIRED_FILES},
    }
    if (source / "README.md").is_file():
        shutil.copy2(source / "README.md", destination / "SOURCE_README.md")
    if (source / "LICENSE").is_file():
        shutil.copy2(source / "LICENSE", destination / "SOURCE_LICENSE")
    marker = destination / READY_FILE
    temporary = destination / (READY_FILE + ".tmp")
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(marker)
    print("CPU inference:", output, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cài bộ dịch phụ đề M2M100 trên CPU, tải mô hình một lần.")
    parser.add_argument("--check", action="store_true", help="Chạy kiểm tra dịch thật với mô hình đã cài; không cài gói hay tải mô hình")
    parser.add_argument("--rebuild", action="store_true", help="Chuyển đổi lại; giữ mô hình cũ cho đến khi bản mới qua kiểm tra")
    parser.add_argument("--runtime-python", help="Python trong môi trường ảo Studio nếu không nằm ở .venv")
    parser.add_argument("--convert-worker", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.convert_worker:
            convert_worker(args.convert_worker)
        else:
            install(runtime_python=args.runtime_python, rebuild=args.rebuild, check=args.check)
    except KeyboardInterrupt:
        print("Đã dừng cài đặt. Mô hình cũ được giữ nguyên.", file=sys.stderr, flush=True)
        return 130
    except Exception as exc:
        print(f"Không hoàn tất bộ dịch CPU: {exc}", file=sys.stderr, flush=True)
        print("Mô hình chưa được xác nhận sẵn sàng. Xem lỗi phía trên; các model OCR/giọng đọc hiện có không bị thay thế.", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
