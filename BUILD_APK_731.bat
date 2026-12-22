@echo off
setlocal
cd /d "%~dp0"
where gradle >nul 2>nul
if errorlevel 1 (
  echo Open packaging\android in Android Studio, use JDK 17 and SDK 35, then Build APKs.
  echo Or install Gradle 8.9 and set ANDROID_HOME before running this file.
  pause
  exit /b 1
)
call gradle -p packaging\android assembleDebug
if errorlevel 1 exit /b 1
echo APK: packaging\android\app\build\outputs\apk\debug\app-debug.apk
pause
