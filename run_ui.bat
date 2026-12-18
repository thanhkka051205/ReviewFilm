@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "GRADIO_ANALYTICS_ENABLED=False"
if not exist ".venv\Scripts\python.exe" goto setup
if exist ".venv\studio7.ready" goto start
:setup
call setup_windows.bat auto
if errorlevel 1 exit /b 1
:start
if not exist ".venv\ocr742.ready" call CAI_OCR_742.bat auto
".venv\Scripts\python.exe" -u app_ui.py
if errorlevel 1 pause
