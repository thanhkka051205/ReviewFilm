@echo off
set "PYTHONUTF8=1"
setlocal
cd /d "%~dp0"
set GRADIO_ANALYTICS_ENABLED=False
set "PYTHON_DOTENV_DISABLED=1"
set "GEMINI_API_KEY="
set "GEMINI_API_KEYS="
set "OMNIVOICE_MODE=local"
if not exist ".venv\Scripts\python.exe" (
    echo Chay BAT_DAU_766.bat truoc.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -W error::SyntaxWarning -c "import py_compile,glob;[py_compile.compile(f,doraise=True) for p in ('*.py','tests/*.py') for f in glob.glob(p)]"
if errorlevel 1 exit /b 1
set "TESSDATA_PREFIX=%CD%\vendor\ocr742"
".venv\Scripts\python.exe" -m unittest discover -s tests -p test_local766.py -v
if errorlevel 1 goto end
".venv\Scripts\python.exe" -m unittest discover -s tests -p test_studio765.py -v
:end
set "RESULT=%ERRORLEVEL%"
echo Exit code: %RESULT%
pause
exit /b %RESULT%
