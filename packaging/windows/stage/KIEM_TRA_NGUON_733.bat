@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "SOURCE=%~1"
if not defined SOURCE set /p "SOURCE=Nhap duong dan file video (khong can dau ngoac kep): "
if not defined SOURCE exit /b 1
set "SOURCE=%SOURCE:"=%"
if not exist ".venv\Scripts\python.exe" (echo Chua cai Review Studio. & pause & exit /b 1)
".venv\Scripts\python.exe" media733.py "%SOURCE%" %2 --report "%~dp0kiem_tra_nguon_733.json"
echo Xem bao cao kiem_tra_nguon_733.json trong thu muc Studio.
pause
