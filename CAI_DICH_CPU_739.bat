@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
  if not errorlevel 1 goto studio_python
)
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 goto launcher_python
python -c "import sys" >nul 2>&1
if not errorlevel 1 goto system_python
echo Khong tim thay Python dang hoat dong. Cai Python 3.10-3.12 x64 va moi truong Studio truoc.
set "INSTALL_RESULT=1"
goto finish
:studio_python
".venv\Scripts\python.exe" setup_translation739.py %*
set "INSTALL_RESULT=%ERRORLEVEL%"
goto finish
:launcher_python
py -3 setup_translation739.py %*
set "INSTALL_RESULT=%ERRORLEVEL%"
goto finish
:system_python
python setup_translation739.py %*
set "INSTALL_RESULT=%ERRORLEVEL%"
:finish
echo.
if not "%INSTALL_RESULT%"=="0" echo Cai dat/kiem tra chua thanh cong. Doc loi o tren.
pause
exit /b %INSTALL_RESULT%
