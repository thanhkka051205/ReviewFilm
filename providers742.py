"""Explicit cloud actions only. No URL overrides, no secrets in response bodies or logs."""

import json, os, re
import requests
from config import split_api_keys, check_cancelled
from urllib.parse import urlparse


def parse_object(raw):
    raw = raw.strip()
    if not raw:
        raise ValueError("Dịch vụ trả trống.")
    try:
        pos = raw.index("{")
        data, _ = json.JSONDecoder().raw_decode(raw[pos:])
    except ValueError:
        raise ValueError("AI trả JSON không hợp lệ. Chưa áp dụng thay đổi.") from None
    return data


import math, threading, time

_GATE743 = threading.Lock()
_NEXT743 = 0.0
_PAUSE743 = 0.0


class Limit743(ValueError):
    pass


_SESSION_KEY = ""


def configured():
    return bool(_SESSION_KEY or os.environ.get("GEMINI_API_KEY", "").strip())


def post(url, env, header, payload):
    if env != "GEMINI_API_KEY" or not configured():
        return _post(url, env, header, payload)
    global _NEXT743, _PAUSE743
    with _GATE743:
        now = time.monotonic()
        if now < _PAUSE743:
            raise Limit743(
                f"Gemini HTTP 429 · đợi ít nhất {math.ceil(_PAUSE743-now)} giây hoặc kiểm tra hạn mức ngày. Đã giữ phần hoàn tất."
            )
        if _NEXT743 > now:
            time.sleep(_NEXT743 - now)
        try:
            rpm = int(os.getenv("REVIEW_AI_RPM", "6"))
        except ValueError:
            rpm = 6
        _NEXT743 = time.monotonic() + 60 / max(1, min(60, rpm or 6))
        return _post(url, env, header, payload)


def _post(url, env, header, payload):
    keys = split_api_keys((_SESSION_KEY if env == "GEMINI_API_KEY" else "") or os.environ.get(env, ""))
    if not keys:
        if env == "GEMINI_API_KEY":
            raise ValueError(
                "Chưa có GEMINI_API_KEY. Mở Dịch & AI → Dùng khóa tạm hoặc điền khóa trong .env."
            )
        raise ValueError("Chưa có " + env + " trong .env. Lưu khóa rồi mở lại Studio hoặc dùng nguồn cục bộ.")
    try:
        r = requests.post(
            url,
            headers={header: ("Bearer " if header == "Authorization" else "") + keys[0]},
            json=payload,
            timeout=(10, 160),
            allow_redirects=False,
        )
    except requests.RequestException:
        raise ValueError("Mất kết nối hoặc quá hạn dịch vụ. Nguồn và phần đã xong vẫn được giữ.") from None
    if r.status_code == 429 and env == "GEMINI_API_KEY":
        global _PAUSE743
        delay = getattr(r, "headers", {}).get("Retry-After", "")
        if not str(delay).isdigit():
            try:
                details = r.json()["error"]["details"]
                delay = next(
                    d["retryDelay"].rstrip("s") for d in details if isinstance(d, dict) and "retryDelay" in d
                )
            except (ValueError, KeyError, TypeError, StopIteration, AttributeError):
                delay = "60"
        try:
            seconds = min(86400, max(5, math.ceil(float(delay))))
        except (ValueError, TypeError, OverflowError):
            seconds = 60
        _PAUSE743 = time.monotonic() + seconds
        raise Limit743(
            f"Gemini HTTP 429 · tạm dừng {seconds} giây. Đã lưu phần xong. Nếu hết hạn mức ngày, dùng dịch cục bộ hoặc chờ cấp lại."
        )
    if r.status_code != 200:
        note = {
            400: "Kiểm tra mô hình và dung lượng yêu cầu",
            401: "Kiểm tra khóa",
            403: "Kiểm tra quyền truy cập",
            404: "Kiểm tra tên mô hình trong .env",
            429: "Hết hạn mức hoặc quá nhiều yêu cầu",
        }.get(r.status_code, "Hãy thử lại phần lỗi")
        raise ValueError(f"{env.split('_')[0]} · HTTP {r.status_code} · {note}.")
    try:
        return r.json()
    except ValueError:
        raise ValueError("Dịch vụ trả dữ liệu không đọc được.") from None


from contextvars import ContextVar

batch_model = ContextVar("batch_model", default="")


def model():
    value = batch_model.get() or os.getenv("GEMINI_SUB_MODEL", "").strip() or "gemini-3.5-flash-lite"
    from model_access import GEMINI_DUAL

    if value not in GEMINI_DUAL:
        raise ValueError("Kiểm tra GEMINI_SUB_MODEL.")
    return value


class Overflow(ValueError):
    pass


def gemini(prompt, document=None, search=False, stop=None, schema=None):
    check_cancelled(stop)
    parts = [{"text": prompt}]
    if document is not None:
        if len(document.encode("utf8")) > 1_500_000:
            raise ValueError("Tệp vượt 1,5 MB. Đã giữ toàn bộ nguồn, không tự cắt tệp.")
        parts.append({"text": document})
    payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0.1}}
    if search:
        payload["tools"] = [{"google_search": {}}]
    else:
        payload["generationConfig"].update(responseMimeType="application/json")
    if schema:
        payload["generationConfig"]["responseJsonSchema"] = schema
    if document is not None and not search and not schema:
        payload["generationConfig"]["responseJsonSchema"] = {
            "type": "object",
            "required": ["translations"],
            "properties": {
                "translations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["id", "text"],
                        "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
                    },
                }
            },
        }
    ans = post(
        "https://generativelanguage.googleapis.com/v1beta/models/" + model() + ":generateContent",
        "GEMINI_API_KEY",
        "x-goog-api-key",
        payload,
    )
    check_cancelled(stop)
    if (
        not isinstance(ans, dict)
        or not isinstance(ans.get("candidates"), list)
        or not ans["candidates"]
        or not isinstance(ans["candidates"][0], dict)
    ):
        raise ValueError("Gemini chưa trả nội dung. Đã giữ bản nguồn.")
    cand = ans["candidates"][0]
    if cand.get("finishReason") == "MAX_TOKENS":
        raise Overflow("Gemini trả thiếu do giới hạn độ dài.")
    if cand.get("finishReason") not in ("STOP", None):
        raise ValueError("Gemini chưa hoàn tất. Không dùng kết quả dở dang.")
    text = "".join(
        part.get("text", "") for part in cand.get("content", {}).get("parts", []) if not part.get("thought")
    )
    refs = [c.get("web", {}).get("uri") for c in cand.get("groundingMetadata", {}).get("groundingChunks", [])]
    if schema:
        from vendor.acs743.clip_intelligence import parse_llm_json

        return parse_llm_json(text), links(refs)
    return parse_object(text), links(refs)


def links(refs):
    return list(
        dict.fromkeys(
            x
            for x in refs
            if isinstance(x, str) and x.startswith("https://") and urlparse(x).hostname and len(x) < 3000
        )
    )[:10]


def openai_search(prompt):
    out = post(
        "https://api.openai.com/v1/responses",
        "OPENAI_API_KEY",
        "Authorization",
        dict(
            model=os.environ.get("OPENAI_LOOKUP_MODEL") or "gpt-5.4-mini",
            tools=[{"type": "web_search"}],
            tool_choice="required",
            input=prompt,
            store=False,
        ),
    )
    refs = []
    texts = []
    for item in out.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") != "output_text":
                continue
            texts.append(part["text"])
            refs.extend(c.get("url") for c in part.get("annotations", []) if c.get("type") == "url_citation")
    return parse_object("".join(texts)), links(refs)


def generate(prompt, model_id, mode, stop):
    if mode == "gemini":
        return gemini(prompt, stop=stop)[0]
    from offline736 import chat

    return parse_object(
        chat(
            model_id,
            prompt,
            stop=stop,
            num_predict=1600,
            timeout=180,
            schema={
                "type": "object",
                "required": ["lines"],
                "properties": {"lines": {"type": "array", "items": {"type": "string"}}},
            },
        )
    )
