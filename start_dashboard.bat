@echo off
REM Double-click this file to open the dashboard in your browser.
REM The first time on a new computer it installs what it needs (a few minutes; needs Python 3.10+).
REM Keep this black window open while you use the dashboard; close it to stop.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo First run on this computer: setting up the dashboard. This takes a few minutes...
    python -m venv .venv
    if errorlevel 1 (
        echo.
        echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
        echo ^(tick "Add python.exe to PATH" during install^), then double-click this file again.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo Starting the Boston Office Energy dashboard...
echo Your browser will open at http://localhost:8501
echo (Keep this window open. Close it to stop the dashboard.)
".venv\Scripts\python.exe" -m streamlit run app.py
pause
