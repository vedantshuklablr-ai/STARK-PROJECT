@echo off
title J.A.R.V.I.S — System Server
color 0B
echo.
echo  ╔═══════════════════════════════════════╗
echo  ║   J.A.R.V.I.S  SYSTEM SERVER         ║
echo  ║   Just A Rather Very Intelligent      ║
echo  ║   System — Mark VII                   ║
echo  ╚═══════════════════════════════════════╝
echo.

:: Check Node.js
node --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  [ERROR] Node.js is not installed!
    echo  Please install from: https://nodejs.org
    pause
    exit /b 1
)
echo  [OK] Node.js found
echo.

:: Install dependencies if needed
if not exist node_modules (
    echo  [SETUP] Installing dependencies...
    npm install
    echo.
)

:: Start server
echo  [BOOT] Starting JARVIS server on ws://127.0.0.1:3001
echo  [INFO] Open JARVIS-Ultimate.html in your browser
echo  [INFO] Press CTRL+C to stop the server
echo.
node jarvis-server.js

pause
