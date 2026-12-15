@echo off
chcp 65001 >nul
title PitchMind AI Pro V6.0 - Cap nhat thu vien
cd /d "%~dp0"
call ".venv\Scripts\activate.bat"
pip install -r requirements.txt --upgrade
echo Da cap nhat thu vien moi nhat.
pause
