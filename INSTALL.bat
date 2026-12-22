@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title PitchMind AI Pro V7.0 - Cai dat
if exist ".venv\Scripts\python.exe" goto deps
python -c "import sys; sys.exit(sys.version_info[:2] < (3,10))" >nul 2>&1
if errorlevel 1 (
    echo Can Python 3.10 tro len. Hay bat Add Python to PATH.
    goto fail
)
python -m venv .venv || goto fail
:deps
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -r requirements.txt || goto fail
if not exist ".env" copy ".env.example" ".env" >nul
"%PY%" -c "from backend.app import app; from backend.database.db import init_db; init_db(); print(app.title)" || goto fail
"%PY%" -m playwright install chromium
if errorlevel 1 echo Chromium chua cai duoc. CSV, ESPN va API van chay. Chay REPAIR.bat de thu lai quet web.
echo Da cai xong. Chay START.bat de mo ung dung.
if /i not "%~1"=="auto" pause
exit /b 0
:fail
echo Cai dat that bai. Kiem tra thong bao loi ben tren.
pause
exit /b 1
