@echo off
cd /d "%~dp0"
if not exist ".venv_vse\Scripts\python.exe" (echo Install VSE Offline first. & pause & exit /b 1)
".venv_vse\Scripts\python.exe" -u check_ocr737.py
if errorlevel 1 (echo OCR smoke test failed. Keep this log. & pause & exit /b 1)
pause
