@echo off
set "PYTHONUTF8=1"
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Chay setup_windows.bat truoc.
    pause
    exit /b 1
)
echo Cai OmniVoice vao moi truong studio. Can mang va dung luong cho PyTorch va model.
set "HAS_CUDA=0"
nvidia-smi >nul 2>&1
if %errorlevel%==0 (
    set "HAS_CUDA=1"
    ".venv\Scripts\python.exe" -c "import torch,torchaudio,sys;sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>&1
    if errorlevel 1 (
        if not defined TORCH_CUDA_INDEX set "TORCH_CUDA_INDEX=https://download.pytorch.org/whl/cu124"
        call :install_cuda
        if errorlevel 1 echo Khong co bo CUDA tuong thich. Se kiem tra lai sau khi cai OmniVoice.
    ) else (
        echo Da co PyTorch dung duoc CUDA. Giu nguyen cai dat.
    )
) else (
    echo Khong thay nvidia-smi, cai dat PyTorch theo cau hinh mac dinh...
)

git --version >nul 2>&1
if %errorlevel%==0 (
    echo Dang cai OmniVoice ban moi nhat tu GitHub...
    ".venv\Scripts\python.exe" -m pip install --upgrade "git+https://github.com/k2-fsa/OmniVoice.git"
    if errorlevel 1 (
        echo Khong keo duoc ban GitHub, chuyen ve ban on dinh PyPI 0.2.1...
        ".venv\Scripts\python.exe" -m pip install --upgrade "omnivoice==0.2.1"
    )
) else (
    echo Khong co Git trong PATH, cai ban on dinh PyPI 0.2.1...
    ".venv\Scripts\python.exe" -m pip install --upgrade "omnivoice==0.2.1"
)
if errorlevel 1 goto failed

if "%HAS_CUDA%"=="1" (
    echo Thu cai them FlashInfer tang toc GPU NVIDIA - tuy chon...
    ".venv\Scripts\python.exe" -m pip install flashinfer-python
    if errorlevel 1 echo Bo qua FlashInfer. Xem dong CUDA o buoc kiem tra tiep theo.
)

".venv\Scripts\python.exe" -c "import torch,torchaudio; from omnivoice import OmniVoice,VoiceClonePrompt; print('CUDA:',torch.cuda.is_available(), '| Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import torch;print('Dang dung CPU. Neu co GPU, kiem tra driver va ban PyTorch CUDA.' if not torch.cuda.is_available() else 'CUDA OK')"
echo Da cai thu vien clone. Model se tai khi tao mau dau tien.
pause
exit /b 0
:failed
echo Kiem tra ket noi, phien ban Python va cap torch/torchaudio tuong thich.
pause
exit /b 1

:install_cuda
".venv\Scripts\python.exe" -m pip install --upgrade torch torchaudio --index-url "%TORCH_CUDA_INDEX%"
exit /b %errorlevel%
