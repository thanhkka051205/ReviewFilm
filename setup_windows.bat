@echo off
setlocal
cd /d "%~dp0"
where ffmpeg >nul 2>nul
if errorlevel 1 goto media
where ffprobe >nul 2>nul
if errorlevel 1 goto media
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
)
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
if not exist ".env" copy ".env.example" ".env" >nul
".venv\Scripts\python.exe" -c "import app_ui; print('Studio OK')"
if errorlevel 1 goto failed
echo Hoan tat. Mo run_ui.bat hoac run_android.bat.
pause
exit /b 0
:media
echo Can cai ffmpeg va ffprobe trong PATH. Cai FFmpeg, mo lai cua so roi chay lai setup_windows.bat.
pause
exit /b 1
:failed
echo Cai dat that bai. Kiem tra Python 3.10+ va loi pip o tren.
pause
exit /b 1
