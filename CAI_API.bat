@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    call INSTALL.bat auto
    if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -X utf8 setup_keys.py
pause
