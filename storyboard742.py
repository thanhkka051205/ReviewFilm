"""Make a timed local footage track from ordered pictures and a raw narration."""

from __future__ import annotations
import math, shutil, tempfile
from pathlib import Path
from fastapi import UploadFile, File, Form
from PIL import Image
from subtitle_workbench739 import Workbench


def build(host, images, script, title):
    from output741 import command
    from narration739 import sentences
    from workflows739 import save_workspace

    if not 1 <= len(images) <= 120:
        raise ValueError("Chọn từ 1 đến 120 ảnh để dựng.")
    lines = sentences(script)
    if len(images) > len(lines):
        raise ValueError("Mỗi ảnh cần ít nhất một câu. Thêm lời hoặc giảm số ảnh.")
    cues = []
    frames = 0
    for line in lines:
        left = frames
        frames += math.ceil((max(0.9, len(line.split()) / 3.15) + 0.55) * 24)
        cues.append(dict(start=left / 24, end=frames / 24, text=line))
    if frames > 24 * 7200:
        raise ValueError("Kịch bản dài hơn hai giờ. Chia thành từng tập.")
    host.storage()
    with tempfile.TemporaryDirectory(dir=host.ROOT, prefix="slides-") as folder:
        tmp = Path(folder)
        manifest = ["ffconcat version 1.0"]
        for j, pic in enumerate(images):
            first = j * len(lines) // len(images)
            after = (j + 1) * len(lines) // len(images)
            src = tmp / "input.bin"
            with open(src, "wb") as f:
                for n in range(33):
                    block = pic.file.read(1 << 20)
                    if not block:
                        break
                    if n == 32:
                        raise ValueError("Ảnh vượt 32 MB.")
                    f.write(block)
            try:
                with Image.open(src) as im:
                    if (
                        im.format not in ("JPEG", "PNG", "WEBP")
                        or im.width * im.height > 35000000
                        or getattr(im, "is_animated", False)
                    ):
                        raise ValueError("Cần ảnh tĩnh JPG, PNG hoặc WebP tối đa 35 megapixel.")
                    im.verify()
            except OSError:
                raise ValueError(f"Không đọc được ảnh {j+1}.") from None
            out = tmp / f"s{j:04d}.png"
            command(
                [
                    "-i",
                    src,
                    "-vf",
                    "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,format=rgb24",
                    "-frames:v",
                    "1",
                    "-threads:v",
                    "1",
                    out,
                ],
                None,
            )
            manifest.extend(
                [
                    f"file '{out.name}'",
                    "option framerate 24",
                    f"duration {cues[after-1]['end']-cues[first]['start']:.9f}",
                ]
            )
        manifest.extend([f"file '{out.name}'", "option framerate 24"])
        listing = tmp / "scenes.ffconcat"
        listing.write_text("\n".join(manifest) + "\n", encoding="ascii")
        video = tmp / "source.mp4"
        command(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                listing,
                "-vf",
                "fps=24,format=yuv420p",
                "-frames:v",
                frames,
                "-an",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-crf",
                16,
                video,
            ],
            None,
        )
        with open(video, "rb") as f:
            result = host.video(UploadFile(file=f, filename=(title.strip()[:84] or "Kịch bản mới") + ".mp4"))
    p = host.folder(result["id"])
    try:
        host.update(p, media_kind="video")
        save_workspace(host, p, "narration", {})
        if abs(result["seconds"] - frames / 24) > 0.048:
            raise ValueError("Thời lượng ảnh lệch mốc lời.")
        Workbench(host).import_rows(
            p,
            cues,
            source_language="auto",
            target_language="vi",
            provenance={"kind": "manual", "engine": "Kịch bản và ảnh", "complete": True},
        )
        return host.project(p)
    except Exception:
        shutil.rmtree(p, ignore_errors=True)
        raise


def register(app, host):
    @app.post("/api/storyboard742")
    def storyboard(images: list[UploadFile] = File(...), script: str = Form(...), title: str = Form("")):
        return build(host, images, script, title)
