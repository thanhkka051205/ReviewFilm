@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set HF_HUB_OFFLINE=0
set TRANSFORMERS_OFFLINE=0
if not exist ".venv\Scripts\python.exe" call setup_windows.bat auto
if not exist ".venv\Scripts\python.exe" goto error
echo Chon Whisper khi co mang. Tiny chi dung thu, de sai ten rieng.
echo 1. Tiny    2. Base    3. Small    4. Medium    5. Large-v3-turbo
choice /C 12345 /N /M "Chon 1-5: "
set "ASR_MODEL=large-v3-turbo"
if errorlevel 5 goto get
set "ASR_MODEL=medium"
if errorlevel 4 goto get
set "ASR_MODEL=small"
if errorlevel 3 goto get
set "ASR_MODEL=base"
if errorlevel 2 goto get
set "ASR_MODEL=tiny"
:get
".venv\Scripts\python.exe" -c "from faster_whisper import WhisperModel; import os; model=WhisperModel(os.environ['ASR_MODEL'],device='cpu',compute_type='int8'); print('OK',os.environ['ASR_MODEL'])"
if errorlevel 1 goto error
echo Chon dung mau vua tai tai Thiet lap trong Studio. 
pause
exit /b 0
:error
echo Chua tai duoc model. Kiem tra ket noi va dung luong trong.
pause
exit /b 1
