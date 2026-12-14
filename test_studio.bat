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
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import importlib.util,sys;sys.exit(0 if importlib.util.find_spec('omnivoice') else 1)"
if errorlevel 1 goto done
".venv\Scripts\python.exe" -m unittest discover -s tests -p check_clone_math.py -v
if errorlevel 1 goto failed
:done
echo Test OK
pause
exit /b 0
:failed
echo Test failed. See messages above.
pause
exit /b 1
