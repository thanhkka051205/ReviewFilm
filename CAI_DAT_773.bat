@echo off
setlocal
cd /d "%~dp0"
set "ARS773_DIR=%~dp0"
echo Studio se dung thu muc nay. Giu nguyen thu muc sau khi cai.
powershell.exe -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Auto Review Studio 7.73.lnk')); $s.TargetPath=Join-Path $env:ARS773_DIR 'ReviewStudio.exe'; $s.WorkingDirectory=$env:ARS773_DIR; $s.Save()"
if errorlevel 1 echo Khong tao duoc shortcut. Co the mo ReviewStudio.exe truc tiep.
call BAT_DAU_773.bat
exit /b %errorlevel%
