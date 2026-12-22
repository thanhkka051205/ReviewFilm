@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set REVIEW_CPU_ONLY=1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto failed
"%PY%" -m unittest discover -s tests -p test_studio740.py -v
if errorlevel 1 goto failed
"%PY%" -c "import music740 as m; print('Sherpa ONNX:',m.ready()); from studio_models import catalog; print('Piper:',catalog()['piper'])"
if errorlevel 1 goto failed
"%PY%" tools\smoke740.py --piper
if errorlevel 1 goto failed
echo Da ghep thu 12 tap ngan. Phan viet loi dung du lieu gia lap.
pause
exit /b 0
:failed
echo Kiem tra that bai. Xem chi tiet loi o tren, kiem tra FFmpeg va Piper.
pause
exit /b 1
