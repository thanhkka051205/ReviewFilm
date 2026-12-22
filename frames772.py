"""Frame results keyed by the full video, sampling request and local model."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import hashlib
from config import check_cancelled
from integration764 import signature
from subtitle732 import read_json, atomic_json


def stamp(path):
    s = Path(path).stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def identity(path, stop):
    before = stamp(path)
    h = hashlib.sha256()
    with Path(path).open('rb') as video:
        while chunk := video.read(2**20):
            check_cancelled(stop)
            h.update(chunk)
    if before != stamp(path):
        raise ValueError("Tệp phim vừa thay đổi. Chạy lại bước kiểm tra hình.")
    return before, h.hexdigest()


def read_proof(dest):
    doc = read_json(dest, None)
    if not isinstance(doc, dict):
        return None
    answer = doc.get('result')
    try:
        if doc.get('proof') == signature([dest.stem, answer]):
            return answer
    except (TypeError, ValueError):
        pass
    return None


def save_proof(dest, answer):
    try:
        atomic_json(dest, dict(result=answer, proof=signature([dest.stem, answer])))
    except OSError:
        pass  # The optional speed index can be rebuilt from the actual frames.


@contextmanager
def prefetch(path, times, stop):
    """One decoder with one frame of lookahead. Never queue a whole film."""
    from review765 import sample_frames
    if not times:
        yield None
        return
    images = sample_frames(path, times, stop)
    try:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="frame772") as pool:
            remaining = len(times)
            pending = pool.submit(next, images, None)
            def take():
                nonlocal pending, remaining
                check_cancelled(stop)
                image = pending.result()
                if image is None:
                    raise ValueError("Thiếu khung hình đối chiếu.")
                remaining -= 1
                if remaining:
                    pending = pool.submit(next, images, None)
                return image
            yield take
    finally:
        if hasattr(images, "close"):
            images.close()
