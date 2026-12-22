"""Strict scene binding. Never treat a segment number as a source ID."""

import json
import math
import re

from source_context import references, contains_quote, fold


def _number(value):
    if type(value) is int and 0 <= value <= 2**31 - 1:
        return value
    if type(value) is float and math.isfinite(value) and value.is_integer():
        return _number(int(value))
    if isinstance(value, dict) and len(value) == 1:
        key, x = next(iter(value.items()))
        if key in ("clip_index", "clip_id", "scene_id", "id", "index"):
            return _number(x)
    if isinstance(value, str):
        m = re.fullmatch(
            r"(?:(?:cảnh|scene|clip(?:_index|_id)?)\s*[:#_-]?\s*|#)?([0-9]{1,10})(?:\.0+)?", value.strip(), re.I
        )
        if m:
            return _number(int(m[1]))
    raise ValueError("Mã cảnh không rõ. Mỗi mã phải là số nguyên có trong available_clips.")


def _ids(value):
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            try:
                value = json.loads(value)
            except ValueError:
                value = value[1:-1].strip()
        if isinstance(value, str) and "," in value:
            value = value.split(",")
    if not isinstance(value, list):
        value = [value]
    if len(value) == 1 and isinstance(value[0], list):
        value = value[0]
    return [_number(x) for x in value]


def bind_scene(row, group, grounded):
    allowed = [c["clip_index"] for c in group]
    fields = ("clip_indices", "clip_index", "clip_id", "scene_id", "scene_index", "clip_ids")
    parsed = [_ids(row[key]) for key in fields if row.get(key) not in (None, "", [])]
    ids = parsed[0] if parsed else []
    if any(other != ids for other in parsed):
        raise ValueError("Các trường mã cảnh mâu thuẫn.")
    if not ids and grounded:
        # D1/V1 numbering starts again at each shot. Only a unique verbatim
        # quote, or an isolated shot with a valid local reference, can bind.
        quote = row.get("evidence")
        local = row.get("evidence_id")
        if isinstance(quote, str) and quote.strip():
            hits = [
                c["clip_index"]
                for c in group
                if any(contains_quote(fold(quote), line) for line in references(c).values())
            ]
            if len(hits) == 1:
                ids = hits
        elif len(group) == 1 and isinstance(local, str) and local.strip().upper() in references(group[0]):
            ids = allowed
    if not ids or any(x not in allowed for x in ids):
        raise ValueError(f"Thiếu mã cảnh hoặc mã ngoài nhóm. Chỉ dùng {allowed}.")
    if grounded and len(ids) != 1:
        raise ValueError("Một câu chỉ gắn với một cảnh có trích dẫn.")
    row["clip_indices"] = ids


def writer_contract(body, *, compact=False):
    """Shape only the block writer call, leaving all other AI tasks untouched."""
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return "", None
    if not isinstance(data, dict) or "previous_text" not in data or not data.get("available_clips"):
        return "", None
    group = data["available_clips"]
    if not isinstance(group, list) or not all(
        isinstance(x, dict) and type(x.get("clip_index")) is int for x in group
    ):
        return "", None
    allowed = [c["clip_index"] for c in group]
    grounded = all("evidence_ids" in c for c in group)
    event = grounded and all(c.get("event729") for c in group)
    rule = (
        "\nMã cảnh gốc được phép theo thứ tự là "
        + json.dumps(allowed)
        + ". Trường clip_indices luôn là mảng JSON số nguyên. Ví dụ đúng cho cảnh đầu nhóm là "
        + json.dumps({"clip_indices": [allowed[0]]})
        + ". Không dùng số thứ tự câu hoặc đánh số lại từ 1."
    )
    if grounded:
        rule += (
            " Mỗi mảng đúng một mã. Trích nguyên văn vào evidence hoặc điền đúng evidence_id "
            "của cảnh tương ứng. Tuyệt đối không tự đặt mã."
        )
    string = {"type": "STRING"}
    strings = {"type": "ARRAY", "items": string}

    def obj(names):
        return {"type": "OBJECT", "properties": {k: string for k in names.split()}}

    segment = obj(
        "narration_text emotion_tag voice_id visible pivot sound people consequence evidence evidence_id"
    )
    segment["properties"].update(
        clip_indices={
            "type": "ARRAY",
            "items": {"type": "INTEGER"},
            "minItems": 1,
            "maxItems": 1 if grounded else min(3, len(group)),
        },
        pause_ms={"type": "INTEGER"},
    )
    segment["required"] = ["clip_indices", "narration_text"]
    if grounded and not event and len(group) == 1 and data.get("repair") and group[0]["evidence_ids"]:
        # The request itself locks the shot. Ask for a local proof token,
        # never a second copy of the immutable source index.
        rule = (
            f"\nSửa riêng cảnh {allowed[0]}. Studio đã khóa cảnh. Quy tắc này thay thế ví dụ trước."
            " Trong segments chỉ trả đúng một phần tử gồm narration_text và evidence_id."
            " Không ghi clip_indices. Dùng chính xác một mã bằng chứng sau "
            + json.dumps(group[0]["evidence_ids"])
            + "."
        )
        segment = obj("narration_text evidence_id")
        segment["required"] = ["narration_text", "evidence_id"]
        segment["properties"]["evidence_id"] = {"type": "STRING", "enum": group[0]["evidence_ids"]}
    # Add exact limits at send time (not to the original cache identity).
    # The model sees these immediately before generating the JSON.
    if grounded:
        limits = {c["clip_index"]: c.get("max_words", 27) for c in group}
        rule += ("\nGIỚI HẠN BẮT BUỘC theo mã cảnh (đếm tiếng cách nhau bởi khoảng trắng): "
                 + json.dumps(limits) + (". Mỗi vùng một đoạn 1–3 câu liền ý; ưu tiên diễn biến và đối đáp. " if event else ". Mỗi cảnh chỉ một câu; ưu tiên hành động chính, không buộc đủ số tiếng. ")
                 + "Nếu giới hạn ngắn, rút ý phụ nhưng giữ đúng chủ thể và diễn biến. Không chép mốc giờ vào lời.")
        if data.get("repair"):
            rule += "\nLỗi cần sửa của lượt này: " + str(data["repair"])[:900]
    rule += ("\nKhi một nhân vật xuất hiện lần đầu, chỉ giới thiệu tên và vai trò đã có bằng chứng tại mốc đó; "
             "không tiết lộ danh tính trước phim.")
    if not grounded:
        part = obj("text")
        part["properties"]["clip_index"] = {"type": "INTEGER"}
        segment["properties"]["parts"] = {"type": "ARRAY", "items": part}
    result = obj("genre question")
    result["properties"].update(
        checks=strings,
        open_threads=strings,
        cast={"type": "ARRAY", "items": obj("name source_name aliases role address pronunciation evidence")},
        segments={"type": "ARRAY", "minItems": 1, "maxItems": len(group), "items": segment},
    )
    result["required"] = ["segments"]
    if compact and grounded and not (len(group) == 1 and data.get("repair")):
        # No duplicated editorial descriptions or voice tags in every row.
        segment["properties"] = {k: v for k, v in segment["properties"].items() if k in ("clip_indices", "narration_text", "evidence_id", "evidence", "visible", "pivot")}
        # evidence_id is shorter than verbatim quotations; machine validation still applies.
        segment["required"] = ["clip_indices", "narration_text", "evidence_id"]
    if event:
        segment["properties"].update(support_ids={"type":"ARRAY","items":string,"maxItems":4}, angle_ids={"type":"ARRAY","items":string,"maxItems":3})
        segment["required"] = ["clip_indices", "narration_text", "evidence_id"]
        rule += " Mỗi mã vùng là một đoạn kể liền ý; không tách theo từng ảnh. Dùng mã dẫn chứng thật, support_ids/angle_ids tùy chọn."
    return rule, result
