@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
echo Close all Review Studio windows before proceeding. Internet is needed for initial download.
pause
powershell.exe -NoProfile -File "%~dp0setup_voicebox_offline.ps1"
set "RC=%ERRORLEVEL%"
echo Exit code: %RC%
pause
exit /b %RC%
