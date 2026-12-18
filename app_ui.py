"""Review Studio 7.41 starts the responsive workbench. /classic keeps the pro tools."""

import os
if __name__ == "__main__":
    from cpu738 import setup
    setup()
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["TRANSFORMERS_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
from pathlib import Path
import json
from script_generator import ReviewScript
from story_outputs import deliver_documents


def preview_script_docs(folder, raw):
    if not raw or not raw.strip() or not folder:
        return "", [], ""
    try:
        script = ReviewScript.from_dict(json.loads(raw))
        base = Path(folder)
        path = base / "scene_evidence.json"
        evidence = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        docs = deliver_documents(base / "Loi_doc_du_kien.txt", script, evidence)
        return Path(docs[0]).read_text(encoding="utf-8"), docs, Path(docs[2]).read_text(encoding="utf-8")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        return "", [], f"Chưa thể xem trước. Hãy kiểm tra phần lời và cấu trúc JSON. {exc}"


if __name__ == "__main__":
    from studio_server import launch

    launch()
