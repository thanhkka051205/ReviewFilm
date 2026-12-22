@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Can cai dat Studio bang CAI_DAT_774.bat truoc.
  exit /b 1
)
"%PY%" -c "from faster_whisper.vad import get_vad_model; get_vad_model(); print('Silero VAD offline OK')" 2>nul
if not errorlevel 1 exit /b 0
"%PY%" -c "import webrtcvad; assert not webrtcvad.Vad(2).is_speech(bytes(960),16000);print('WebRTC VAD offline OK')" 2>nul
if not errorlevel 1 exit /b 0
"%PY%" -m pip install --no-index --no-deps --find-links="%CD%\vendor\vad774" webrtcvad-wheels==2.0.14.post1
if errorlevel 1 (
  echo Goi offline yeu cau Python 3.12 Windows x64.
  exit /b 1
)
"%PY%" -c "import webrtcvad; assert not webrtcvad.Vad(2).is_speech(bytes(960),16000);print('WebRTC VAD offline OK')"
exit /b %errorlevel%
