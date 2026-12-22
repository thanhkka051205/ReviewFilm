@echo off
setlocal
cd /d "%~dp0"
rem Replaces the obsolete 6.1 installer. Never install clone deps in .venv.
call setup_clone.bat cpu
exit /b %errorlevel%
