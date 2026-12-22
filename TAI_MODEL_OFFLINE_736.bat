@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=0"
set "TRANSFORMERS_OFFLINE=0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
set "MODEL=large-v3-turbo"
if /i "%~1"=="medium" set "MODEL=medium"
if /i "%~1"=="large-v3" set "MODEL=large-v3"
"%PY%" -u setup_offline736.py whisper "%MODEL%"
if errorlevel 1 goto failed
"%PY%" -u setup_offline736.py voice
if errorlevel 1 goto failed
echo Local Whisper and VieNeu Turbo have been checked.
pause
exit /b 0
:missing
echo Run setup_windows.bat first.
:failed
echo Model preparation failed. Check the detailed log above.
pause
exit /b 1
