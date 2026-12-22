@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PY=.venv_vibevoice\Scripts\python.exe"
set "READY=.venv_vibevoice\studio_vibevoice.ready"
echo Install or update official VibeVoice library in its own environment.
if exist "%PY%" goto install
where py >nul 2>&1
if errorlevel 1 goto failed
py -3.12 -m venv .venv_vibevoice
if not exist "%PY%" goto failed
:install
where git >nul 2>&1
if errorlevel 1 goto failed
if exist "%READY%" del "%READY%"
"%PY%" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 goto failed
"%PY%" -m pip install --disable-pip-version-check --upgrade "vibevoice[streamingtts] @ git+https://github.com/microsoft/VibeVoice.git"
if errorlevel 1 goto failed
"%PY%" -m pip check
if errorlevel 1 goto failed
"%PY%" -c "from importlib.metadata import version; import vibevoice,torch; print(version('vibevoice'),torch.__version__)"
if errorlevel 1 goto failed
echo 7.27>"%READY%"
echo Library installed. A compatible local TTS API server and model are still required on port 8000.
if /i not "%~1"=="auto" pause
exit /b 0
:failed
echo Setup failed. Requires Python 3.12 x64 and Git. Main Studio environment unchanged.
if /i not "%~1"=="auto" pause
exit /b 1
