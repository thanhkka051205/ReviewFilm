"""Shared, cancellable workbench jobs. Reserve the same project locks as Studio."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
import math
import threading
import time
from uuid import uuid4

from fastapi import HTTPException
from config import check_cancelled, RenderCancelledError

_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="workbench739")
_LOCK = threading.RLock()
_JOBS = {}


def public(job):
    with _LOCK:
        return {k: v for k, v in job.items() if k not in {"stop", "future", "host", "_finalized"}}


def _persist(host, job):
    """Keep the last result visible after an application restart, without credentials."""
    try:
        p = host.folder(job["project_id"])
        host.write_json(p / "workbench_job739.json", public(job))
    except (ValueError, OSError):
        pass


def _finish(host, job):
    """Finalize either a running or cancelled queued job exactly once.

    Always acquire the Studio mutex before the job lock, as submit/save do.
    A queued Future never calls work(), so cancellation must release its project.
    """
    with host.mutex:
        with _LOCK:
            if job.get("_finalized"):
                return
            job.update(_finalized=True, done=True, updated_at=time.time(),
                       elapsed_seconds=round(time.time()-job["started_at"], 3))
        try:
            _persist(host, job)
        finally:
            host.locked.discard(job["project_id"])


def cancel(host, jid):
    with _LOCK:
        if jid not in _JOBS:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        job = _JOBS[jid]
        if job["done"] or job["result"] is not None or job["error"]:
            return public(job)
        job["stop"].set()
        job["message"] = "Đang dừng…"
        future = job.get("future")
    if future is not None and future.cancel():
        with _LOCK:
            job.update(cancelled=True, message="Đã dừng", error=None)
        _finish(host, job)
    return public(job)


def submit(host, pid, kind, fn):
    p = host.folder(pid)
    with host.mutex:
        if pid in host.locked:
            raise HTTPException(409, "Dự án đang chạy. Dừng tác vụ trước khi tiếp tục.")
        if any(not j["done"] for j in getattr(host, "_install_jobs", {}).values()):
            raise HTTPException(409, "Chờ cài đặt công cụ hoàn tất.")
        host.locked.add(pid)
    jid = uuid4().hex
    job = dict(id=jid, project_id=pid, kind=str(kind), percent=0.0, message="Đang chờ",
               started_at=time.time(), updated_at=time.time(), done=False, error=None,
               cancelled=False, files=[], result=None, logs=[], stop=threading.Event())
    with _LOCK:
        for old in list(_JOBS):
            if len(_JOBS) < 80:
                break
            if _JOBS[old]["done"]:
                del _JOBS[old]
        _JOBS[jid] = job

    def progress(value, message):
        check_cancelled(job["stop"])
        try:
            n = float(value)
            if not math.isfinite(n):
                n = 0
        except (ValueError, TypeError):
            n = 0
        from studio_models import safe_error
        clean = safe_error(str(message))[:1000]
        with _LOCK:
            job["percent"] = max(job["percent"], min(99.0, max(0.0, n * 100)))
            job["message"] = clean
            job["updated_at"] = time.time()
            if not job["logs"] or job["logs"][-1]["message"] != clean:
                job["logs"].append({"time": time.time(), "message": clean})
                del job["logs"][:-150]

    def work():
        try:
            check_cancelled(job["stop"])
            progress(0.01, "Bắt đầu xử lý trên CPU")
            result = fn(progress, job["stop"]) or {}
            # fn must check cancellation immediately before committing its files.
            # A request arriving after a successful commit must not relabel success.
            with _LOCK:
                job.update(result=result, files=result.get("files", []), percent=100.0,
                           message=result.get("message", result.get("hint", "Hoàn tất")))
        except RenderCancelledError:
            with _LOCK:
                job.update(cancelled=True, message="Đã dừng", error=None)
        except Exception as exc:
            from studio_models import safe_error
            with _LOCK:
                job.update(error=safe_error(exc), message="Cần xử lý lỗi")
        finally:
            _finish(host, job)

    try:
        future = _POOL.submit(copy_context().run, work)
        with _LOCK:
            job["future"] = future
            cancelled_while_submitting = job["stop"].is_set() and not job["done"]
        if cancelled_while_submitting:
            cancel(host, jid)
    except Exception:
        with host.mutex:
            host.locked.discard(pid)
        with _LOCK:
            _JOBS.pop(jid, None)
        raise
    return {"id": jid, "job_url": f"/api/workbench/jobs/{jid}"}


def register(app, host):
    @app.get("/api/workbench/jobs")
    def list_jobs():
        with _LOCK:
            return {"jobs": [public(j) for j in reversed(list(_JOBS.values()))]}

    @app.get("/api/workbench/jobs/{jid}")
    def get_job(jid: str):
        with _LOCK:
            if jid not in _JOBS:
                raise HTTPException(404, "Tác vụ không còn trong phiên này. Mở lại dự án để xem kết quả đã lưu.")
            return public(_JOBS[jid])

    @app.post("/api/workbench/jobs/{jid}/cancel")
    def cancel_job(jid: str):
        return cancel(host, jid)
