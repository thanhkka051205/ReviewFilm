"""Start the local dashboard and open it only after it responds."""

import socket
import sys
import threading
import time
import webbrowser
from urllib.request import urlopen

import uvicorn

from backend.config import CACHE_DIR, CONFIG

STOP = CACHE_DIR / "stop.request"


def monitor_stop(server):
    while not server.should_exit:
        if STOP.is_file():
            STOP.unlink(missing_ok=True)
            server.should_exit = True
            return
        time.sleep(0.5)


def open_when_ready(url):
    for _ in range(40):
        try:
            with urlopen(url + "/api/health", timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except OSError:
            time.sleep(0.5)


if __name__ == "__main__":
    if "--stop" in sys.argv:
        STOP.touch()
        print("Da gui yeu cau dung ung dung trong thu muc nay.")
        raise SystemExit(0)
    host = CONFIG.host if CONFIG.lan_mode else "127.0.0.1"
    address = "127.0.0.1" if host in ("0.0.0.0", "localhost") else host
    url = f"http://{address}:{CONFIG.port}"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, CONFIG.port))
        except OSError:
            raise SystemExit(
                f"Khong the mo {url}. Kiem tra tien trinh dang chay hoac doi PITCHMIND_PORT trong .env."
            )
    threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    STOP.unlink(missing_ok=True)
    server = uvicorn.Server(uvicorn.Config("backend.app:app", host=host, port=CONFIG.port))
    threading.Thread(target=monitor_stop, args=(server,), daemon=True).start()
    server.run()
