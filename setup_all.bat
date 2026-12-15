@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "GRADIO_ANALYTICS_ENABLED=False"

echo ============================================================
echo   Auto Review Studio 7.23 - Cai dat & Cap nhat Toan Bo Du Lieu
echo ============================================================
echo.

echo [1/4] Cai dat moi truong Python, FFmpeg va thu vien nen tang...
call setup_windows.bat auto
if errorlevel 1 (
    echo [LOI] Khong hoan tat duoc setup_windows.bat.
    pause
    exit /b 1
)

set "PY=.venv\Scripts\python.exe"

echo.
echo [2/4] Cap nhat cac thu vien AI, Whisper, Edge TTS, Piper len ban moi nhat...
"%PY%" -m pip install --disable-pip-version-check --upgrade -r requirements.txt
if errorlevel 1 exit /b 1

echo.
echo [3/4] Cai dat / Cap nhat VieNeu-TTS v3 Turbo (48kHz Offline)...
"%PY%" -m pip install --disable-pip-version-check --no-deps --force-reinstall vendor\vieneu-3.3.0-py3-none-any.whl
if errorlevel 1 exit /b 1

echo.
echo [4/4] Tai san model giong Viet Piper VAIS va kiem tra OmniVoice...
"%PY%" -c "from studio_models import piper_install; print(piper_install().get('message', 'Piper OK'))"
if errorlevel 1 exit /b 1
echo OmniVoice la tuy chon: chay setup_clone_cpu.bat / setup_clone.bat de cai moi truong rieng.

echo.
echo ============================================================
echo   HOAN TAT! Chay run_ui.bat de mo Review Studio 7.23.
echo ============================================================
if /i not "%~1"=="auto" pause
exit /b 0
