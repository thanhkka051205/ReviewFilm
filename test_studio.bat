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
".venv\Scripts\python.exe" -c "from pathlib import Path; expected={'test_narration_integrity739.py', 'test_subtitle_workbench739.py', 'test_translation739.py', 'test_workflows739.py', 'test_api_models.py', 'test_model_access725.py', 'test_reference718.py', 'test_review_duration.py', 'test_model_order719.py', 'test_season730.py', 'test_clone_dependency722.py', 'test_speed737.py', 'test_cpu738.py', 'test_studio7.py', 'test_repair728.py', 'test_voicebox726.py', 'test_studio4.py', 'test_clip_rules.py', 'test_smart724.py', 'test_workspace735.py', 'test_recovery720.py', 'test_prompt_v3.py', 'test_studio6.py', 'test_studio71.py', 'test_auto_studio.py', 'test_sentence_timeline.py', 'test_review_dialog721.py', 'test_offline736.py', 'test_vse734.py', 'test_clone61.py', 'test_studio72.py', 'test_media733.py', 'test_fast_writer728.py', 'test_subtitle732.py', 'test_performance727.py', 'test_auto_review722.py', 'test_story_engine729.py', 'test_batch731.py', 'test_anime723.py', 'test_studio5.py'}; extra=sorted(p.name for p in Path('tests').glob('test_*.py') if p.name not in expected); print('CANH BAO: tests cu/ngoai goi: '+', '.join(extra)) if extra else print('Bo test v7.39: all packaged modules')"
".venv\Scripts\python.exe" -m unittest discover -s tests -v
set "RESULT=%ERRORLEVEL%"
echo Exit code: %RESULT%
pause
exit /b %RESULT%
