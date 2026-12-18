@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
set "MODEL=qwen2.5vl:3b"
if /i "%~1"=="7b" set "MODEL=qwen2.5vl:7b"
set "ASR=large-v3-turbo"
if /i "%~2"=="medium" set "ASR=medium"
if /i "%~2"=="large-v3" set "ASR=large-v3"
"%PY%" -u setup_offline736.py check "%MODEL%" "%ASR%"
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
:missing
echo Run setup_windows.bat first.
pause
exit /b 1
