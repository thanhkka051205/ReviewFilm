@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto failed
"%PY%" -c "from importlib.metadata import version; assert version('vibevoice') == '1.0.0', 'Only for VibeVoice 1.0.0'; print('VibeVoice:',version('vibevoice'))"
if errorlevel 1 goto failed
echo Chi dung neu setup_clone_cpu cu da nang Transformers len 5.x va VibeVoice 1.0.0 bi loi.
echo Se go GOI PYTHON omnivoice khoi .venv va khoi phuc Transformers 4.57.6.
echo Khong xoa model da tai, du an, giong mau hay .venv_omnivoice.
choice /c YN /n /m "Xac nhan sua moi truong VibeVoice? [Y/N] "
if errorlevel 2 exit /b 0
"%PY%" -m pip freeze > dependencies_before_voice_repair_722.txt
if errorlevel 1 goto failed
"%PY%" -m pip uninstall -y omnivoice
if errorlevel 1 goto failed
"%PY%" -m pip install --disable-pip-version-check "transformers==4.57.6"
if errorlevel 1 goto failed
"%PY%" -m pip check
if errorlevel 1 goto failed
"%PY%" -c "import transformers,vibevoice; print('VibeVoice import OK:',transformers.__version__)"
if errorlevel 1 goto failed
echo Khoi phuc thu vien VibeVoice OK. Van can khoi dong VibeVoice API rieng neu dung.
pause
exit /b 0
:failed
echo Chua khoi phuc xong. Xem log, khong tu go cac goi khac.
pause
exit /b 1
