@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Chay setup_windows.bat truoc.
    pause
    exit /b 1
)
echo Cai OmniVoice vao moi truong studio. Can mang va dung luong cho PyTorch va model.
echo Neu may co GPU NVIDIA, dung ban PyTorch CUDA tuong thich voi driver.
".venv\Scripts\python.exe" -m pip install "omnivoice==0.2.1"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import torch,torchaudio; from omnivoice import OmniVoice,VoiceClonePrompt; print('CUDA:',torch.cuda.is_available())"
if errorlevel 1 goto failed
echo Da cai thu vien clone. Model se tai khi tao mau dau tien.
pause
exit /b 0
:failed
echo Kiem tra ket noi, phien ban Python va cap torch/torchaudio tuong thich.
pause
exit /b 1
