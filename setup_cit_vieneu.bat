@echo off
set "PYTHONUTF8=1"
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Chay setup_windows.bat truoc.
    pause
    exit /b 1
)
echo Cai dat VieNeu-TTS v3 Turbo (48kHz ONNX CPU / PyTorch CUDA) vao .venv...
".venv\Scripts\python.exe" -m pip install --upgrade vieneu
if errorlevel 1 (
    echo Khong cai duoc vieneu. Ban van co the mo app CIT Voice Studio (http://127.0.0.1:8001) de dung truc tiep!
    pause
    exit /b 1
)
echo Da cai xong VieNeu-TTS v3 Turbo! Chay run_ui.bat va chon "VieNeu-TTS v3 Turbo" hoac "CIT Voice Studio".
pause
