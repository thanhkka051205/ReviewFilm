"""Local estimates for the active stage; no promised completion time."""

def phase_eta(rows, stage, elapsed, phase):
    """Heuristic current-stage estimate only; report uncertainty when no useful data."""
    import math
    import statistics
    if (not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed)
            or elapsed < 3 or phase == 'WAIT'):
        return None
    usable = [r for r in rows if not r.get('shared')]
    if not usable or any(r.get('status') == 'error' for r in usable):
        return None
    weights = []
    for r in usable:
        sec = r.get('seconds')
        if not isinstance(sec, (int, float)) or not math.isfinite(sec) or sec <= 0:
            return None
        # Bound the influence of movies much longer than the other episodes.
        weights.append(float(sec))
    typical = statistics.median(weights)
    total = done = 0.0
    live_observed = False
    for r, w in zip(usable, weights):
        weight = max(0.25, min(4.0, w / typical))
        state = r.get('status')
        if state == 'done' and r.get('done') == stage:
            step = (r.get('steps') or {}).get('raw' if phase == 'raw' else str(stage)) or {}
            if step.get('cache') is True:
                continue
            progress = 1.0
            live_observed = True
        elif state == 'running':
            pct = r.get('percent')
            progress = max(0.0, min(.97, pct / 100)) if isinstance(pct, (int, float)) and math.isfinite(pct) else 0.0
            live_observed |= progress >= .15
        else:
            progress = 0.0
        total += weight
        done += weight * progress
    if not live_observed or done <= 0 or total <= done:
        return None
    return round(elapsed * (total - done) / done)
