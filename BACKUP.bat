@echo off
chcp 65001 >nul
title PitchMind AI Pro V6.0 - Sao luu du lieu
cd /d "%~dp0"
call ".venv\Scripts\activate.bat"
python -c "from backend.database.db import backup_database; p = backup_database(); print('Da sao luu tai:', p)"
pause
