"""Managed Voicebox 0.7+ sidecar. Normal inference never uses a remote URL.
The separately launched preparation command is the only online download path.
"""
from pathlib import Path
import atexit
import os
import re
import socket
import subprocess
import threading
import time
import tempfile
import requests

ROOT = Path(__file__).resolve().parent / 'voicebox_local'
PORT = 17494
URL = f'http://127.0.0.1:{PORT}'
LOCK = threading.RLock()
INFER = threading.Lock()
_proc = None
_online = False


def executable():
    # Only accept binaries under the installed runtime directory.
    runtime = ROOT / 'runtime'
    hits = sorted(runtime.rglob('voicebox-server.exe')) if runtime.is_dir() else []
    return hits[0] if len(hits) == 1 else None


def environment(online=False):
    env = os.environ.copy()
    # Do not pass Studio API credentials or external Voicebox/LLM settings.
    for k in list(env):
        if any(x in k.upper() for x in ('API_KEY', 'API_TOKEN', 'HF_TOKEN', 'HUGGING_FACE_HUB_TOKEN', 'VOICEBOX_')):
            env.pop(k, None)
    env.update(VOICEBOX_DATA_DIR=str(ROOT / 'data'), VOICEBOX_MODELS_DIR=str(ROOT / 'models'),
               HF_HOME=str(ROOT / 'hf'), HF_HUB_CACHE=str(ROOT / 'models'),
               HF_HUB_OFFLINE='0' if online else '1', TRANSFORMERS_OFFLINE='0' if online else '1',
               HF_HUB_DISABLE_TELEMETRY='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1',
               DO_NOT_TRACK='1', VOICEBOX_ALLOWED_HOSTS='127.0.0.1,localhost')
    return env


def request(method, path, timeout=10, **kwargs):
    if not path.startswith('/') or path.startswith('//'):
        raise ValueError('Invalid Voicebox path')
    with requests.Session() as session:
        session.trust_env = False
        r = session.request(method, URL + path, timeout=timeout, allow_redirects=False, **kwargs)
        if not 200 <= r.status_code < 300:
            raise RuntimeError(f'Voicebox HTTP {r.status_code}: {r.text[:450]}')
        return r


def status():
    with LOCK:
        installed = executable() is not None
        running = _proc is not None and _proc.poll() is None and not _online
        return dict(installed=installed, running=running, offline=running,
                    detail=('Đang chạy backend riêng (offline).' if running else
                            'Đã có bộ chạy; tự khởi động khi chọn Voicebox.' if installed else
                            'Chạy setup_voicebox_offline.bat một lần để cài bộ chạy và tải model.'))


def stop():
    global _proc, _online
    with LOCK:
        if _proc is not None and _proc.poll() is None:
            _proc.terminate()
            try:
                _proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                _proc.kill()
                _proc.wait(timeout=8)
        _proc = None
        _online = False


atexit.register(stop)


def ensure_started(cancel=None, *, online=False):
    from config import check_cancelled
    global _proc, _online
    with LOCK:
        check_cancelled(cancel)
        if _proc is not None and _proc.poll() is None:
            if _online != online:
                raise RuntimeError('Đang chạy chế độ chuẩn bị model khác chế độ đọc. Hãy đóng tiến trình chuẩn bị.')
            try:
                request('GET', '/health', timeout=3)
                return
            except Exception:
                stop()
        exe = executable()
        if exe is None:
            raise RuntimeError('Voicebox chưa có bộ chạy riêng. Chạy setup_voicebox_offline.bat trước.')
        # Never attach to an unrelated server, including a desktop instance.
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1', PORT))
            except OSError as exc:
                raise RuntimeError(f'Cổng Voicebox nội bộ {PORT} đang bận. Đóng phiên chuẩn bị/Studio khác rồi thử lại.') from exc
        ROOT.mkdir(parents=True, exist_ok=True)
        (ROOT / 'data').mkdir(exist_ok=True)
        (ROOT / 'models').mkdir(exist_ok=True)
        log = ROOT / 'backend.log'
        with log.open('ab') as fh:
            _proc = subprocess.Popen([str(exe), '--host', '127.0.0.1', '--port', str(PORT),
                '--data-dir', str(ROOT / 'data'), '--parent-pid', str(os.getpid())],
                cwd=str(exe.parent), env=environment(online), stdin=subprocess.DEVNULL,
                stdout=fh, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        _online = online
        try:
            deadline = time.monotonic() + 100
            while time.monotonic() < deadline:
                check_cancelled(cancel)
                if _proc.poll() is not None:
                    raise RuntimeError('Voicebox không khởi động được. Xem voicebox_local/backend.log.')
                try:
                    request('GET', '/health', timeout=2)
                    # Verify the 0.7 API before allowing synthesis.
                    request('GET', '/v1/audio/voices', timeout=5)
                    return
                except (RuntimeError, requests.RequestException):
                    time.sleep(.5)
            raise RuntimeError('Voicebox khởi động quá hạn. Xem voicebox_local/backend.log.')
        except BaseException:
            stop()
            raise


def voices(cancel=None, *, online=False):
    ensure_started(cancel, online=online)
    raw = request('GET', '/v1/audio/voices').json()
    rows = raw.get('data',raw.get('voices',[])) if isinstance(raw,dict) else raw if isinstance(raw,list) else []
    def label(value):
        if isinstance(value,dict):return str(value.get("name") or value.get("id") or value.get("code") or "")
        if isinstance(value,list):return next((label(x) for x in value if label(x).lower() in ("vi","vi-vn","vi_vn")),label(value[0]) if value else "")
        return str(value or "")
    def language(value):
        s=label(value).strip().replace("_","-")
        return "vi" if s.lower() in ("vie","vietnamese","tiếng việt") else s
    return [dict(id=str(v['id']), name=label(v.get('name') or v.get('display_name')) or str(v['id']), language=language(v.get('language') or v.get('languages') or v.get('lang')),
                 engine=label(v.get('engine')), kind=label(v.get('kind')), source=label(v.get('source')))
            for v in rows if isinstance(v, dict) and v.get('id')]


def selected_voice(voice_id, language, cancel=None):
    available = voices(cancel)
    match = next((v for v in available if v['id'] == voice_id), None)
    if not match:
        raise ValueError('Chọn một giọng Voicebox cụ thể từ danh sách đã nạp. Không tự dùng giọng đầu tiên.')
    lang = str(language or '').lower().split('-')[0]
    profile_lang = match['language'].lower().split('-')[0]
    if not profile_lang or (lang and profile_lang != lang):
        raise ValueError(f"Giọng Voicebox hỗ trợ {match['language'] or 'ngôn ngữ chưa rõ'}, không khớp lời kể {lang}. Chọn đúng ngôn ngữ/giọng.")
    # Built-in voices can appear before weights are downloaded. Never send a
    # generation request for an engine with no locally cached model.
    rows = request('GET', '/models/status', timeout=30).json().get('models', [])
    engine = match['engine']
    if not engine or not any(isinstance(r, dict) and r.get('engine') == engine and r.get('downloaded') is True for r in rows):
        raise ValueError('Model của giọng Voicebox chưa có trong cache cục bộ. Chạy setup_voicebox_offline.bat để tải trước.')
    return match


def synthesize(text, voice_id, speed, out_wav, language, cancel=None):
    from config import check_cancelled
    from tts_omnivoice import _read_audio
    import numpy as np
    with INFER:
        check_cancelled(cancel)
        selected_voice(voice_id, language, cancel)
        # The official endpoint sends binary WAV, not a generation record or URL.
        # No /speak or /generate guesses, no cloud fallback, no auto-download.
        r = request('POST', '/v1/audio/speech', timeout=(5, 600), json={
            'model': 'tts-1', 'voice': voice_id, 'input': text,
            'response_format': 'wav', 'speed': float(speed)})
        check_cancelled(cancel)
        if not r.content.startswith((b'RIFF', b'RF64')):
            raise ValueError('Voicebox chưa trả WAV. Kiểm tra model đã tải và giọng đã chọn.')
        out_wav = Path(out_wav)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out_wav.parent) as temp:
            raw = Path(temp) / 'raw.wav'
            raw.write_bytes(r.content)
            candidate = Path(temp) / 'voice.wav'
            samples, duration = _read_audio(raw, candidate, cancel)
            if duration <= 0 or not np.isfinite(samples).all() or not np.any(np.abs(samples) > .0001):
                raise ValueError('Voicebox trả âm thanh rỗng hoặc chỉ có khoảng lặng.')
            check_cancelled(cancel)
            candidate.replace(out_wav)
        return samples, duration


def prepare():
    """Explicit online model preparation (separate process, never called by synthesis)."""
    print('Close Review Studio before preparing Voicebox. Internet is used only during this step.')
    ensure_started(online=True)
    try:
        raw = request('GET', '/models/status', timeout=30).json()
        models = [m for m in raw.get('models', []) if isinstance(m, dict) and m.get('engine') and m.get('model_name') and m.get('available', True)]
        for i, m in enumerate(models, 1):
            print(f"{i}. {m.get('display_name', m['model_name'])} | {m.get('size_mb','?')} MB | {'cached' if m.get('downloaded') else 'not cached'} | {m.get('licence','license unknown')}")
        choice = input('Model number to download (Enter to skip): ').strip()
        if choice:
            if not choice.isdigit() or not 1 <= int(choice) <= len(models):
                raise ValueError('Invalid model number.')
            m = models[int(choice)-1]
            if not m.get('downloaded'):
                request('POST', '/models/download', json={'model_name': m['model_name']}, timeout=60)
                print('Downloading. See voicebox_local/backend.log for progress.')
                deadline = time.monotonic() + 7200
                while time.monotonic() < deadline:
                    rows = request('GET', '/models/status', timeout=30).json().get('models', [])
                    result = next((x for x in rows if x.get('model_name') == m['model_name']), {})
                    if result.get('downloaded'):
                        print('Model cache ready.')
                        break
                    if result.get('status') == 'error':
                        raise RuntimeError('Model download failed. See backend.log.')
                    time.sleep(5)
                else:
                    raise TimeoutError('Model download not confirmed; run preparation again.')
        filename = input('Optional exported Voicebox profile ZIP path (Enter to skip): ').strip().strip('"')
        if filename:
            file = Path(filename)
            if not file.is_file() or file.suffix.lower() != '.zip' or file.stat().st_size > 100*1024*1024:
                raise ValueError('Choose a valid Voicebox profile ZIP, max 100 MB.')
            with file.open('rb') as f:
                request('POST', '/profiles/import', files={'file': (file.name, f, 'application/zip')}, timeout=120)
            print('Profile imported.')
        print('Voicebox preparation finished. Next launch uses offline mode. Test the selected voice in Studio.')
    finally:
        stop()


if __name__ == '__main__':
    prepare()
