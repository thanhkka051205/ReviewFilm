@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo Khong tim thay .venv. Giai nen ba file vao thu muc Review Studio 7.19.
    echo Neu chua cai dat, chay setup_windows.bat truoc.
    pause
    exit /b 2
)
".venv\Scripts\python.exe" -B "%~dp0kiem_tra_719.py" %*
set "RESULT=%ERRORLEVEL%"
echo Exit code: %RESULT%
pause
exit /b %RESULT%
