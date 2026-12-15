@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "GRADIO_ANALYTICS_ENABLED=False"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto install
where py >nul 2>nul
if errorlevel 1 goto basic
py -3.12 -m venv .venv >nul 2>nul
if exist "%PY%" goto install
py -3.11 -m venv .venv >nul 2>nul
if exist "%PY%" goto install
py -3 -m venv .venv
if exist "%PY%" goto install
:basic
python -m venv .venv
if not exist "%PY%" goto failed
:install
"%PY%" -c "import sys; assert sys.version_info >= (3,10) and sys.maxsize>2**32"
if errorlevel 1 goto failed
echo Installing Review Studio 7.25. Keep this window open...
"%PY%" -m pip install --disable-pip-version-check --upgrade pip
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
"%PY%" -m pip install --no-deps --force-reinstall vendor\vieneu-3.3.0-py3-none-any.whl
if errorlevel 1 goto failed
if not exist ".env" copy ".env.example" ".env" >nul
"%PY%" -c "import config,shutil,sys;sys.exit(0 if shutil.which('ffmpeg') and shutil.which('ffprobe') else 1)"
if not errorlevel 1 goto check
echo Installing FFmpeg inside Review Studio...
"%PY%" -m pip install --only-binary=:all: ffmpeg-binaries==1.1.0
if errorlevel 1 goto media
:check
"%PY%" -c "import config,subprocess;[subprocess.run([p,'-version'],check=True,stdout=subprocess.DEVNULL,timeout=20) for p in ('ffmpeg','ffprobe')]"
if errorlevel 1 goto media
"%PY%" -c "import studio_server,edge_tts,soundfile,cv2,vieneu,onnxruntime,rapidfuzz;print('Review Studio 7.25 OK')"
if errorlevel 1 goto failed
echo 7 > ".venv\studio7.ready"
echo Ready. Use run_ui.bat or run_android.bat.
if /i not "%~1"=="auto" pause
exit /b 0
:media
echo FFmpeg or ffprobe is missing. Install FFmpeg in PATH and retry.
pause
exit /b 1
:failed
echo Kiem tra Python 64-bit, mang va loi pip. Neu thieu goi, thu Python 3.12 x64.
pause
exit /b 1
