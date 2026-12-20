"""Strict pipeline evidence and bounded repair primitives."""
import hashlib
import json

VERSION = "7.64-evidence-1"
REVIEW_COUNTERS = (
    "hallucination_count", "character_error_count", "missing_s_events",
    "missing_a_events", "visual_mismatch_count",
)


def signature(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def text_signature(lines):
    return signature([" ".join(str(line).split()) for line in lines])


def reviewer_pass(segments, events, ask, make_prompt):
    """Never treat omitted counters or a partial review as zero observed errors."""
    from math import ceil

    script_hash = text_signature(row["text"] for row in segments)
    out = dict(status="NOT_CHECKED", version=VERSION, script_hash=script_hash, issues=[],
               chunks_checked=0, events_covered=0, event_count=len(events))
    if not segments or not events:
        return out
    out.update({key: 0 for key in REVIEW_COUNTERS})
    n = max(1, ceil((len(events) - 30) / 25) + 1)
    for index in range(n):
        begin = index * 25
        reply = ask(make_prompt(segments, events[begin:begin + 30], begin, len(events)))
        if (
            not isinstance(reply, dict)
            or not isinstance(reply.get("issues"), list)
            or any(type(reply.get(key)) is not int or reply[key] < 0 for key in REVIEW_COUNTERS)
        ):
            return out
        for key in REVIEW_COUNTERS:
            out[key] += reply[key]
        out["issues"].extend(reply["issues"])
        out["chunks_checked"] += 1
        out["events_covered"] = min(len(events), begin + 30)
    out["status"] = "CHECKED"
    return out


def bounded_repair(state, inspect, fix, rebuild, *, attempts=2):
    """Only count a repair if new evidence on rebuilt data independently verifies."""
    report = inspect(state)
    history = []
    for _ in range(max(0, min(3, attempts))):
        if report.get("status") == "PASS" or report.get("wait"):
            break
        before = signature(state)
        candidate = fix(state, report)
        if candidate is None or signature(candidate) == before:
            break
        state = rebuild(candidate, report)
        if signature(state) == before:
            break
        newer = inspect(state)
        history.append({"before": before, "after": signature(state),
                        "verified": newer.get("status") == "PASS"})
        report = newer
    return state, report, history


def strict_run(opts):
    return opts.get("review_profile") == "anime_youtube_full" or opts.get("qc_strict_block") is True


def require_current(report, basis):
    return bool(
        isinstance(report, dict)
        and report.get("version") == VERSION
        and report.get("basis") == signature(basis)
        and report.get("status") == "PASS"
    )


def receipt(report, basis):
    return dict(report, version=VERSION, basis=signature(basis))


def strict_issue_summary(reports):
    return " | ".join(
        f"[{b['code']}] {b['message']}"
        for report in reports if not report.get("passed")
        for b in report.get("blockers", [])
    )[:750]
