"""Small Windows launcher. The production Python/FFmpeg runtime stays beside it."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys


def main():
    if os.name!='nt':
        raise SystemExit('Windows launcher must be built/run on Windows.')
    root=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[2]
    bat=root/'CHAY_STUDIO.bat'
    if not bat.is_file():
        ctypes.windll.user32.MessageBoxW(None,'Khong tim thay CHAY_STUDIO.bat. Giu EXE cung thu muc tool.','Review Studio',0x10)
        return
    # Keep a visible console for installation, errors and the server URL.
    subprocess.Popen([os.environ.get('COMSPEC',r'C:\Windows\System32\cmd.exe'),'/d','/c','CHAY_STUDIO.bat'],cwd=str(root),creationflags=subprocess.CREATE_NEW_CONSOLE)

if __name__=='__main__':main()
