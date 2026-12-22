@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=0"
set "TRANSFORMERS_OFFLINE=0"
if not exist ".venv\studio7.ready" call setup_windows.bat auto
if not exist ".venv\Scripts\python.exe" goto fail
if not exist ".venv\studio7.ready" goto fail
call KIEM_TRA_WHISPER_768.bat
if errorlevel 1 goto fail
if not exist ".venv\ocr742.ready" call CAI_OCR_742.bat auto
call CAI_NHAC_740.bat auto
echo Kiem tra Piper va Whisper CPU du phong. Lan dau co the can Internet.
".venv\Scripts\python.exe" setup743.py --install-piper --install-asr
if errorlevel 1 echo Kiem tra mang va mo lai BAT_DAU_773 neu thieu giong hoac model CPU.
call CHAY_STUDIO.bat
exit /b %errorlevel%
:fail
echo Cai dat chua hoan tat. Xem thong bao phia tren.
pause
exit /b 1
