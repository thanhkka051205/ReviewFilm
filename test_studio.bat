@echo off
set "PYTHONUTF8=1"
setlocal
cd /d "%~dp0"
set GRADIO_ANALYTICS_ENABLED=False
set "PYTHON_DOTENV_DISABLED=1"
set "OMNIVOICE_MODE=local"
if not exist ".venv\Scripts\python.exe" (
    echo Chay setup_windows.bat truoc.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -W error::SyntaxWarning -c "import py_compile,glob;[py_compile.compile(f,doraise=True) for p in ('*.py','tests/*.py') for f in glob.glob(p)]"
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m unittest discover -s tests -v
pause
