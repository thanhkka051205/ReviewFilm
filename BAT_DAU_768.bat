@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
set "HF_HUB_OFFLINE=0"
set "TRANSFORMERS_OFFLINE=0"
if not exist "%PY%" goto install
if exist ".venv\studio7.ready" goto engine
:install
call setup_windows.bat auto
if errorlevel 1 goto fail
:engine
call KIEM_TRA_WHISPER_768.bat
if errorlevel 1 goto fail
if not exist ".env" copy ".env.example" ".env" >nul
call CAI_OCR_742.bat auto
if errorlevel 1 echo OCR chua san sang. Van co the nhap SRT hoac dung Whisper.
call CAI_NHAC_740.bat auto
if errorlevel 1 echo Hay tat do nhac neu thieu thanh phan nay.
echo Dang kiem tra bo viet va cai Piper, Whisper Small neu chua co. Lan dau can Internet.
"%PY%" -c "import quick768,frames772,audio772,speed772,local766,review765,voice_sync764,subtitle_guard764,shotcraft744,review744,vendor.shotcraft744.audio"
if errorlevel 1 goto fail
"%PY%" setup743.py --install-piper --install-asr
if errorlevel 1 goto fail
echo Ban 7.74 FINAL R2 da loai bo Ollama. Su dung API mien phi hoac Gemini/OpenRouter/Groq/NVIDIA NIM.
call CHAY_STUDIO.bat
exit /b %errorlevel%
:fail
echo Cai dat chua du. Kiem tra cac dong loi tren. Du lieu cu van con.
echo Da co moi truong thi co the mo CHAY_STUDIO.bat va nhap SRT rieng.
pause
exit /b 1
