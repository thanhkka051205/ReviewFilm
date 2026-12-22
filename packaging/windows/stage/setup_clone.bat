@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "GRADIO_ANALYTICS_ENABLED=False"
set "PYTHONPATH="
set "PY=.venv_omnivoice\Scripts\python.exe"
set "READY=.venv_omnivoice\studio_clone.ready"
set "MODE=cpu"
if /i "%~1"=="cpu" goto mode_set
where nvidia-smi >nul 2>&1
if not errorlevel 1 set "MODE=gpu"
if /i "%~1"=="gpu" set "MODE=gpu"
:mode_set
if /i "%~1"=="auto" if exist ".venv_omnivoice\device.txt" set /p MODE=<".venv_omnivoice\device.txt"
if /i not "%MODE%"=="gpu" set "MODE=cpu"
echo Review Studio 7.27 - OmniVoice isolated environment (%MODE%)
echo Khong thay doi .venv, API key, du an, VibeVoice hoac cache giong.
if exist "%PY%" goto install
where py >nul 2>&1
if errorlevel 1 goto existing
py -3.12 -m venv .venv_omnivoice >nul 2>&1
if exist "%PY%" goto install
py -3.11 -m venv .venv_omnivoice >nul 2>&1
if exist "%PY%" goto install
:existing
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m venv .venv_omnivoice
) else (
    python -m venv .venv_omnivoice
)
if not exist "%PY%" goto failed
:install
if exist "%READY%" del "%READY%"
"%PY%" -c "import sys; assert sys.version_info >= (3,10) and sys.maxsize>2**32; assert sys.prefix != sys.base_prefix"
if errorlevel 1 goto failed
"%PY%" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 goto failed
if /i "%MODE%"=="cpu" goto cpu_torch
if not defined TORCH_CUDA_INDEX set "TORCH_CUDA_INDEX=https://download.pytorch.org/whl/cu128"
"%PY%" -m pip install --disable-pip-version-check --upgrade torch torchaudio --index-url "%TORCH_CUDA_INDEX%"
if errorlevel 1 goto failed
goto core
:cpu_torch
"%PY%" -m pip install --disable-pip-version-check --upgrade torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto failed
:core
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt -r requirements-omnivoice-722.txt
if errorlevel 1 goto failed
"%PY%" -m pip install --no-deps --force-reinstall vendor\vieneu-3.3.0-py3-none-any.whl
if errorlevel 1 goto failed
"%PY%" -m pip check
if errorlevel 1 goto failed
"%PY%" -c "import torch,torchaudio,transformers,studio_server; from omnivoice import OmniVoice,VoiceClonePrompt; print('PyTorch',torch.__version__,'CUDA:',torch.cuda.is_available(),'Transformers:',transformers.__version__)"
if errorlevel 1 goto failed
if /i "%MODE%"=="gpu" (
  "%PY%" -c "import torch; assert torch.cuda.is_available(), 'CUDA unavailable; check driver or run setup_clone_cpu.bat'"
  if errorlevel 1 goto failed
)
"%PY%" -c "import config,shutil,sys;sys.exit(0 if shutil.which('ffmpeg') and shutil.which('ffprobe') else 1)"
if not errorlevel 1 goto ready
"%PY%" -m pip install --only-binary=:all: ffmpeg-binaries==1.1.0
if errorlevel 1 goto failed
:ready
"%PY%" -c "import config,subprocess;[subprocess.run([p,'-version'],check=True,stdout=subprocess.DEVNULL,timeout=20) for p in ('ffmpeg','ffprobe')]"
if errorlevel 1 goto failed
echo %MODE%>".venv_omnivoice\device.txt"
echo 7.27>"%READY%"
echo OK: Thu vien clone import thanh cong. Chua tai / test model giong thuc te.
echo Tat Studio cu, chay CHAY_STUDIO_CLONE.bat de dung OmniVoice.
if /i not "%~1"=="auto" pause
exit /b 0
:failed
echo LOI: Chua cai xong OmniVoice. .venv goc khong bi thay doi.
echo Kiem tra log pip. Neu Python 3.14 khong co wheel, cai Python 3.12 x64 va tao lai rieng .venv_omnivoice.
if /i not "%~1"=="auto" pause
exit /b 1
