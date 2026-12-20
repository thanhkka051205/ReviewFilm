@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set REVIEW_CPU_ONLY=1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto error
"%PY%" setup743.py
if errorlevel 1 goto error
"%PY%" tools\check742.py
if errorlevel 1 goto error
"%PY%" -m unittest discover -s tests -p "test_batch74*.py" -v
if errorlevel 1 goto error
"%PY%" tools\smoke744.py
if errorlevel 1 goto error
echo OK. Shotcraft + 12 video tao mau, giong Piper. Khong goi AI viet bai.
pause
exit /b 0
:error
echo Kiem tra lai theo log ben tren. Can cai Piper va FFmpeg de dung thu.
pause
exit /b 1
