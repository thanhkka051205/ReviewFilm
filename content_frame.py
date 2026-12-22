"""Conservative removal of stable source mattes, not zoom/reframing.

The rectangle is in original decoded pixels, and must be shared by vision,
scene scanning and rendering. A source without a consistent matte stays intact.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from config import check_cancelled, RenderCancelledError

VERSION = 1


def _runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return list(zip(edges[::2], edges[1::2]))


def infer_content_rect(frames):
    """Return an even, conservative crop, or None. Ignore isolated text in a matte.

    Use many independently sampled frames, not a single dark scene. Each side
    to be removed must remain overwhelmingly dark across the sample. A bright
    full-frame shot or inconsistent geometry vetoes the crop.
    """
    if len(frames) < 8:
        return None
    h, w = frames[0].shape[:2]
    if min(h, w) < 80 or any(f.shape[:2] != (h, w) for f in frames):
        return None
    masks = [(f.max(axis=2) if f.ndim == 3 else f) > 25 for f in frames]
    # A row/column filled by picture rather than sparse title/subtitle glyphs.
    rows = np.asarray([m.mean(axis=1) for m in masks])
    cols = np.asarray([m.mean(axis=0) for m in masks])
    def span(a, length):
        runs = _runs(np.quantile(a, .70, axis=0) > .28)
        if not runs:
            return (0, length)
        lo, hi = max(runs, key=lambda r:r[1]-r[0])
        # Do not remove very small, uncertain borders. Preserve full image there.
        return (int(lo) if lo >= .035*length else 0,
                int(hi) if length-hi >= .035*length else length)
    y0,y1 = span(rows,h); x0,x1 = span(cols,w)
    if (x0,y0,x1,y1) == (0,0,w,h) or y1-y0 < .26*h or x1-x0 < .26*w:
        return None
    # At least one substantial matte, not an incidental dark corner.
    if (x1-x0)*(y1-y0) > .93*w*h:
        return None
    inner = [m[y0:y1,x0:x1].mean() for m in masks]
    if np.median(inner) < .20:
        return None
    # Outside activity must be sparse and never a substantial live picture.
    # Allow static text on the matte, but veto variable-aspect or active edges.
    outside = []
    if y0: outside.append([m[:y0,:] for m in masks])
    if y1<h: outside.append([m[y1:,:] for m in masks])
    if x0: outside.append([m[y0:y1,:x0] for m in masks])
    if x1<w: outside.append([m[y0:y1,x1:] for m in masks])
    for side in outside:
        if max(float(m.mean()) for m in side) > .095:
            return None
        # A narrow but continuously bright stripe is not a black border.
        # Text may form narrow, disconnected strokes; preserve uncertain cases.
        if np.quantile([float(m.mean()) for m in side], .8) > .06:
            return None
    # Snap outward to even source coordinates so no content is cut accidentally.
    x0=(x0//2)*2; y0=(y0//2)*2
    x1=min(w,((x1+1)//2)*2); y1=min(h,((y1+1)//2)*2)
    return (int((x1-x0)//2*2),int((y1-y0)//2*2),int(x0),int(y0))


def probe_content_rect(path, cancel_event=None):
    check_cancelled(cancel_event)
    import cv2
    cap = cv2.VideoCapture(str(path))
    frames=[]
    try:
        if not cap.isOpened():
            return None
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if count < 8:
            return None
        # Native resolution (or evenly reduced resolution for large sources),
        # to preserve exact boundary positions on common 576x1024 inputs.
        original_size = None
        for pos in np.linspace(.025,.975,24):
            check_cancelled(cancel_event)
            cap.set(cv2.CAP_PROP_POS_FRAMES,min(count-1,round(pos*count)))
            ok, f = cap.read()
            if ok and f is not None:
                h,w = f.shape[:2]
                if original_size is None:
                    original_size=(w,h)
                elif original_size != (w,h):
                    return None
                if max(w,h)>1280:
                    scale=1280/max(w,h)
                    f=cv2.resize(f,(round(w*scale),round(h*scale)),interpolation=cv2.INTER_AREA)
                frames.append(f)
        rect=infer_content_rect(frames)
        if not rect:
            return None
        rw,rh,x,y=rect
        w,h=original_size; sh,sw=frames[0].shape[:2]
        if (w,h)==(sw,sh):
            return rect
        import math
        x0=max(0,math.floor(x*w/sw/2)*2); y0=max(0,math.floor(y*h/sh/2)*2)
        x1=min(w//2*2,math.ceil((x+rw)*w/sw/2)*2); y1=min(h//2*2,math.ceil((y+rh)*h/sh/2)*2)
        return (x1-x0,y1-y0,x0,y0)
    finally:
        cap.release()


def resolve_content_rect(cfg, cancel_event=None):
    """Persist a source-specific crop. Old render cache is invalidated by geometry."""
    check_cancelled(cancel_event)
    source=Path(cfg.input_video)
    st=source.stat()
    stamp=[VERSION,str(source.resolve()),st.st_size,st.st_mtime_ns]
    path=cfg.output_dir/'content_frame723.json'
    try:
        saved=json.loads(path.read_text(encoding='utf-8'))
        if saved.get('source')==stamp:
            rect=saved.get('rect')
            cfg.video.content_rect=tuple(rect) if rect else None
            return cfg.video.content_rect
    except (OSError, ValueError, TypeError):
        pass
    try:
        rect=probe_content_rect(source,cancel_event)
    except RenderCancelledError:
        raise
    except Exception:
        # Unsupported/unreadable files go through normal media validation later.
        rect=None
    cfg.video.content_rect=rect
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'source':stamp,'rect':rect}),encoding='utf-8')
    if rect:
        from studio_log import log_event
        log_event('Khung phim',f'Tách viền đen ổn định: {rect[0]}x{rect[1]} tai x={rect[2]}, y={rect[3]}; giữ tỷ lệ phim.')
    return rect
