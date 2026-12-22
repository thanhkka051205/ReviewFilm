@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
echo Review Studio 7.42 - Cai lan dau. Can mang de tai Ollama, Qwen va Piper neu thieu.
if not exist ".venv\studio7.ready" call setup_windows.bat auto
if not exist "%PY%" goto failed
if not exist ".venv\studio7.ready" goto failed
call CAI_OCR_742.bat auto
if errorlevel 1 goto failed
call CAI_NHAC_740.bat auto
if errorlevel 1 goto failed
"%PY%" -c "import studio_models as m; print('Piper OK' if m.catalog()['piper'] else m.piper_install())"
if errorlevel 1 goto failed
"%PY%" -c "import sys,offline736 as m;sys.exit(0 if m.installed('qwen2.5vl:3b') else 1)"
if not errorlevel 1 goto ready
call CAI_OFFLINE_736.bat auto
if errorlevel 1 goto failed
:ready
echo OK. Mo run_ui.bat, chon Review phim, Ollama + Piper.
echo Neu can nhan dang giong noi khong co SRT, chay TAI_WHISPER_741.bat khi con mang.
pause
exit /b 0
:failed
echo Con thanh phan chua cai duoc. Xem loi phia tren. File da tai thanh cong duoc giu lai.
pause
exit /b 1
