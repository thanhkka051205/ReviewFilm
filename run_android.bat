@echo off
cd /d "%~dp0"
set GRADIO_ANALYTICS_ENABLED=False
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
    call setup_windows.bat
    if errorlevel 1 exit /b 1
)
if exist ".venv\Scripts\activate.bat" call .venv\Scripts\activate.bat
echo Mo dia chi IPv4 cua PC kem cong 7860 tu Android cung Wi-Fi.
echo Dung ipconfig de xem IPv4. Tai khoan va mat khau hien o ben duoi.
python app_ui.py --lan
pause
