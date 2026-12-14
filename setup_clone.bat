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

set "NVIDIA_SMI="
where nvidia-smi >nul 2>&1
if %errorlevel%==0 set "NVIDIA_SMI=nvidia-smi"
if not defined NVIDIA_SMI if exist "%SystemRoot%\System32\nvidia-smi.exe" set "NVIDIA_SMI=%SystemRoot%\System32\nvidia-smi.exe"
if not defined NVIDIA_SMI if exist "%ProgramFiles%\NVIDIA Corporation\NVSMI\nvidia-smi.exe" set "NVIDIA_SMI=%ProgramFiles%\NVIDIA Corporation\NVSMI\nvidia-smi.exe"

set "GPU_NAMES="
for /f "usebackq delims=" %%G in (`powershell -NoProfile -Command "try { (Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join '; ' } catch { '' }"`) do set "GPU_NAMES=%%G"
if defined GPU_NAMES echo GPU phat hien: %GPU_NAMES%

set "HAS_CUDA=0"
if defined NVIDIA_SMI (
    set "HAS_CUDA=1"
) else (
    echo "%GPU_NAMES%" | findstr /I "NVIDIA GeForce RTX GTX Quadro Tesla" >nul 2>&1
    if %errorlevel%==0 set "HAS_CUDA=1"
)

if "%HAS_CUDA%"=="1" (
    echo Phat hien card NVIDIA. Kiem tra PyTorch CUDA...
    ".venv\Scripts\python.exe" -c "import torch,torchaudio,sys;sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>&1
    if errorlevel 1 (
        if not defined TORCH_CUDA_INDEX set "TORCH_CUDA_INDEX=https://download.pytorch.org/whl/cu124"
        echo Dang cai lai PyTorch ho tro CUDA tu %TORCH_CUDA_INDEX%...
        call :install_cuda
        if errorlevel 1 echo Khong cai duoc PyTorch CUDA. Se kiem tra lai sau khi cai OmniVoice.
    ) else (
        echo Da co PyTorch dung duoc CUDA. Giu nguyen cai dat.
    )
) else (
    echo Khong thay card NVIDIA ^(neu may dung card AMD Radeon/Intel iGPU thi se chay CPU^).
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

echo Dong bo transformers va kernels de tranh loi LayerRepository...
".venv\Scripts\python.exe" -m pip install --upgrade "transformers>=5.27.0" "kernels>=0.19.1"

if "%HAS_CUDA%"=="1" (
    echo Thu cai them FlashInfer tang toc GPU NVIDIA - tuy chon...
    ".venv\Scripts\python.exe" -m pip install flashinfer-python
    if errorlevel 1 echo Bo qua FlashInfer. Xem dong CUDA o buoc kiem tra tiep theo.
)

".venv\Scripts\python.exe" -c "import torch,torchaudio; from omnivoice import OmniVoice,VoiceClonePrompt; print('CUDA:',torch.cuda.is_available(), '| Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import torch;print('Dang dung CPU. Neu may co card NVIDIA ma van hien CPU, hay cap nhat NVIDIA Driver roi chay lai setup_clone.bat.' if not torch.cuda.is_available() else 'CUDA OK')"
echo Da cai thu vien clone. Model se tai khi tao mau dau tien.
if /i not "%~1"=="auto" pause
exit /b 0
:failed
echo Kiem tra ket noi, phien ban Python va cap torch/torchaudio tuong thich.
pause
exit /b 1

:install_cuda
".venv\Scripts\python.exe" -m pip install --force-reinstall torch torchaudio --index-url "%TORCH_CUDA_INDEX%"
exit /b %errorlevel%
