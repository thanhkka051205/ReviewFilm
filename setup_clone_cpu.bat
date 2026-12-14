@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist ".venv\studio6.ready" (
    call setup_windows.bat auto
    if errorlevel 1 goto failed
)
if not exist "%PY%" goto failed
echo Review Studio 6.1 - Chuan bi OmniVoice cho CPU
echo Neu da co CUDA, giu nguyen PyTorch va torchaudio dang hoat dong.
"%PY%" -c "import torch,torchaudio,sys;sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>&1
if not errorlevel 1 goto keepgpu
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt -r requirements-clone-cpu.txt
if errorlevel 1 goto failed
goto check
:keepgpu
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt "transformers==5.6.2" "omnivoice==0.2.1"
if errorlevel 1 goto failed
:check
"%PY%" -c "import torch,torchaudio,clone_cpu,studio_server; from omnivoice import OmniVoice,VoiceClonePrompt;print('PyTorch',torch.__version__,'CPU:',clone_cpu.cpu_engine(torch),'Threads:',clone_cpu.thread_count(0))"
if errorlevel 1 goto failed
echo Cai xong. Mo run_ui.bat, chon OmniVoice va Chi CPU. Lan doc dau se tai model.
pause
exit /b 0
:failed
echo Chua cai xong. Kiem tra mang, dung luong dia, Python 64-bit va thong bao pip o tren.
pause
exit /b 1
