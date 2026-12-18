"""Bounded, evidence-aware vision scheduling. No fabricated visual evidence.
The budget is for new model calls, not a guaranteed total runtime. Full mode
preserves the old exhaustive one-frame-per-window workflow.
"""
from __future__ import annotations
from dataclasses import dataclass
import math

MODES = ('auto', 'full', 'dialogue')
BUDGET_SEC = 90.0
REQUEST_SEC = 22.0
MAX_IMAGES = 24


def mode(value):
    return value if value in MODES else 'auto'


def timed_dialogue(transcript):
    out = []
    for row in transcript or []:
        if not isinstance(row, dict) or not str(row.get('text') or '').strip():
            continue
        try:
            a,b = float(row['start']),float(row['end'])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(a) and math.isfinite(b) and 0 <= a < b:
            out.append((a,b))
    return sorted(out)


def has_dialogue(clip, rows):
    return any(a < clip.end and b > clip.start for a,b in rows)


def spread(items, limit=MAX_IMAGES):
    """Deterministic farthest-in-time order, with first and last first."""
    remaining = list(items)
    if not remaining:
        return []
    picked = [remaining.pop(0)]
    if remaining:
        picked.append(remaining.pop(-1))
    while remaining and len(picked)<limit:
        # Clip centres, not index numbers, decide the distribution.
        pos = max(range(len(remaining)), key=lambda i: min(abs((remaining[i].start+remaining[i].end)-(x.start+x.end)) for x in picked))
        picked.append(remaining.pop(pos))
    return picked[:limit]


def plan(clips, transcript, policy='auto'):
    rows = timed_dialogue(transcript)
    ordered = sorted(clips, key=lambda c: (c.start,c.index))
    silent = [c for c in ordered if not has_dialogue(c,rows)]
    if mode(policy) == 'full' or not rows:
        return ordered, silent
    if mode(policy) == 'dialogue':
        return [], silent
    # Prefer first/last, then silent regions distributed over the whole film.
    edges = ordered[:1] + ordered[-1:] if ordered else []
    seen = set(); out=[]
    for c in edges + spread(silent) + spread(ordered):
        if c.index not in seen:
            out.append(c); seen.add(c.index)
    return out[:MAX_IMAGES], silent


def valid_time(clip, shot_times=None):
    times=[]
    for t in shot_times or []:
        try: t=float(t)
        except (ValueError,TypeError): continue
        if math.isfinite(t) and clip.start <= t < clip.end: times.append(t)
    times.sort()
    return times[len(times)//2] if times else (clip.start+clip.end)/2


def report(clips, selected, out, transcript, elapsed, policy, stop_reason):
    rows=timed_dialogue(transcript)
    good={c.index for c in clips if isinstance(out.get(c.index),str) and out[c.index].strip() and not out[c.index].startswith('[NO_VISUAL]')}
    missing=[c.index for c in clips if c.index not in good]
    gaps=[c.index for c in clips if c.index not in good and not has_dialogue(c,rows)]
    return {'version':737,'mode':mode(policy),'source_windows':len(clips),'selected_windows':len(selected),
            'visual_observations':len(good),'dialogue_windows':sum(has_dialogue(c,rows) for c in clips),
            'missing_visual':missing,'missing_both':gaps,'elapsed_seconds':round(elapsed,3),
            'stop_reason':stop_reason,'complete_visual_sampling':not missing,
            'note':'Visual observations are sampled evidence; no semantic accuracy certification. Missing windows are not inferred.'}
