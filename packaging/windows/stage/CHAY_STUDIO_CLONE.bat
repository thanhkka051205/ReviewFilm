@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "GRADIO_ANALYTICS_ENABLED=False"
set "PYTHONPATH="
if not exist ".venv_omnivoice\studio_clone.ready" goto setup
if not exist ".venv_omnivoice\Scripts\python.exe" goto setup
if exist ".venv_omnivoice\device.txt" (
  findstr /i /x "cpu" ".venv_omnivoice\device.txt" >nul && set "OMNIVOICE_DEVICE=cpu"
)
".venv_omnivoice\Scripts\python.exe" -u app_ui.py
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
:setup
echo Chay setup_clone_cpu.bat hoac setup_clone.bat truoc.
pause
exit /b 1
