@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
where py >nul 2>nul
if errorlevel 1 (
  python -m venv .build_venv
) else (
  py -3 -m venv .build_venv
)
if errorlevel 1 goto fail
".build_venv\Scripts\python.exe" -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail
".build_venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm --onefile --windowed --name ReviewStudio --distpath "%CD%" --workpath "%CD%\.build_venv\work" --specpath "%CD%\.build_venv" packaging\windows\desktop_launcher.py
if errorlevel 1 goto fail
".build_venv\Scripts\python.exe" packaging\windows\stage_release.py
if errorlevel 1 goto fail
set "ISCC="
where ISCC.exe >nul 2>nul && set "ISCC=ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo ReviewStudio.exe ready. Install Inno Setup 6 and compile packaging\windows\ReviewStudio.iss for installer EXE.
  pause
  exit /b 0
)
"%ISCC%" packaging\windows\ReviewStudio.iss
if errorlevel 1 goto fail
echo Installer: packaging\windows\output\ReviewStudio_7_36_Setup.exe
pause
exit /b 0
:fail
echo Build failed. Check messages above.
pause
exit /b 1
