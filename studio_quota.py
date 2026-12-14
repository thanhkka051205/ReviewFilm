"""Rate control shared by Review Studio jobs. Only validated local results are cached."""

from __future__ import annotations
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from pathlib import Path
import hashlib, json, math, random, re, threading, time
from uuid import uuid4
from config import check_cancelled, RenderCancelledError


@dataclass
class Runtime:
    settings: dict
    directory: Path | None
    stop: object
    notify: object
    blocked: dict
    hits: int = 0
    calls: int = 0
    retries: int = 0
    warnings: list = field(default_factory=list)
    meter: object = None
    prior_models: tuple = ()


_active = ContextVar("studio_job", default=None)
_guard = threading.Lock()
_locks = {}
_next = {}
_cooling = {}


@contextmanager
def session(settings, directory=None, stop=None, notify=None, blocked=None):
    job = Runtime(settings, directory, stop, notify, {} if blocked is None else blocked)
    token = _active.set(job)
    try:
        yield job
    finally:
        _active.reset(token)


_inside = ContextVar("studio_managed_call", default=False)
_active_model = ContextVar("studio_active_model", default=None)
_active_key = ContextVar("studio_active_key", default=None)


def managed():
    return _inside.get()


def current_model(default=None):
    val = _active_model.get()
    if val:
        return val
    return default


def current_key(default=None):
    val = _active_key.get()
    if val:
        return val
    return default


def grounded():
    job = _active.get()
    return bool(job and job.settings.get("grounded"))


def economy():
    j = _active.get()
    return bool(j and j.settings.get("economy"))


def warn(text):
    j = _active.get()
    if j and text not in j.warnings:
        j.warnings.append(text)


def prior_identity(name, identity, prior):
    """On Gemini → Auto resume, allow the old model only; hash every other input unchanged."""
    if not prior or not isinstance(identity, list):
        return
    model, vision = prior
    if name == "frame6" and identity and isinstance(identity[0], list):
        key = identity[0]
        if len(key) > 6 and key[4] == "gemini" and key[6] == "auto" and vision and vision != "auto":
            return [[*key[:6], vision, *key[7:]], *identity[1:]]
    if name in {"ai","shrink6","lore"} and len(identity) >= 3 and identity[2] == "auto" and model and model != "auto":
        if identity[1 if name=="lore" else 0] == "gemini":
            return [*identity[:2], model, *identity[3:]]


def cache(name, identity, build, accept=bool, *, reuse=False):
    """Reuse exact project inputs on continuation, or explicitly for stable frame evidence."""
    j = _active.get()
    if not j or not j.directory:
        return build()
    check_cancelled(j.stop)
    key = hashlib.sha256(
        json.dumps(identity, ensure_ascii=False, sort_keys=True, default=str).encode()
    ).hexdigest()
    path = j.directory / (name + "-" + key + ".json")
    if (reuse or j.settings.get("resume")) and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if accept(data):
                j.hits += 1
                return data
        except (OSError, ValueError, TypeError, KeyError):
            pass
    prior = prior_identity(name, identity, j.prior_models) if j.settings.get("resume") else None
    if prior is not None:
        old_key = hashlib.sha256(json.dumps(prior, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
        try:
            result = json.loads((j.directory / (name + "-" + old_key + ".json")).read_text(encoding="utf-8"))
            if not accept(result):
                raise ValueError()
            j.hits += 1
        except (OSError, ValueError, TypeError, KeyError):
            result = build()
    else:
        result = build()
    if accept(result):
        tmp = path.with_name(uuid4().hex + ".part")
        try:
            path.parent.mkdir(exist_ok=True, parents=True)
            tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            warn("Không ghi được bộ nhớ đệm. Kiểm tra dung lượng đĩa.")
        finally:
            tmp.unlink(missing_ok=True)
    return result


def units(phase, done, total, *, cached=False, span=0):
    job = _active.get()
    if job and job.meter:
        job.meter.units(phase, done, total, cached=cached, span=span)


def hits():
    job = _active.get()
    return job.hits if job else 0


def progress(message):
    job = _active.get()
    if job:
        check_cancelled(job.stop)
        _report(job, message)


def invalidate(name, identity):
    j = _active.get()
    if j and j.directory:
        key = hashlib.sha256(
            json.dumps(identity, ensure_ascii=False, sort_keys=True, default=str).encode()
        ).hexdigest()
        try:
            (j.directory / (name + "-" + key + ".json")).unlink(missing_ok=True)
        except OSError:
            warn("Không xóa được phản hồi lỗi trong bộ nhớ đệm.")


class ScriptPause(RuntimeError):
    def __init__(self, stage, detail):
        self.stage, self.reason, self.wait = stage, "vision" if stage == "Đọc hình" else "script", 0
        super().__init__(f"{stage} · {detail} Phần đã xử lý được giữ lại. Bấm Tiếp tục viết để thử lại.")


def retryable(exc):
    if isinstance(exc, (RenderCancelledError, QuotaStop, ScriptPause)):
        return False
    if re.search(r"\b(?:401|403|404|429)\b|invalid api key|api_key_invalid", str(exc), re.I):
        return False
    return isinstance(exc, (TimeoutError, ConnectionError, json.JSONDecodeError)) or (
        _model_error_kind(exc) == "transient"
        or "timeout" in type(exc).__name__.lower()
        or bool(re.search(r"\b408\b|incomplete json|không có nội dung|hết thời gian", str(exc), re.I))
    )


class QuotaStop(RuntimeError):
    def __init__(self, stage, name, reason, wait=0):
        self.stage, self.name, self.reason, self.wait = stage, name, reason, max(0, math.ceil(wait))
        text = {
            "daily": "Đã chạm hạn mức ngày. Kiểm tra giờ đặt lại hạn mức.",
            "zero": "Hạn mức (quota) bằng 0. Kiểm tra quyền dùng model và gói API.",
            "balance": "Kiểm tra số dư, ngân sách và thanh toán API.",
            "rate": "Dịch vụ đang giới hạn yêu cầu hoặc token.",
        }[reason]
        if self.wait and reason == "rate":
            text += f" Chờ ít nhất {self.wait} giây rồi thử lại."
        super().__init__(f"HTTP 429 · {stage} · {name} · {text}")


def _seconds(value):
    if not value:
        return 0
    v = str(value).strip()
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(\d+(?:\.\d+)?)?(ms|s)?", v)
    if m:
        h, mins, n, unit = m.groups()
        return int(h or 0) * 3600 + int(mins or 0) * 60 + float(n or 0) / (1000 if unit == "ms" else 1)
    try:
        return max(0, parsedate_to_datetime(v).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def inspect_limit(exc):
    """Unify requests, google-genai, OpenAI SDK, WS and aiohttp errors without logging bodies."""
    response = getattr(exc, "response", None)
    status = (
        getattr(exc, "status_code", None)
        or getattr(exc, "code", None)
        or getattr(exc, "status", None)
        or getattr(response, "status_code", None)
    )
    body = [str(exc), str(getattr(exc, "body", "")), str(getattr(exc, "details", ""))]
    if response is not None:
        try:
            body.append(json.dumps(response.json(), default=str))
        except Exception:
            pass
    raw = " ".join(body)[:30000].lower()
    if str(status) != "429" and not re.search(
        r"\b(?:http(?: status)?[ :]*429|429 resource_exhausted|resource_exhausted|rate_limit_exceeded|insufficient_quota|quota_exceeded)\b",
        raw,
    ):
        return None
    headers = (
        getattr(response, "headers", None)
        or getattr(exc, "headers", None)
        or getattr(exc, "resp_headers", None)
        or {}
    )
    hints = {str(k).lower(): v for k, v in headers.items()}
    delay = max(_seconds(hints.get("retry-after")), _seconds(hints.get("retry-after-ms")) / 1000)
    for s in re.findall(
        r'(?:retrydelay|retry_delay|retry in|try again in)[\s"\x27:=]+(\d+(?:\.\d+)?(?:ms|s|m)?)', raw
    ):
        delay = max(delay, _seconds(s))
    if not delay:
        delay = max(
            (
                _seconds(hints.get("x-ratelimit-reset-" + k))
                for k in ("requests", "tokens")
                if str(hints.get("x-ratelimit-remaining-" + k)) == "0"
            ),
            default=0,
        )
    if re.search(r'(?:limit|quotavalue|quota_value)["\x27\s:=]+0(?![\d.])', raw):
        return "zero", 0
    if (
        re.search(
            r"insufficient_quota|billing_hard_limit|insufficient (?:credits|balance)|credit balance|exceeded your current quota, please check your plan and billing details|quota_exceeded",
            raw,
        )
        and "googleapis.com" not in raw
    ):
        return "balance", 0
    is_minute = bool(re.search(r"per[_\s-]?minute|perminute|\brpm\b|\btpm\b|requests/min|tokens/min", raw))
    if (
        not is_minute
        and not delay
        and re.search(r"requestsperday|tokensperday|per[_\s-]?day|daily|\brpd\b|requests/day|tokens/day", raw)
    ):
        return "daily", 0
    return "rate", min(delay, 31536000)


def _report(job, msg):
    try:
        from studio_log import log_event

        log_event("Tiến trình", msg)
    except Exception:
        pass
    if job and job.notify:
        job.notify(msg)


def _sleep(seconds, stop):
    job = _active.get()
    if job and job.meter:
        job.meter.waiting(seconds)
    try:
        if stop is None:
            time.sleep(seconds)
        else:
            stop.wait(seconds)
            check_cancelled(stop)
    finally:
        if job and job.meter:
            job.meter.waiting(0)


def controlled(
    fn,
    *,
    stage,
    service,
    model,
    key,
    voice=False,
    local=False,
    cancel=None,
    max_rate_retries=None,
    try_nonblocking=False,
):
    """Serialize each service/model, including across queued films. No transparent provider change."""
    j = _active.get()
    opts = j.settings if j else {}
    stop = cancel or (j.stop if j else None)
    check_cancelled(stop)
    label = re.sub(r"[^\w .:/-]", "", str(model))[:79]
    if re.search(r"sk-|AIza|AQ\.|https?://", label, re.I):
        label = "API"
    name = service + (" · " + label if label else "")
    lane = (service, model)
    account = (lane, hashlib.sha256(str(key or "").encode()).digest())
    rpm = (
        0
        if local or not j
        else max(0, min(600, int(opts.get("tts_rpm" if voice else "ai_rpm", 10 if voice else 15))))
    )
    attempts = max(0, min(4, int(opts.get("retries", 2)))) if j and j.directory else (0 if j else 1)
    if max_rate_retries is not None:
        attempts = min(attempts, max(0, int(max_rate_retries)))
    with _guard:
        lock = _locks.setdefault(
            lane, threading.BoundedSemaphore(2) if service == "Microsoft Edge" else threading.Lock()
        )
    if try_nonblocking:
        if not lock.acquire(blocking=False):
            raise BlockingIOError("lane_busy")
    else:
        while not lock.acquire(timeout=0.25):
            check_cancelled(stop)
    try:
        check_cancelled(stop)
        if j and account in j.blocked:
            reason, until = j.blocked[account]
            if reason == "rate" and until <= time.monotonic():
                j.blocked.pop(account, None)
            else:
                raise QuotaStop(stage, name, reason, until - time.monotonic())
        now = time.monotonic()
        until = _cooling.get(account, 0)
        if until > now:
            raise QuotaStop(stage, name, "rate", until - now)
        for attempt in range(attempts + 1):
            check_cancelled(stop)
            if rpm:
                seconds = _next.get(account, 0) - time.monotonic()
                if seconds > 0:
                    if seconds > 0.75:
                        _report(j, f"{stage} · Giãn nhịp {math.ceil(seconds)} giây · {name}")
                    _sleep(seconds, stop)
                _next[account] = time.monotonic() + 60 / rpm
            if j:
                j.calls += 1
                _report(j, f"{stage} · {name} · Lượt {j.calls}")
            try:
                token = _inside.set(True)
                try:
                    return fn()
                finally:
                    _inside.reset(token)
            except QuotaStop:
                raise
            except Exception as exc:
                info = inspect_limit(exc)
                if not info:
                    raise
                reason, minimum = info
                delay = max(minimum, 2 ** (attempt + 2)) + random.uniform(0.1, 0.65)
                deadline = time.monotonic() + (delay if reason == "rate" else 0)
                if reason == "rate":
                    _cooling[account] = deadline
                if reason != "rate" or attempt >= attempts or delay > 125:
                    if j:
                        j.blocked[account] = (reason, deadline)
                    raise QuotaStop(stage, name, reason, deadline - time.monotonic()) from None
                if j:
                    j.retries += 1
                _report(j, f"{stage} · HTTP 429 · Chờ {math.ceil(delay)} giây · Thử lại {attempt + 1}/{attempts}")
                _sleep(delay, stop)
                _cooling.pop(account, None)
    finally:
        lock.release()


def _model_error_kind(exc):
    """Return 'permanent' (404/unsupported), 'transient' (5xx/timeout/empty), or None."""
    status = (
        getattr(exc, "status_code", None)
        or getattr(getattr(exc, "response", None), "status_code", None)
        or getattr(exc, "code", None)
    )
    raw = str(exc).lower()
    if not status:
        m = re.search(r"\b(400|404|500|502|503|504)\b", raw)
        if m:
            status = int(m.group(1))
    try:
        code = int(status) if status is not None else 0
    except (TypeError, ValueError):
        code = 0
    if (
        code == 404
        or "not_found" in raw
        or "is not found for api version" in raw
        or "not supported for generatecontent" in raw
    ):
        return "permanent"
    if code == 400 and any(
        tok in raw
        for tok in (
            "json",
            "response_mime_type",
            "multimodal",
            "image",
            "vision",
            "developer instruction",
            "not enabled",
            "unsupported",
        )
    ):
        return "permanent"
    if (
        code in (500, 502, 503, 504)
        or any(
            tok in raw
            for tok in (
                "unavailable",
                "bad gateway",
                "timeout",
                "timed out",
                "deadline",
                "connection",
                "empty",
                "rỗng",
                "không phải đối tượng hợp lệ",
                "expecting value",
                "unterminated string",
                "safety",
                "blocked",
            )
        )
        or isinstance(exc, TimeoutError)
    ):
        return "transient"
    return None


def ai_call(cfg, stage, fn, model=None, *, auto_fallback=True):
    from config import build_gemini_model_candidates, split_api_keys

    provider = cfg.provider
    base = str(cfg.base_url or "")
    if provider == "openai_compatible":
        from urllib.parse import urlsplit

        host = urlsplit(base).hostname or ""
        local = host in {"localhost", "127.0.0.1", "::1"}
        name = {"api.groq.com": "Groq", "api.mistral.ai": "Mistral", "openrouter.ai": "OpenRouter"}.get(
            host, "AI trên PC" if local else "API tương thích"
        )
    else:
        local = False
        name = "Google Gemini" if provider == "gemini" else "OpenAI"

    requested_model = model or cfg.model
    if provider != "gemini" or not auto_fallback:
        actual = (
            build_gemini_model_candidates(requested_model, cfg.api_key, include_cascade=False)[0]
            if provider == "gemini" and str(requested_model or "").strip().lower() == "auto"
            else requested_model
        )
        t_m = _active_model.set(actual)
        selected = (split_api_keys(cfg.api_key) or [""])[0] if provider == "gemini" else cfg.api_key
        t_k = _active_key.set(selected)
        try:
            return controlled(fn, stage=stage, service=name, model=actual, key=selected, local=local)
        finally:
            _active_model.reset(t_m)
            _active_key.reset(t_k)

    keys = split_api_keys(cfg.api_key) or [cfg.api_key or ""]
    if len(keys) > 1:
        with _guard:
            good_key = globals().get("_GOOD_GEMINI_KEY")
            if good_key in keys:
                keys = [good_key] + [k for k in keys if k != good_key]
    from config import gemini_pairs
    pairs = gemini_pairs(requested_model, keys)
    j = _active.get()
    stop = j.stop if j else None

    def run_pass(*, allow_rate_wait: bool):
        transient_count = 0
        last_quota = None
        last_err = None
        min_cool_wait = None
        now = time.monotonic()
        for idx, (cand_model, key) in enumerate(pairs):
            check_cancelled(stop)
            lane = (name, cand_model)
            account = (lane, hashlib.sha256(str(key or "").encode()).digest())
            now = time.monotonic()
            if j and account in j.blocked:
                reason, until = j.blocked[account]
                if reason == "rate" and until <= now:
                    j.blocked.pop(account, None)
                else:
                    last_quota = QuotaStop(stage, f"{name} · {cand_model}", reason, until - now)
                    if reason == "rate":
                        min_cool_wait = min(min_cool_wait or float("inf"), until - now)
                    continue
            try:
                from config import is_gemini_model_dead

                dead_reason = is_gemini_model_dead(key, cand_model)
                if dead_reason:
                    last_quota = QuotaStop(
                        stage,
                        f"{name} · {cand_model}",
                        "zero" if dead_reason in ("permanent", "zero") else "daily",
                        0,
                    )
                    continue
            except Exception:
                pass
            cool_until = _cooling.get(account, 0)
            if cool_until > now:
                wait_s = cool_until - now
                if min_cool_wait is None or wait_s < min_cool_wait:
                    min_cool_wait = wait_s
                if not allow_rate_wait:
                    last_quota = QuotaStop(stage, f"{name} · {cand_model}", "rate", wait_s)
                    continue
            has_more = idx < len(pairs) - 1
            t_m = _active_model.set(cand_model)
            t_k = _active_key.set(key)
            key_tail = f"khóa {keys.index(key) + 1}"
            call_t0 = time.monotonic()
            try:
                res = controlled(
                    fn,
                    stage=stage,
                    service=name,
                    model=cand_model,
                    key=key,
                    local=local,
                    max_rate_retries=0,
                    try_nonblocking=(not allow_rate_wait and has_more),
                )
                if j is not None:
                    j.settings["_last_gemini_model"] = cand_model
                with _guard:
                    globals()["_GOOD_GEMINI_KEY"] = key
                try:
                    from studio_log import log_event

                    log_event(stage, f"OK · {cand_model} ({key_tail}) trong {time.monotonic() - call_t0:.2f}s")
                except Exception:
                    pass
                return True, res, None, None
            except BlockingIOError:
                if min_cool_wait is None or 1.5 < min_cool_wait:
                    min_cool_wait = 1.5
                continue
            except QuotaStop as qexc:
                last_quota = qexc
                if qexc.reason in ("daily", "zero"):
                    try:
                        from config import mark_gemini_model_dead

                        mark_gemini_model_dead(key, cand_model, qexc.reason, ttl=900.0)
                    except Exception:
                        pass
                if qexc.reason == "rate" and qexc.wait > 0:
                    if min_cool_wait is None or qexc.wait < min_cool_wait:
                        min_cool_wait = float(qexc.wait)
                if has_more:
                    _report(
                        j,
                        f"{stage} · {cand_model} ({key_tail}) giới hạn ({qexc.reason}), chuyển model tiếp theo...",
                    )
                continue
            except Exception as exc:
                # A deadline belongs to this payload. Split it before trying another large request.
                if isinstance(exc, RenderCancelledError) or (
                    j
                    and (
                        isinstance(exc, (TimeoutError, ConnectionError, json.JSONDecodeError))
                        or "timeout" in type(exc).__name__.lower()
                        or re.search(r"timeout|timed out|deadline|connection reset", str(exc), re.I)
                    )
                ):
                    raise
                kind = _model_error_kind(exc)
                if not kind:
                    raise
                last_err = exc
                if kind == "transient":
                    transient_count += 1
                    if transient_count >= 2:
                        raise
                if kind == "permanent":
                    if j:
                        j.blocked[account] = ("zero", 0)
                    try:
                        from config import mark_gemini_model_dead

                        mark_gemini_model_dead(key, cand_model, "permanent", ttl=3600.0)
                    except Exception:
                        pass
                if has_more:
                    short_err = type(exc).__name__
                    _report(j, f"{stage} · {cand_model} lỗi ({kind}: {short_err}), chuyển model tiếp theo...")
                continue
            finally:
                _active_model.reset(t_m)
                _active_key.reset(t_k)
        return False, None, last_quota, (last_err, min_cool_wait)

    ok, res, last_quota, extra = run_pass(allow_rate_wait=False)
    if ok:
        return res
    last_err, min_cool_wait = extra
    wait_rounds = min(2, max(0, int(j.settings.get("retries", 2)))) if j else 2
    for wait_round in range(wait_rounds):
        wait_s = min_cool_wait
        if (wait_s is None or wait_s <= 0) and last_quota is not None and last_quota.reason == "rate":
            wait_s = float(last_quota.wait or 15)
        if wait_s is None or wait_s <= 0 or wait_s > 90:
            break
        _report(
            j, f"{stage} · Các model đang giãn nhịp · Chờ {math.ceil(wait_s)} giây (vòng {wait_round + 1}/{wait_rounds})..."
        )
        _sleep(wait_s + 0.5, stop)
        now = time.monotonic()
        for acc, until in list(_cooling.items()):
            if until <= now:
                _cooling.pop(acc, None)
        ok2, res2, last_quota2, extra2 = run_pass(allow_rate_wait=True)
        if ok2:
            return res2
        last_quota = last_quota2 or last_quota
        last_err = (extra2[0] if extra2 else None) or last_err
        min_cool_wait = extra2[1] if extra2 else None
    if last_quota is not None:
        raise last_quota
    if last_err is not None:
        raise last_err
    raise QuotaStop(stage, name, "daily", 0)


def voice_call(cfg, fn, cancel):
    values = {
        "gemini_tts": ("Google Gemini", cfg.gemini_tts_model, cfg.gemini_api_key),
        "openai_tts": ("OpenAI", cfg.openai_tts_model, cfg.openai_tts_key),
        "elevenlabs_tts": ("ElevenLabs", cfg.elevenlabs_model, cfg.elevenlabs_api_key),
        "azure_tts": ("Azure Speech", cfg.azure_voice, cfg.api_key),
        "api": ("OmniVoice API", "", cfg.api_key),
        "edge_tts": ("Microsoft Edge", cfg.edge_voice, ""),
    }
    if cfg.mode not in values:
        return fn()
    provider, model, key = values[cfg.mode]
    return controlled(
        fn,
        stage="Giọng đọc",
        service=provider,
        model=model,
        key=key,
        voice=True,
        cancel=cancel,
        local=cfg.mode in ("edge_tts", "api"),
    )
