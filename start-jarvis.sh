#!/bin/bash

echo ""
echo "╔═══════════════════════════════════════╗"
echo "║   J.A.R.V.I.S  SYSTEM SERVER         ║"
echo "║   Just A Rather Very Intelligent      ║"
echo "║   System — Mark VII                   ║"
echo "╚═══════════════════════════════════════╝"
echo ""

# Check Node.js
if ! command -v node &> /dev/null; then
    echo "[ERROR] Node.js is not installed!"
    echo "Install from: https://nodejs.org"
    exit 1
fi
echo "[OK] Node.js found: $(node --version)"

# Install dependencies
if [ ! -d "node_modules" ]; then
    echo "[SETUP] Installing dependencies..."
    npm install
fi

echo ""
echo "[BOOT] Starting JARVIS on ws://127.0.0.1:3001"
echo "[INFO] Open JARVIS-Ultimate.html in your browser"
echo "[INFO] Press CTRL+C to stop"
echo ""

node jarvis-server.js
