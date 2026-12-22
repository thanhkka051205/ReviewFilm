@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Auto Review Studio v7.45
echo ============================================
echo   AUTO REVIEW STUDIO v7.45
echo   Auto Toan Tap + VieNeu Clone + Auto Setup
echo ============================================
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" studio_server.py
) else (
    python studio_server.py
)
pause
