"""Start the same local API in an embedded Windows WebView2 window."""
import os
from pathlib import Path
import sys
import threading
import time
import socket

def main():
    from cpu738 import setup
    setup()
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
                      PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True")
    import uvicorn
    import webview
    import studio_server as host
    import asr773
    from batch741 import LIVE
    print("Auto Review Studio 7.74 R9.1 · Desktop",Path(__file__).resolve().parent,flush=True)
    asr773.choose_device()
    if os.environ.get("REVIEW_ASR_PROBE","1")=="1":
        asr773.probe()
    else:
        asr773.log(asr773.status())
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        # Keep the WebView origin stable so the last selected batch reopens.
        try:
            port=int(os.environ.get("REVIEW_DESKTOP_PORT","7860"))
            sock.bind(("127.0.0.1",port))
        except (ValueError,OverflowError,OSError):
            sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        url=f"http://127.0.0.1:{port}"
        server=uvicorn.Server(uvicorn.Config(host.app,host="127.0.0.1",port=port,
                                             log_level="warning",access_log=False))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:break
                if not thread.is_alive():raise RuntimeError("Không khởi động được máy chủ Studio.")
                time.sleep(.05)
            if not server.started:raise TimeoutError("Studio chưa sẵn sàng.")
            webview.settings["ALLOW_DOWNLOADS"]=True
            window=webview.create_window("Auto Review Studio 7.74 R9.1",url,width=1350,height=860,min_size=(840,560))
            def closing():
                if LIVE or host.locked:
                    return window.create_confirmation_dialog("Đang xử lý","Đóng ứng dụng sẽ ngắt tác vụ đang chạy. Vẫn đóng?")
                return True
            window.events.closing+=closing
            webview.start(gui="edgechromium",private_mode=False,
                          storage_path=str(Path(os.getenv("LOCALAPPDATA",str(Path.home())))/"ReviewStudio773"/"WebView"))
        finally:
            for batch,stop in list(LIVE.values()):
                stop.set()
            server.should_exit=True
            thread.join(timeout=5)
            for _ in range(100):
                if not LIVE:break
                time.sleep(.1)

if __name__=="__main__":
    main()
