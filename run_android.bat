@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "GRADIO_ANALYTICS_ENABLED=False"
if not exist ".venv\Scripts\python.exe" goto setup
if exist ".venv\studio4.ready" goto start
:setup
call setup_windows.bat auto
if errorlevel 1 exit /b 1
:start
".venv\Scripts\python.exe" -u app_ui.py --lan
if errorlevel 1 pause
