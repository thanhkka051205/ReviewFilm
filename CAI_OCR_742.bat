@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist ".venv\studio7.ready" call setup_windows.bat auto
if not exist ".venv\studio7.ready" goto failed
"%PY%" -c "import screen742,sys;sys.exit(0 if screen742.installed() else 1)"
if not errorlevel 1 goto check
"%PY%" -c "import sys,platform;sys.exit(0 if sys.version_info[:2]==(3,12) and platform.machine().lower() in ('amd64','x86_64') else 1)"
if errorlevel 1 goto web
echo Dang cai OCR 7.42 tu goi cuc bo, khong thay Paddle.
"%PY%" -m pip install --no-index --no-deps --disable-pip-version-check "vendor\ocr742\win\tesserocr-2.13.0-cp312-cp312-win_amd64.whl"
if errorlevel 1 goto failed
goto check
:web
echo Phien ban Python khac 3.12 x64. Can mang de tim wheel tuong thich.
"%PY%" -m pip install --only-binary=:all: --no-deps tesserocr==2.13.0
if errorlevel 1 goto failed
:check
"%PY%" tools\check742.py
if errorlevel 1 goto failed
echo 742 >".venv\ocr742.ready"
echo OK. Mo run_ui.bat, chon Chu tren hinh va bo doc Tu dong.
if /i not "%~1"=="auto" pause
exit /b 0
:failed
echo OCR chua san sang. Xem loi tren. Co the dung Paddle truc tiep, Whisper hoac nhap SRT.
if /i not "%~1"=="auto" pause
exit /b 1
