"""Per-job wall clock and progress based on completed work, independent of HTTP polling."""

from __future__ import annotations
import math
import threading
import time

LABELS = {
    "prepare": "Chuẩn bị",
    "vision": "Đọc hình",
    "context": "Đối chiếu nguồn",
    "write": "Viết lời",
    "audit": "Duyệt lời",
    "speech": "Tạo giọng",
    "match": "Căn cảnh",
    "render": "Dựng hình",
    "mux": "Ghép và kiểm tra",
    "other": "Xử lý",
}
BATCH = {"vision": 4, "write": 7, "audit": 10}


class JobClock:
    def __init__(self, action, settings, project, now=time.monotonic):
        self.now = now
        self.lock = threading.RLock()
        self.started = self.last = now()
        self.action = action
        self.adaptive_vision = bool(settings.get("offline_pipeline") and settings.get("local_vision_policy", "auto") != "full")
        self.phase_started = self.started
        self.phase_times = {}
        self.wait_until = 0
        self.rpm = int(settings.get("ai_rpm") or 0)
        seconds = max(1, float(project.get("seconds") or 60))
        n = max(1, round(seconds / 12))
        lines = len(project.get("spans") or []) or n
        interval = max(5, 60 / self.rpm if self.rpm else 0)
        self.cost = {
            "prepare": 3 + seconds * (0.005 if project.get("subs") else 0.055),
            "vision": interval / 4,
            "context": interval,
            "write": max(8, interval) / 7,
            "audit": max(6, interval) / 10,
            "speech": 1.6,
            "match": 0.15,
            "render": 0.55,
            "mux": 3.0,
            "other": 6,
        }
        if settings.get("grounded") is False:
            self.cost["write"] /= 2
        if settings.get("voice_provider") == "external":
            self.cost["speech"] = 0.08 if settings.get("take_srt") else 0.6
        if settings.get("voice_provider") in ("gemini_tts", "openai_tts", "elevenlabs_tts", "azure_tts"):
            self.cost["speech"] = max(2, 60 / max(1, int(settings.get("tts_rpm") or 30)))
        plan = {}
        if action in ("script", "auto") and settings.get("writer") != "manual":
            plan["prepare"] = 1
            if settings.get("vision", True):
                plan["vision"] = min(n,24) if self.adaptive_vision else n
            plan.update(context=1, write=n)
            if settings.get("ai_audit", True):
                plan["audit"] = n
        if action == "review_saved":
            plan["audit"] = lines
        if action in ("auto", "voice", "revoice"):
            plan.update(speech=1 if action == "revoice" else lines, match=lines)
        if action in ("auto", "export"):
            plan.update(render=lines, mux=1)
        if action in ("extract_srt", "voice_srt", "youtube", "audit"):
            plan["other"] = 100
            self.cost["other"] = (2 + seconds * 0.09) / 100
        self.plan = plan or {"other": 1}
        self.key = next(iter(self.plan))
        self.done = self.samples = self.seconds = 0
        self.span = 1
        self.percent = 1.0

    def waiting(self, delay):
        with self.lock:
            self.wait_until = self.now() + max(0, delay) if delay else 0

    def units(self, key, done, total, cached=False, span=0):
        with self.lock:
            if key not in self.plan:
                return
            t = self.now()
            total = max(1, total)
            done = min(total, max(0, done))
            if key != self.key:
                if list(self.plan).index(key) < list(self.plan).index(self.key):
                    return
                self.phase_times[self.key] = self.phase_times.get(self.key,0.0) + max(0,t-self.phase_started)
                self.phase_started = t
                self.key, self.done, self.last = key, 0, t
                self.seconds = self.samples = 0
            if done < self.done:
                return
            self.plan[key] = total
            if key in ("vision", "write", "speech") and not (key == "vision" and self.adaptive_vision):
                for next_key in {
                    "vision": ("write", "audit"),
                    "write": ("audit",),
                    "speech": ("match", "render"),
                }[key]:
                    if next_key in self.plan:
                        self.plan[next_key] = total
            if done > self.done:
                dt = max(0, t - self.last)
                if not cached and dt >= 0.01:
                    self.samples += done - self.done
                    self.seconds += dt
                self.last, self.done = t, done
            self.span = span or BATCH.get(key, 1)
            weights = {k: max(1, v * self.cost[k]) for k, v in self.plan.items()}
            already = sum(weights[k] for k in list(self.plan)[: list(self.plan).index(key)])
            self.percent = max(
                self.percent, min(99, 100 * (already + weights[key] * done / total) / sum(weights.values()))
            )

    def snapshot(self):
        with self.lock:
            t = self.now()
            key = self.key
            total = self.plan[key]
            left = total - self.done
            idle = max(0, t - self.last)
            waiting = max(0, self.wait_until - t)
            pace = self.seconds / self.samples if self.samples else self.cost[key]
            # A batch is not a series of individual callbacks. Never credit
            # the next batch before this one has actually returned.
            in_flight = min(left, self.span)
            pending = (left - in_flight) * pace
            batch_cost = pace * in_flight
            future = sum(
                max(1, self.plan[k] * self.cost[k]) for k in list(self.plan)[list(self.plan).index(key) + 1 :]
            )
            stage_remaining = pending + max(waiting, batch_cost - idle, 0)
            if key == "vision" and self.adaptive_vision:
                stage_remaining=min(stage_remaining,max(0,90-(t-self.phase_started)))
            remain = future + stage_remaining
            slow = idle > max(12, batch_cost * 1.8)
            status = "measured" if self.samples else "initial"
            if waiting:
                status = "waiting"
            elif slow or remain <= 0:
                status = "overdue"
            title = LABELS[key]
            if total > 1:
                title += f" · {int(self.done)}/{int(total)}"
            return dict(
                percent=int(self.percent),
                elapsed_sec=round(max(0, t - self.started), 1),
                eta_sec=math.ceil(remain) if status != "overdue" else None,
                eta_state=status,
                eta_phase=title,
                idle_sec=int(idle),
                wait_sec=math.ceil(waiting),
                unit_total=total,
                unit_done=self.done,
            )

    def timing_report(self):
        with self.lock:
            t=self.now(); times=dict(self.phase_times)
            times[self.key]=times.get(self.key,0.0)+max(0,t-self.phase_started)
            return {"elapsed_seconds":round(max(0,t-self.started),3),"stage_seconds":{k:round(v,3) for k,v in times.items()},"note":"Wall time between progress phases, includes waits. Not a throughput guarantee."}
