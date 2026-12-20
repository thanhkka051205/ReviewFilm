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
        snippet = raw[pos:]
    except ValueError:
        raise ValueError("AI trả JSON không hợp lệ. Chưa áp dụng thay đổi.") from None
    try:
        data, _ = json.JSONDecoder().raw_decode(snippet)
        return data
    except ValueError:
        repaired = re.sub(r",\s*([}\]])", r"\1", snippet)
        try:
            data, _ = json.JSONDecoder().raw_decode(repaired)
            return data
        except ValueError:
            raise ValueError("AI trả JSON không hợp lệ. Chưa áp dụng thay đổi.") from None


import math, threading, time

_GATE743 = threading.Lock()
_NEXT743 = 0.0
_PAUSE743 = 0.0
_PAUSE_MAP = {}  # (key_suffix, model_name) -> monotonic deadline
_KEY_RR = 0


class Limit743(ValueError):
    def __init__(self, message, *, scope="unknown", retry_after=None):
        super().__init__(message)
        self.scope = scope
        self.retry_after = retry_after


_SESSION_KEY = ""


def configured():
    return bool(_SESSION_KEY or os.environ.get("GEMINI_API_KEY", "").strip())


def _model_from_url(url):
    m = re.search(r"/models/([^/:]+)", str(url))
    return m.group(1) if m else "default"


def post(url, env, header, payload):
    if env != "GEMINI_API_KEY" or not configured():
        return _post(url, env, header, payload)
    global _NEXT743
    with _GATE743:
        now = time.monotonic()
        wait = max(0.0, _NEXT743 - now)
        try:
            rpm = int(os.getenv("REVIEW_AI_RPM", "6"))
        except ValueError:
            rpm = 6
        _NEXT743 = max(now, _NEXT743) + 60.0 / max(1, min(60, rpm or 6))
    if wait > 0:
        time.sleep(wait)
    return _post(url, env, header, payload)


def _post(url, env, header, payload):
    global _PAUSE743, _KEY_RR
    keys = split_api_keys((_SESSION_KEY if env == "GEMINI_API_KEY" else "") or os.environ.get(env, ""))
    selected_keys = batch_key_pool.get() if env == "GEMINI_API_KEY" else None
    if selected_keys is not None:
        keys = [k for k in keys if k in selected_keys]
    if not keys:
        if env == "GEMINI_API_KEY":
            raise ValueError(
                "Chưa có GEMINI_API_KEY. Mở Dịch & AI → Dùng khóa tạm hoặc điền khóa trong .env."
            )
        raise ValueError("Chưa có " + env + " trong .env. Lưu khóa rồi mở lại Studio hoặc dùng nguồn cục bộ.")
    mname = _model_from_url(url)
    now = time.monotonic()
    with _GATE743:
        start_idx = _KEY_RR % len(keys)
        _KEY_RR += 1
    ordered = keys[start_idx:] + keys[:start_idx]
    active_keys = [k for k in ordered if _PAUSE_MAP.get((k[-6:], mname), 0.0) <= now] if env == "GEMINI_API_KEY" else ordered
    if not active_keys:
        rem = min(_PAUSE_MAP.get((k[-6:], mname), now) - now for k in ordered)
        raise Limit743(
            f"Gemini HTTP 429 · đợi ít nhất {max(1, math.ceil(rem))} giây hoặc kiểm tra hạn mức ngày. Đã giữ phần hoàn tất."
        )
    r = None
    last_429 = 60
    last_scope = "unknown"
    for key in active_keys:
        try:
            r = requests.post(
                url,
                headers={header: ("Bearer " if header == "Authorization" else "") + key},
                json=payload,
                timeout=(10, 160),
                allow_redirects=False,
            )
        except requests.RequestException:
            raise ValueError("Mất kết nối hoặc quá hạn dịch vụ. Nguồn và phần đã xong vẫn được giữ.") from None
        if r.status_code == 429 and env == "GEMINI_API_KEY":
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
            _PAUSE_MAP[(key[-6:], mname)] = time.monotonic() + seconds
            last_429 = seconds
            try:
                details = r.json().get("error", {}).get("details") or []
            except (ValueError, AttributeError):
                details = []
            if isinstance(details, list):
                for detail in details:
                    if not isinstance(detail, dict):
                        continue
                    for violation in detail.get("violations", []) or []:
                        quota_id = str(violation.get("quotaId", "")).casefold() if isinstance(violation, dict) else ""
                        if "perday" in quota_id:
                            last_scope = "daily"
                        elif "perminute" in quota_id and last_scope != "daily":
                            last_scope = "minute"
            r = None
            if selected_keys is not None:
                break  # Keys can share a project budget; do not fan out the same call.
            continue
        break
    if r is None:
        _PAUSE743 = time.monotonic() + min(last_429, 120)
        raise Limit743(
            f"Gemini HTTP 429 · hạn mức {last_scope}; tạm dừng ít nhất {last_429} giây. Đã giữ phần xong.",
            scope=last_scope, retry_after=last_429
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
batch_options = ContextVar("batch_options", default=None)
batch_key_pool = ContextVar("batch_key_pool", default=None)
actual_model = ContextVar("actual_gemini_model", default="")


def model():
    from config import studio_gemini_allowed
    from model_access import GEMINI_DUAL, GEMINI_PAID

    value = (batch_model.get() or os.getenv("GEMINI_SUB_MODEL", "").strip() or "auto").removeprefix("models/")
    opts = batch_options.get() or {}
    if value == "auto":
        return value
    recognized = value in GEMINI_DUAL or (value in GEMINI_PAID and opts.get("gemini_billing_mode") == "paid")
    if not recognized or not studio_gemini_allowed(value, google_only=True):
        raise ValueError("Mô hình Gemini không thuộc phạm vi được phép của lô.")
    return value


def listed_candidates764(requested, opts, keys):
    from model_access import combined, per_key, google_price, allowed, GEMINI_URL
    tier = opts.get("gemini_billing_mode", "free")
    if tier == "paid" and opts.get("gemini_paid_confirmed764") is not True:
        raise ValueError("Chưa xác nhận chi phí Gemini trả phí cho lô này.")
    if tier == "free" and opts.get("gemini_free_confirmed764") is not True:
        raise ValueError("Chưa xác nhận khóa Gemini thuộc dự án Free Tier.")
    pools, _ = per_key("gemini", GEMINI_URL, keys)
    result = []
    for row in combined("gemini", GEMINI_URL, pools):
        mid = row["id"]
        price = google_price(mid)
        if not mid.startswith("gemini-") or price == "unknown" or not allowed(tier, price):
            continue
        if requested not in ("auto", mid):
            continue
        pool = {k for k, rows in pools.items() if any(x["id"] == mid for x in rows)}
        if pool:
            result.append((mid, pool))
    if not result:
        raise ValueError("Không xác minh được Gemini khả dụng cho khóa và giới hạn chi phí đã chọn.")
    return result


class Overflow(ValueError):
    pass


def gemini(prompt, document=None, search=False, stop=None, schema=None):
    check_cancelled(stop)
    parts = [{"text": prompt}]
    if document is not None:
        if len(document.encode("utf8")) > 1_500_000:
            raise ValueError("Tệp vượt 1,5 MB. Đã giữ toàn bộ nguồn, không tự cắt tệp.")
        parts.append({"text": document})
    try:
        _max_tok = max(1024, min(65536, int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))))
    except ValueError:
        _max_tok = 8192
    payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": _max_tok}}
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
    primary = model()
    opts = batch_options.get()
    keys = split_api_keys(_SESSION_KEY or os.getenv("GEMINI_API_KEY", ""))
    if not keys:
        raise ValueError("Chưa có GEMINI_API_KEY.")
    candidates = listed_candidates764(primary, opts or {}, keys)
    actual_model.set("")
    ans = None
    last_err = None
    for idx, (cand_model, eligible_keys) in enumerate(candidates):
        check_cancelled(stop)
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + cand_model + ":generateContent"
        for attempt in range(2):
            try:
                token_keys = batch_key_pool.set(eligible_keys)
                try:
                    ans = post(url, "GEMINI_API_KEY", "x-goog-api-key", payload)
                finally:
                    batch_key_pool.reset(token_keys)
                actual_model.set(str(ans.get("modelVersion") or cand_model) if isinstance(ans, dict) else cand_model)
                break
            except ValueError as exc:
                last_err = exc
                msg = str(exc)
                is_429 = isinstance(exc, Limit743) or "HTTP 429" in msg
                if is_429:
                    raise  # Respect provider quota and cooldown; do not guess project scope.
                transient = any(code in msg for code in ("HTTP 503", "HTTP 502", "HTTP 504", "Mất kết nối"))
                if not transient:
                    raise
                if attempt == 0:
                    check_cancelled(stop)
                    time.sleep(1.0)
                    continue
                if idx + 1 < len(candidates):
                    check_cancelled(stop)
                    time.sleep(0.5)
        if ans is not None:
            break
    if ans is None:
        raise last_err or ValueError("Gemini HTTP 503 · Dịch vụ tạm thời không đáp ứng.")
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


def classify_api_error(status_code=None, body_text="", exc=None):
    """Classify Gemini/LLM HTTP & transport errors into structured codes without leaking keys (v7.56)."""
    txt = f"{body_text or ''} {exc or ''}".casefold()
    if status_code == 401 or "api_key_invalid" in txt or "invalid api key" in txt:
        return {"code": "API_KEY_INVALID", "retryable": False, "switch_model": False, "message": "API key không hợp lệ. Kiểm tra lại khóa Gemini."}
    if status_code == 403:
        return {"code": "API_FORBIDDEN", "retryable": False, "switch_model": False, "message": "Không có quyền truy cập model hoặc vùng này."}
    if status_code == 404 or "not found" in txt:
        return {"code": "MODEL_UNAVAILABLE", "retryable": False, "switch_model": True, "message": "Model không tồn tại hoặc đã ngừng hỗ trợ."}
    if status_code == 429:
        if "quota" in txt or "billing" in txt or "resource_exhausted" in txt:
            return {"code": "API_QUOTA_EXHAUSTED", "retryable": True, "switch_model": True, "message": "Đã hết hạn mức quota của model/key này."}
        return {"code": "API_RATE_LIMIT", "retryable": True, "switch_model": False, "message": "Vượt giới hạn tốc độ (429). Sẽ chờ theo Retry-After."}
    if status_code == 400 and ("schema" in txt or "response_schema" in txt or "json" in txt):
        return {"code": "API_SCHEMA_UNSUPPORTED", "retryable": False, "switch_model": True, "message": "Model không hỗ trợ JSON Schema yêu cầu."}
    if status_code in (500, 502, 503, 504):
        return {"code": f"HTTP_{status_code}", "retryable": True, "switch_model": False, "message": f"Lỗi máy chủ Gemini ({status_code}). Thử lại có giới hạn."}
    if "timeout" in txt or "quá hạn" in txt:
        return {"code": "API_TIMEOUT", "retryable": True, "switch_model": False, "message": "Quá thời gian chờ phản hồi từ Gemini."}
    if "max_tokens" in txt:
        return {"code": "MAX_TOKENS", "retryable": True, "switch_model": False, "message": "Phản hồi bị cắt do chạm trần output token."}
    if "safety" in txt or "blocked" in txt:
        return {"code": "SAFETY_BLOCKED", "retryable": False, "switch_model": False, "message": "Nội dung bị bộ lọc an toàn chặn."}
    return {"code": "API_ERROR", "retryable": False, "switch_model": False, "message": "Lỗi gọi API không xác định."}
