"""Run on synthetic inputs only. Real Piper, local dialogue selection, no LLM."""

import sys, subprocess, tempfile, os, threading, json, shutil
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cpu738 import setup

setup()
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import studio_server as host, batch741 as batch
from subtitle_workbench739 import Workbench
from fastapi.testclient import TestClient


def main(n=12, mode="review", example=None):
    with tempfile.TemporaryDirectory() as tmp, patch.object(host, "ROOT", Path(tmp)), patch.object(
        host, "JOBS_HISTORY_PATH", Path(tmp) / "history.json"
    ):
        src = Path(tmp) / "master.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:d=18:r=24",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=350:d=18",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-threads",
                "2",
                "-c:a",
                "aac",
                str(src),
            ],
            check=True,
        )
        ids = []
        with TestClient(host.app, base_url="http://127.0.0.1", headers={"X-Studio": "4"}) as c:
            for ep in range(1, n + 1):
                res = c.post(
                    "/api/workbench/media?workflow=review",
                    files={"file": (f"Tap {ep:02d}.mp4", src.read_bytes(), "video/mp4")},
                )
                res.raise_for_status()
                pid = res.json()["id"]
                ids.append(pid)
                words = [
                    (0, 2, "[Music]"),
                    (3, 6, f"Lan phát hiện chiếc chìa khóa thứ {ep}."),
                    (8, 12, f"Lan quyết định mở cửa số {ep}."),
                    (15, 16, "次回予告"),
                    (16, 17, "Thông tin tập sau."),
                ]
                Workbench(host).import_rows(
                    host.folder(pid),
                    [dict(start=a, end=z, text=t) for a, z, t in words],
                    source_language="vi",
                )
            opts = dict(
                mode=mode,
                shotcraft744="deep",
                title="Hành trình của Lan",
                duration=90,
                writer="auto",
                translation="auto",
                rewrite="auto" if mode == "review" else "none",
                cloud_sub=True,
                local743=True,
                source_language="vi",
                resize=360,
                combined=True,
                original=8,
                transition="fade",
                mask=True,
                background=True,
            )
            b = batch.create(dict(ids=ids, opts=opts))
            stop = threading.Event()
            batch.run(b, 7, stop)
            assert b["status"] == "ready", b["message"]
            info = batch.data(b, host.folder(ids[0]), 4).get("writer_info")
            print(info)
            if mode == "review":
                assert info["drafts"] > 0 and info["engine"] == "AI Content Studio"
            prep = dict(b["timings"])
            assert all(r["done"] == 7 and r["subs"] == 5 for r in b["rows"])
            batch.run(b, 8, stop)
            assert b["status"] == "done", b["message"]
            p = host.folder(ids[0])
            assert all(r["steps"]["1"]["cache"] for r in b["rows"])
            for f in b["files"]:
                assert c.get(f["url"]).status_code == 200, f
            file = next(f for f in b["files"] if f["name"].endswith(".mp4"))
            movie = host.ROOT / file["url"].removeprefix("/media/")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-xerror", "-i", str(movie), "-f", "null", "-"], check=True
            )
            result = dict(
                episodes=n,
                source_seconds=n * 18,
                tts="Piper VAIS",
                content="draft744" if mode == "review" else mode,
                qc=b["rows"][0]["qc744"]["8"],
                preparation=prep,
                export=b["timings"],
                links=len(b["files"]),
                **batch.data(b, p, 8)["stats"],
            )
            if example is not None:
                dest = Path(example)
                dest.mkdir(exist_ok=True, parents=True)
                for file in movie.parent.iterdir():
                    if file.name.endswith((".mp4", ".srt")) or file.name.startswith("Shotcraft_"):
                        shutil.copyfile(file, dest / file.name)
            print(json.dumps(result, ensure_ascii=False))
            return result


if __name__ == "__main__":
    os.environ.pop("GEMINI_API_KEY", None)
    with patch("offline736.installed", return_value=None):
        main()
