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
".venv\Scripts\python.exe" -c "import speech_recognition, pyaudio, pyttsx3, pyperclip" >nul 2>nul
if not errorlevel 1 goto run_jarvis
".venv\Scripts\python.exe" -m pip --version >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m ensurepip --upgrade
    if errorlevel 1 goto setup_failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto setup_failed
:run_jarvis
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
exit /b
:setup_failed
echo Setup failed. Install Python 3.10 to 3.12 and check your internet connection.
pause
exit /b 1
