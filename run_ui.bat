@echo off
cd /d "%~dp0"
set GRADIO_ANALYTICS_ENABLED=False
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
    call setup_windows.bat
    if errorlevel 1 exit /b 1
)
if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)
python app_ui.py
pause
