@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3.12 -m venv .venv
        if errorlevel 1 python -m venv .venv
    )
    if errorlevel 1 goto setup_failed
)
if not exist ".venv\.jarvis-ready" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto setup_failed
    type nul > ".venv\.jarvis-ready"
)
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
exit /b
:setup_failed
echo Setup failed. Install Python 3.10 to 3.12 and check your internet connection.
pause
exit /b 1
