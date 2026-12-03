@echo off
rem BOQ Intelligence Platform - double-click to start (Windows).
rem First run: makes .venv, installs requirements.txt, makes .env from .env.example.
rem Later runs: installs again only when requirements.txt changed, then opens the window.
rem Needs: Python 3.11+ (python.org, tick "Add python.exe to PATH") and MySQL 8 with
rem db\boq_intelligence_dump.sql imported (see README).
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo Python was not found. Install Python 3.11+ from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH", then double-click run_app.bat again.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating .venv ...
    %PY% -m venv .venv || goto :failed
)

rem install requirements when they changed since the last install
fc /b requirements.txt ".venv\requirements.installed" >nul 2>nul
if errorlevel 1 (
    echo Installing requirements.txt ...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :failed
    copy /y requirements.txt ".venv\requirements.installed" >nul
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo .env was created from .env.example.
    echo Set DB_USER and DB_PASSWORD for your MySQL in Notepad, save, close it,
    echo then double-click run_app.bat again.
    notepad ".env"
    exit /b 0
)

rem pythonw: the window opens without a console; errors are shown in message boxes
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:failed
echo.
echo Setup failed (see the messages above). Check the internet connection and try again.
pause
exit /b 1
