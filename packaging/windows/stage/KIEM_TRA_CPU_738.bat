@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
 echo Chay setup_windows.bat truoc.
 exit /b 1
)
".venv\Scripts\python.exe" -u check_cpu738.py %*
set "RESULT=%ERRORLEVEL%"
echo Exit code: %RESULT%
pause
exit /b %RESULT%
