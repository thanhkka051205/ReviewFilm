"""Local OCR sanity check. No API keys, model downloads, or video uploads."""

import os, sys, tempfile, subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import screen742
from PIL import Image, ImageFont, ImageDraw


def main():
    from tesserocr import PyTessBaseAPI

    with tempfile.TemporaryDirectory() as temp:
        p = Path(temp)
        for code in screen742.CODES.values():
            with PyTessBaseAPI(path=str(screen742.ROOT), lang=code):
                print(code, "OK")
        font = next(
            (
                v
                for v in (
                    Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arialbd.ttf",
                    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                )
                if v.is_file()
            ),
            None,
        )
        if not font:
            raise RuntimeError("Thiếu Arial Bold hoặc DejaVu Sans Bold dùng cho ảnh thử.")
        frame = Image.new("RGB", (768, 432), "#263047")
        d = ImageDraw.Draw(frame)
        d.text(
            (384, 373),
            "Cậu nhìn thấy gì?",
            font=ImageFont.truetype(str(font), 34),
            fill="white",
            anchor="mm",
            stroke_width=2,
            stroke_fill="black",
        )
        frame.save(p / "test.png")
        video = p / "test.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-loop",
                "1",
                "-i",
                str(p / "test.png"),
                "-t",
                "2.0417",
                "-r",
                "24",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-threads",
                "2",
                str(video),
            ],
            check=True,
        )
        cues, label = screen742.acquire(video, p, 2.0417, "auto", "balanced", "smart", "bottom", None, None)
        print(label, cues)
        if not cues or "nhìn thấy" not in cues[0]["text"].casefold():
            raise RuntimeError("Sai OCR mẫu. Kiểm tra dòng đã đọc phía trên.")
        print("Đã đọc chữ tiếng Việt trực tiếp, không dùng VideoSubFinder.")


if __name__ == "__main__":
    main()
