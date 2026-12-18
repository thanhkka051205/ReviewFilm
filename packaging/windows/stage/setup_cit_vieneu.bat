@echo off
setlocal
cd /d "%~dp0"
call setup_windows.bat auto
if errorlevel 1 exit /b 1
echo VieNeu Turbo and Nano are ready. Models download on first use.
if /i not "%~1"=="auto" pause
