@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" goto missing
".venv\Scripts\python.exe" check_workbench739.py
set "CHECK_RESULT=%ERRORLEVEL%"
goto finish
:missing
echo Chua co moi truong Studio. Chay setup_windows.bat truoc.
set "CHECK_RESULT=1"
:finish
echo.
pause
exit /b %CHECK_RESULT%
