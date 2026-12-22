@echo off
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
set GRADIO_ANALYTICS_ENABLED=False
set "PYTHON_DOTENV_DISABLED=1"
set "GEMINI_API_KEY="
set "GEMINI_API_KEYS="
set "OMNIVOICE_MODE=local"
if not exist ".venv\Scripts\python.exe" (
    echo Chay BAT_DAU_768.bat truoc.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -W error::SyntaxWarning -c "import py_compile,glob;[py_compile.compile(f,doraise=True) for p in ('*.py','tests/*.py') for f in glob.glob(p)]"
if errorlevel 1 exit /b 1
set "TESSDATA_PREFIX=%CD%\vendor\ocr742"
for %%T in (test_bundle768 test_speed772 test_local766 test_stage1_subtitle769 test_technical_sub771 test_gemini_sub770 test_cpu_render768 test_progress767 test_ass_cache767 test_studio765) do (
    ".venv\Scripts\python.exe" -m unittest discover -s tests -p %%T.py -v
    if errorlevel 1 goto end
)
:end
set "RESULT=%ERRORLEVEL%"
echo Exit code: %RESULT%
pause
exit /b %RESULT%
