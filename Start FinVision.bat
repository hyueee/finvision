@echo off
rem Run from a temp copy so "git pull" can safely update this file while it runs.
if /i not "%~1"=="--run" (
  copy /y "%~f0" "%TEMP%\finvision_start.bat" >nul
  "%TEMP%\finvision_start.bat" --run "%~dp0."
)
rem Double-click to start FinVision OPS (game) + Classic tools. Close this window to stop.
cd /d "%~2"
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

rem Broker SDKs (Moomoo, Webull, Alpaca) are optional: a failure here never stops FinVision
fc /b "scanner\requirements-brokers.txt" ".venv\brokers.installed.txt" >nul 2>&1
if errorlevel 1 (
  echo Installing broker packages for paper trading...
  python -m pip install -r "scanner\requirements-brokers.txt"
  if errorlevel 1 (
    echo A broker package failed to install. The AI desk will use the built-in simulator.
  ) else (
    copy /y "scanner\requirements-brokers.txt" ".venv\brokers.installed.txt" >nul
  )
)

echo.
echo FinVision OPS is starting at http://localhost:8600
echo Classic tools run in the background at http://localhost:8501
echo Keep this window open while you play. Close it to stop FinVision.
echo.
rem Classic tools (port 8501) are started by game_server.py, log in scanner\data\logs\classic.log
python "scanner\game_server.py"
taskkill /FI "WINDOWTITLE eq FinVision Classic*" /T /F >nul 2>&1
pause
