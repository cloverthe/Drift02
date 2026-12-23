@echo off
cd /d "%~dp0"
if exist "%USERPROFILE%\anaconda3\pythonw.exe" (
  start "" "%USERPROFILE%\anaconda3\pythonw.exe" "%~dp0drift.py"
  exit /b
)
where pythonw.exe >nul 2>nul
if errorlevel 1 (
  echo Install Python x64 with Tk and add it to PATH.
  pause
  exit /b 1
)
start "" pythonw.exe "%~dp0drift.py"
