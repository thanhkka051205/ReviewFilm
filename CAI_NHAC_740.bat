@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" call setup_windows.bat auto
if not exist ".venv\Scripts\python.exe" goto error
".venv\Scripts\python.exe" -c "import sys;sys.exit(0 if sys.version_info[:2]==(3,12) else 1)"
if errorlevel 1 goto online
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-index --find-links vendor\music740\win312 "sherpa-onnx==2.0.4"
if not errorlevel 1 goto test
:online
".venv\Scripts\python.exe" -m pip install --only-binary=:all: "sherpa-onnx==2.0.4"
if errorlevel 1 goto error
:test
if errorlevel 1 goto error
".venv\Scripts\python.exe" -c "import music740 as m; print(m.classify(m.engine(m.ROOT),m.np.zeros(64000,dtype='float32')))"
if errorlevel 1 goto error
echo Bo nhan dien nhac INT8 da san sang. Mo lai Studio.
if /i not "%~1"=="auto" pause
exit /b 0
:error
echo Chua cai duoc. Kiem tra Python 3.12 x64 va ket noi mang.
if /i not "%~1"=="auto" pause
exit /b 1
