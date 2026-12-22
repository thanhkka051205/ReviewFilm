@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" exit /b 1
"%PY%" -c "from tokenizers import Tokenizer; assert hasattr(Tokenizer,'token_to_id')" >nul 2>&1
if not errorlevel 1 exit /b 0
echo Dang sua thu vien tokenizers de Whisper doc duoc phu de...
"%PY%" -m pip install --only-binary=:all: "tokenizers>=0.21,<0.23"
if errorlevel 1 exit /b 1
"%PY%" -c "from tokenizers import Tokenizer; assert hasattr(Tokenizer,'token_to_id')"
exit /b %errorlevel%
