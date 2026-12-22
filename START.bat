@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title PitchMind AI Pro V7.0 - Server
if not exist ".venv\Scripts\python.exe" (
    call INSTALL.bat auto
    if errorlevel 1 exit /b 1
)
echo Dang khoi dong PitchMind V7.0. Nhan Ctrl+C tai cua so nay de dung.
".venv\Scripts\python.exe" launch.py
pause
