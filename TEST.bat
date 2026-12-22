@echo off
setlocal
set "PITCHMIND_PUBLIC_ONLY=1"
cd /d "%~dp0"
".venv\Scripts\python.exe" -m unittest discover -s tests -v
pause
