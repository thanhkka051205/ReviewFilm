"""Offline readiness checks. Model downloads are explicit CLI actions, separate from the web API."""

from pathlib import Path
import importlib.util, sys

ASR = ("large-v3-turbo", "medium", "small", "base", "tiny")


def installed_models():
    try:
        from huggingface_hub import try_to_load_from_cache

        out = []
        for name in ASR:
            repo = ("mobiuslabsgmbh" if name == "large-v3-turbo" else "Systran") + "/faster-whisper-" + name
            ok = True
            for key in ("model.bin", "config.json", "tokenizer.json"):
                file = try_to_load_from_cache(repo, key)
                if not isinstance(file, str) or not Path(file).is_file() or Path(file).stat().st_size < 100:
                    ok = False
                    break
            if ok:
                out.append(name)
        return out
    except (ImportError, ValueError, OSError):
        return []


def main():
    import config, studio_models, screen742, subprocess, tempfile, os
    from writers743 import mn_prompt, score
    import studio_server

    for tool in ("ffmpeg", "ffprobe"):
        subprocess.run([tool, "-version"], stdout=subprocess.DEVNULL, check=True, timeout=20)
    print("OK · Studio + FFmpeg + ffprobe")
    print("OCR tích hợp", screen742.installed())
    print("Bộ nhận dạng thoại đã tìm thấy", ", ".join(installed_models()) or "chưa có")
    print(
        "Gemini", "đã có khóa, chưa gọi mạng" if os.getenv("GEMINI_API_KEY") else "chưa điền GEMINI_API_KEY"
    )
    assert "Vietnamese" in mn_prompt(
        dict(
            title="Mẫu",
            duration=5,
            first=True,
            style="Phim",
            beats=["Lan đi về."],
            pace="measured",
            perspective="omniscient",
            character="",
        )
    )
    score(dict(duration_sec=5, dialogue_context="Lan quyết định đi về."), 4.0)
    print("OK · AI Content Studio + Movie Narrator")
    if "--install-piper" in sys.argv and not studio_models.catalog()["piper"]:
        print(studio_models.piper_install())
    if "--install-asr" in sys.argv and not installed_models():
        from faster_whisper import WhisperModel

        print("Đang tải Whisper Small về máy. Lần sau có thể chạy cục bộ.")
        WhisperModel("small", device="cpu", compute_type="int8")
    if studio_models.catalog()["piper"]:
        with tempfile.TemporaryDirectory() as tmp:
            print(
                studio_models.sample(
                    dict(voice_provider="piper_tts", language="vi", sample="Tôi đã sẵn sàng.", speed=1),
                    Path(tmp),
                )["message"]
            )
    else:
        print("Chưa cài giọng Piper.")


if __name__ == "__main__":
    main()
