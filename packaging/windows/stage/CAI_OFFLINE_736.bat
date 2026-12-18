@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=0"
set "TRANSFORMERS_OFFLINE=0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
set "MODEL=qwen2.5vl:3b"
if /i "%~1"=="7b" set "MODEL=qwen2.5vl:7b"
"%PY%" -u setup_offline736.py "%MODEL%"
set "RESULT=%ERRORLEVEL%"
if /i not "%~1"=="auto" pause
exit /b %RESULT%
:missing
echo Run setup_windows.bat first.
if /i not "%~1"=="auto" pause
exit /b 1
