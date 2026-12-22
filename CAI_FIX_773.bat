@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "ROOT=D:\auto_movie_review"
if not "%~1"=="" set "ROOT=%~1"
if not exist "%ROOT%\.venv\Scripts\python.exe" goto notfound
"%ROOT%\.venv\Scripts\python.exe" "%~dp0install_fix773.py" "%ROOT%"
if errorlevel 1 goto fail
call "%ROOT%\CHAY_RX6550M.bat"
exit /b %errorlevel%
:notfound
echo Khong thay .venv tai "%ROOT%". Keo thu muc Studio vao CAI_FIX_773.bat hoac dung ban Full.
:fail
pause
exit /b 1
