"""v7.49 Cloud provider client: multi-key rotation across ALL retryable errors (400/401/403/404/429/500/503),
Auto model chain, per-(model,key) HTTP 429 cooldown, sanitized Google error body capture,
optional OpenAI-compatible cloud fallback (Groq / Mistral / OpenRouter / OpenAI) before local Ollama,
JSON repair, and structured error log capture. No secrets in response bodies or logs.
"""

from collections import deque
from contextvars import ContextVar
import json
import math
import os
import re
import threading
import time
from urllib.parse import urlparse

import requests

from config import check_cancelled, split_api_keys

AUTO_MODEL_CHAIN = (
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)

_GATE743 = threading.Lock()
_NEXT_BY_KEY = {}
_PAUSE_BY_MODEL_KEY = {}
_KEY_CURSOR = 0
_SESSION_KEY = ""
_ERROR_LOG = deque(maxlen=100)

batch_model = ContextVar("batch_model", default="auto")


class Limit743(ValueError):
    pass


class Overflow(ValueError):
    pass


def _sanitize_text(text):
    """Strip any API-key-like tokens from diagnostic strings."""
    s = str(text or "")
    for pat in (
        r"AQ\.[A-Za-z0-9._-]{8,}",
        r"AIza[A-Za-z0-9._-]{8,}",
        r"sk-[A-Za-z0-9._-]{8,}",
        r"gsk_[A-Za-z0-9._-]{8,}",
        r"mstrl_[A-Za-z0-9._-]{8,}",
    ):
        s = re.sub(pat, "[REDACTED_KEY]", s)
    return s


def _extract_error_detail(resp):
    """Extract clean human-readable error message from provider HTTP JSON response."""
    try:
        data = resp.json()
        err = data.get("error")
        if isinstance(err, dict):
            msg = str(err.get("message") or "").strip()
            status = str(err.get("status") or "").strip()
            if status and msg:
                return _sanitize_text(f"{status}: {msg}")[:320]
            if msg:
                return _sanitize_text(msg)[:320]
        if isinstance(err, str) and err.strip():
            return _sanitize_text(err)[:320]
    except Exception:
        pass
    try:
        raw = (resp.text or "").strip().replace("\n", " ")
        return _sanitize_text(raw)[:260]
    except Exception:
        return ""


def record_error(stage, message, detail="", model_name="", http_status=None):
    """Store sanitized structured error info for copy-paste debugging."""
    entry = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "stage": str(stage or "api"),
        "model": str(model_name or ""),
        "http_status": http_status,
        "message": _sanitize_text(message)[:400],
        "detail": _sanitize_text(detail)[:1000],
    }
    _ERROR_LOG.appendleft(entry)
    return entry


def recent_errors(limit=25):
    return list(_ERROR_LOG)[: max(1, int(limit or 25))]


def repair_json_text(raw):
    """Best-effort repair for markdown-fenced, trailing-comma, or wrapped JSON."""
    if not isinstance(raw, str):
        return raw
    text = raw.strip()
    if not text:
        return text
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    if fence:
        text = fence.group(1).strip()
    start = re.search(r"[\[{]", text)
    if start:
        text = text[start.start() :]
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text


def parse_object(raw):
    raw = repair_json_text(raw)
    if not raw or not isinstance(raw, str):
        raise ValueError("Dịch vụ trả trống.")
    try:
        pos = raw.index("{")
        data, _ = json.JSONDecoder().raw_decode(raw[pos:])
    except ValueError:
        try:
            data = json.loads(raw)
        except ValueError:
            raise ValueError("AI trả JSON không hợp lệ. Chưa áp dụng thay đổi.") from None
    if not isinstance(data, dict):
        raise ValueError("AI trả JSON không phải đối tượng hợp lệ.")
    return data


def _gemini_keys():
    return split_api_keys(_SESSION_KEY or os.environ.get("GEMINI_API_KEY", ""))


def configured():
    return bool(_gemini_keys())


def model_candidates():
    """Return ordered Gemini models to try based on batch_model / .env."""
    from model_access import GEMINI_DUAL

    selected = (batch_model.get() or "").strip()
    env_model = os.getenv("GEMINI_SUB_MODEL", "").strip()
    if selected and selected != "auto":
        if selected not in GEMINI_DUAL:
            raise ValueError("Kiểm tra GEMINI_SUB_MODEL.")
        chain = [selected] + [m for m in AUTO_MODEL_CHAIN if m != selected and m in GEMINI_DUAL]
        return chain
    ordered = []
    if env_model and env_model in GEMINI_DUAL and env_model not in ordered:
        ordered.append(env_model)
    for m in AUTO_MODEL_CHAIN:
        if m in GEMINI_DUAL and m not in ordered:
            ordered.append(m)
    return ordered or ["gemini-3.5-flash-lite"]


def model():
    return model_candidates()[0]


def _retry_delay_seconds(resp):
    delay = getattr(resp, "headers", {}).get("Retry-After", "")
    if not str(delay).isdigit():
        try:
            details = resp.json()["error"]["details"]
            delay = next(
                d["retryDelay"].rstrip("s") for d in details if isinstance(d, dict) and "retryDelay" in d
            )
        except (ValueError, KeyError, TypeError, StopIteration, AttributeError):
            delay = "60"
    try:
        return min(86400, max(5, math.ceil(float(delay))))
    except (ValueError, TypeError, OverflowError):
        return 60


def post(url, env, header, payload, model_name=""):
    if env != "GEMINI_API_KEY" or not configured():
        return _post(url, env, header, payload, model_name=model_name)
    global _KEY_CURSOR
    keys = _gemini_keys()
    last_err = None
    for offset in range(len(keys)):
        idx = (_KEY_CURSOR + offset) % len(keys)
        pkey = (model_name or "default", idx)
        with _GATE743:
            now = time.monotonic()
            pause_until = _PAUSE_BY_MODEL_KEY.get(pkey, 0.0)
            if now < pause_until:
                last_err = Limit743(
                    f"Gemini HTTP 429 ({model_name or 'auto'}) · đợi {math.ceil(pause_until - now)} giây."
                )
                continue
            next_ok = _NEXT_BY_KEY.get(idx, 0.0)
            if next_ok > now:
                time.sleep(min(2.0, next_ok - now))
            try:
                rpm = int(os.getenv("REVIEW_AI_RPM", "10"))
            except ValueError:
                rpm = 10
            _NEXT_BY_KEY[idx] = time.monotonic() + 60 / max(1, min(60, rpm or 10))
            _KEY_CURSOR = (idx + 1) % len(keys)
        try:
            return _post(
                url,
                env,
                header,
                payload,
                key_override=keys[idx],
                pkey=pkey,
                model_name=model_name,
                key_idx=idx + 1,
            )
        except Limit743 as exc:
            last_err = exc
            continue
        except ValueError as exc:
            # v7.49: Rotate across remaining Gemini keys on 400/401/403/404/500/503 instead of aborting on key #1
            if re.search(r"HTTP (400|401|403|404|500|503)", str(exc)):
                last_err = exc
                continue
            raise
    if last_err:
        raise last_err
    raise ValueError("Chưa có GEMINI_API_KEY hợp lệ.")


def _post(url, env, header, payload, key_override=None, pkey=None, model_name="", key_idx=None):
    keys = [key_override] if key_override else split_api_keys(
        (_SESSION_KEY if env == "GEMINI_API_KEY" else "") or os.environ.get(env, "")
    )
    if not keys:
        if env == "GEMINI_API_KEY":
            raise ValueError(
                "Chưa có GEMINI_API_KEY. Mở Dịch & AI → Dùng khóa tạm hoặc điền khóa trong .env."
            )
        raise ValueError("Chưa có " + env + " trong .env. Lưu khóa rồi mở lại Studio hoặc dùng nguồn cục bộ.")
    klabel = f" · key#{key_idx}" if key_idx else ""
    try:
        r = requests.post(
            url,
            headers={header: ("Bearer " if header == "Authorization" else "") + keys[0]},
            json=payload,
            timeout=(12, 180),
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        msg = f"Mất kết nối hoặc quá hạn dịch vụ ({model_name or env}{klabel}). Nguồn và phần đã xong vẫn được giữ."
        record_error("network", msg, _sanitize_text(exc), model_name=model_name)
        raise ValueError(msg) from None

    if r.status_code == 429 and env == "GEMINI_API_KEY":
        seconds = _retry_delay_seconds(r)
        detail = _extract_error_detail(r)
        if pkey is not None:
            _PAUSE_BY_MODEL_KEY[pkey] = time.monotonic() + seconds
        msg = (
            f"Gemini HTTP 429 ({model_name or 'auto'}{klabel}) · tạm dừng {seconds}s. "
            + (f"[{detail}] " if detail else "")
            + "Đang tự đổi khóa/model dự phòng."
        )
        record_error("gemini_429", msg, detail, model_name=model_name, http_status=429)
        raise Limit743(msg)

    if r.status_code != 200:
        detail = _extract_error_detail(r)
        note = {
            400: "Kiểm tra mô hình và dung lượng yêu cầu",
            401: "Khóa API không hợp lệ hoặc không hỗ trợ loại xác thực này",
            403: "Kiểm tra quyền truy cập API",
            404: "Mô hình không tồn tại hoặc không khả dụng",
            429: "Hết hạn mức hoặc quá nhiều yêu cầu",
            500: "Máy chủ AI đang lỗi tạm thời",
            503: "Máy chủ AI quá tải tạm thời",
        }.get(r.status_code, "Hãy thử lại phần lỗi")
        detail_part = f" · {detail}" if detail else ""
        msg = f"{env.split('_')[0]} · HTTP {r.status_code} ({model_name or 'default'}{klabel}) · {note}{detail_part}."
        record_error("http", msg, detail, model_name=model_name, http_status=r.status_code)
        raise ValueError(msg)
    try:
        return r.json()
    except ValueError:
        msg = "Dịch vụ trả dữ liệu không đọc được."
        record_error("json", msg, "", model_name=model_name)
        raise ValueError(msg) from None


def gemini(prompt, document=None, search=False, stop=None, schema=None, max_output_tokens=16384):
    check_cancelled(stop)
    parts = [{"text": prompt}]
    if document is not None:
        if len(document.encode("utf8")) > 2_000_000:
            raise ValueError("Tệp vượt 2 MB. Đã giữ toàn bộ nguồn, không tự cắt tệp.")
        parts.append({"text": document})
    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.25 if schema else 0.1,
            "maxOutputTokens": int(max_output_tokens or 16384),
        },
    }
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

    candidates = model_candidates()
    last_exc = None
    for mname in candidates:
        check_cancelled(stop)
        try:
            ans = post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{mname}:generateContent",
                "GEMINI_API_KEY",
                "x-goog-api-key",
                payload,
                model_name=mname,
            )
        except (Limit743, ValueError) as exc:
            last_exc = exc
            # v7.49: Rotate to next model on 400/401/403/404/429/500/503
            if isinstance(exc, Limit743) or re.search(r"HTTP (400|401|403|404|429|500|503)", str(exc)):
                continue
            raise
        check_cancelled(stop)
        if (
            not isinstance(ans, dict)
            or not isinstance(ans.get("candidates"), list)
            or not ans["candidates"]
            or not isinstance(ans["candidates"][0], dict)
        ):
            last_exc = ValueError("Gemini chưa trả nội dung. Đã giữ bản nguồn.")
            continue
        cand = ans["candidates"][0]
        if cand.get("finishReason") == "MAX_TOKENS":
            raise Overflow(f"Gemini ({mname}) trả thiếu do giới hạn độ dài.")
        if cand.get("finishReason") not in ("STOP", None):
            last_exc = ValueError(f"Gemini ({mname}) chưa hoàn tất ({cand.get('finishReason')}).")
            continue
        text = "".join(
            part.get("text", "") for part in cand.get("content", {}).get("parts", []) if not part.get("thought")
        )
        refs = [c.get("web", {}).get("uri") for c in cand.get("groundingMetadata", {}).get("groundingChunks", [])]
        if schema:
            from vendor.acs743.clip_intelligence import parse_llm_json

            repaired = repair_json_text(text)
            try:
                parsed = parse_llm_json(repaired)
            except Exception:
                parsed = json.loads(repaired)
            return parsed, links(refs)
        return parse_object(text), links(refs)

    if last_exc:
        raise last_exc
    raise ValueError("Không gọi được mô hình Gemini nào. Kiểm tra API key hoặc dùng Ollama cục bộ.")


# v7.49: Secondary cloud fallback chain (Groq -> Mistral -> OpenRouter -> OpenAI)
# Used ONLY when ALL Gemini keys+models fail, BEFORE dropping down to local Ollama qwen2.5vl:3b.
CLOUD_FALLBACK_PROVIDERS = (
    ("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile", "groq"),
    ("MISTRAL_API_KEY", "https://api.mistral.ai/v1/chat/completions", "mistral-small-latest", "mistral"),
    ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions", "google/gemini-2.0-flash-exp:free", "openrouter"),
    ("OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions", "gpt-4o-mini", "openai"),
)


def cloud_fallback_available():
    return [p for p in CLOUD_FALLBACK_PROVIDERS if split_api_keys(os.environ.get(p[0], ""))]


def cloud_fallback_json(prompt, stop=None, max_tokens=8192):
    """Call secondary cloud OpenAI-compatible providers in priority order. Returns (parsed_json, provider_label)."""
    from vendor.acs743.clip_intelligence import parse_llm_json

    providers = cloud_fallback_available()
    if not providers:
        raise ValueError("Không có khóa cloud dự phòng (Groq/Mistral/OpenRouter/OpenAI).")
    last_err = None
    for env_name, url, default_model, label in providers:
        check_cancelled(stop)
        model_id = os.getenv(f"{label.upper()}_FALLBACK_MODEL", default_model).strip() or default_model
        payload = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": "Bạn là biên kịch review phim tiếng Việt. Chỉ trả JSON hợp lệ."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.25,
            "max_tokens": int(min(16384, max(2048, max_tokens))),
            "response_format": {"type": "json_object"},
        }
        try:
            ans = _post(url, env_name, "Authorization", payload, model_name=f"{label}:{model_id}")
            content = ans["choices"][0]["message"]["content"]
            repaired = repair_json_text(content)
            try:
                parsed = parse_llm_json(repaired)
            except Exception:
                parsed = json.loads(repaired)
            return parsed, f"{label}:{model_id}"
        except Exception as exc:
            last_err = exc
            record_error("cloud_fallback", str(exc), model_name=f"{label}:{model_id}")
            continue
    if last_err:
        raise last_err
    raise ValueError("Không gọi được provider cloud dự phòng nào.")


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
        model_name="openai-web-search",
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
            num_predict=2400,
            timeout=180,
            schema={
                "type": "object",
                "required": ["lines"],
                "properties": {"lines": {"type": "array", "items": {"type": "string"}}},
            },
        )
    )
