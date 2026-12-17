@echo off
rem Double-click to start FinVision. Close this window to stop it.
cd /d "%~dp0"
title FinVision

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment, first run only...
  python -m venv .venv
  if errorlevel 1 (
    echo.
    echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during setup, then run this file again.
    pause
    exit /b 1
  )
)

call ".venv\Scripts\activate.bat"

rem Pull the latest FinVision from GitHub (skipped quietly if git is missing or you have local edits)
where git >nul 2>&1
if not errorlevel 1 (
  echo Checking for updates...
  git pull --ff-only --quiet
  if errorlevel 1 echo Could not auto-update, starting the version you have.
)

rem Reinstall packages only when requirements.txt has changed since the last install
fc /b "scanner\requirements.txt" ".venv\requirements.installed.txt" >nul 2>&1
if errorlevel 1 (
  echo Installing Python packages, this takes a few minutes the first time...
  python -m pip install --upgrade pip
  python -m pip install -r "scanner\requirements.txt"
  if errorlevel 1 (
    echo.
    echo Package install failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
  copy /y "scanner\requirements.txt" ".venv\requirements.installed.txt" >nul
)

echo.
echo FinVision is starting at http://localhost:8501
echo Keep this window open while you use it. Close it to stop FinVision.
echo.
python -m streamlit run "scanner\app.py" --browser.gatherUsageStats false
pause
