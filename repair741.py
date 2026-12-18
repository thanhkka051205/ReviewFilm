"""Replace only a selected range of cue IDs using a local decoder."""

from pathlib import Path
import tempfile
from subtitle_workbench739 import Workbench
from batch731 import valid_cues
from config import check_cancelled


def splice(host, p, options, ids, method, revision, stop, cb):
    from output741 import command
    from script_generator import extract_accurate_source_srt, embedded_subtitles
    from subtitle732 import extract
    import studio_quota as quota
    from uuid import uuid4

    wb = Workbench(host)
    doc = wb.load(p)
    if doc["stale_source"] or doc["revision"] != revision:
        raise ValueError("Bản sub đã đổi. Hãy tải lại.")
    if method not in ("speech", "screen"):
        raise ValueError("Chọn Whisper hoặc OCR.")
    old = sorted(doc["cues"], key=lambda r: r["start"])
    if not isinstance(ids, list) or len(ids) != 2:
        raise ValueError("Chọn phạm vi theo số câu.")
    i, j = map(int, ids)
    if not 1 <= i <= j <= len(old):
        raise ValueError("Số câu nằm ngoài danh sách.")
    a = old[i - 1]["start"]
    z = old[j - 1]["end"]
    if z <= a or (i > 1 and old[i - 2]["end"] > a) or (j < len(old) and old[j]["start"] < z):
        raise ValueError("Phạm vi chồng lên câu kế bên. Chọn thêm câu liên quan.")
    opts = dict(
        options,
        subtitle_mode=method,
        subtitle_ocr=options.get("subtitle_ocr", "smart"),
        whisper_model=options["whisper"],
        dialogue_lang=options["source_language"],
        offline_pipeline=True,
        writer="manual",
        audio_track=0,
    )
    with tempfile.TemporaryDirectory(dir=p) as tmp, quota.session(
        opts, p / "_ai_cache", stop, lambda m: cb(0.05, m)
    ):
        folder = Path(tmp)
        src = p / host.state(p)["original"]
        clip = folder / "range.mkv"
        args = ["-ss", a, "-t", z - a, "-i", src]
        if method == "speech":
            args += [
                "-map",
                f"0:a:{options['subtitle_audio_track']}",
                "-c:a",
                "pcm_s16le",
                "-ar",
                "16000",
                "-ac",
                "1",
            ]
        else:
            args += [
                "-map",
                "0:v:0",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "11",
                "-threads",
                "2",
            ]
        command([*args, clip], stop)
        res = extract(
            clip,
            folder,
            z - a,
            opts,
            speech_fn=extract_accurate_source_srt,
            embedded_fn=embedded_subtitles,
            stop=stop,
            cb=cb,
        )
        rows = valid_cues(res["primary"], z - a)
        if not res["complete"] or not rows:
            raise ValueError("Chưa nhận dạng đủ phạm vi. Giữ sub cũ.")
        new = [
            dict(
                id="s" + uuid4().hex,
                start=round(a + r["start"], 3),
                end=round(min(z, a + r["end"]), 3),
                source=r["text"],
                text="",
                reviewed=False,
            )
            for r in rows
        ]
        check_cancelled(stop)
        wb.save(p, dict(revision=revision, cues=old[: i - 1] + new + old[j:]))
        return len(new)
