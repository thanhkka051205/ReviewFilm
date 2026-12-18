@echo off
cd /d "%~dp0"
py -3 "%~dp0setup_subtitles732.py"
if errorlevel 1 (echo Installation failed. Check Python 3.12 x64 and Git. & pause & exit /b 1)
echo Done. Open Studio and select Offline subtitles.
pause
