"""Localhost web HUD server for JARVIS using only Python's standard library."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

from actions import (
    AssistantState,
    detect_os,
    handle_command,
    handle_pending_choice,
    load_config,
)
from voice_io import (
    MicrophoneUnavailableError,
    VoiceIO,
    get_default_input_index,
    list_input_microphones,
    probe_mic_rms,
    resolve_working_mic,
)

DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 5055

HTML_PAGE: str = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>JARVIS — Desktop Console</title>
  <style>
    :root {
      --bg: #0b0c0f;
      --surface: #12141a;
      --surface-2: #181b22;
      --surface-3: #1f232c;
      --border: #252934;
      --border-strong: #343a49;
      --text: #eceef2;
      --text-dim: #8b92a5;
      --text-faint: #596073;
      --accent: #ff6b2c;
      --accent-soft: rgba(255, 107, 44, 0.14);
      --green: #22c55e;
      --green-soft: rgba(34, 197, 94, 0.14);
      --amber: #f59e0b;
      --red: #ef4444;
      --mono: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
      --sans: "Segoe UI", -apple-system, BlinkMacSystemFont, system-ui, sans-serif;
    }

    * { box-sizing: border-box; }

    html, body {
      height: 100%;
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      -webkit-font-smoothing: antialiased;
    }

    .app {
      height: 100vh;
      display: grid;
      grid-template-rows: 48px 1fr;
      grid-template-columns: 1fr 328px;
    }

    @media (max-width: 880px) {
      .app {
        height: auto;
        min-height: 100vh;
        grid-template-rows: 48px auto auto;
        grid-template-columns: 1fr;
      }
    }

    /* Top utility bar */
    .topbar {
      grid-column: 1 / -1;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 18px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      gap: 12px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 600;
      font-size: 0.92rem;
      letter-spacing: 0.06em;
    }

    .led {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--green);
      box-shadow: 0 0 0 3px var(--green-soft);
      transition: background 0.15s, box-shadow 0.15s;
    }
    .led.listening {
      background: var(--accent);
      box-shadow: 0 0 0 4px var(--accent-soft);
    }
    .led.busy {
      background: var(--amber);
      box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.18);
    }

    .brand-sub {
      color: var(--text-faint);
      font-weight: 500;
      font-family: var(--mono);
      font-size: 0.75rem;
      letter-spacing: 0.02em;
    }

    .top-meta {
      display: flex;
      align-items: center;
      gap: 14px;
      font-family: var(--mono);
      font-size: 0.75rem;
      color: var(--text-dim);
    }

    .meta-tag {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 3px 8px;
      border-radius: 5px;
      background: var(--surface-2);
      border: 1px solid var(--border);
    }

    .status-text {
      color: var(--text);
    }

    /* Main Console */
    .console {
      display: flex;
      flex-direction: column;
      min-height: 0;
      background: var(--bg);
      border-right: 1px solid var(--border);
    }

    .stream {
      flex: 1;
      overflow-y: auto;
      padding: 18px 22px;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }

    .entry {
      display: grid;
      grid-template-columns: 74px 68px 1fr;
      gap: 12px;
      padding: 10px 12px;
      border-radius: 6px;
      font-size: 0.92rem;
      line-height: 1.5;
      border: 1px solid transparent;
    }
    .entry:hover {
      background: rgba(255, 255, 255, 0.02);
    }
    .entry.user {
      background: var(--surface);
      border-color: var(--border);
      margin-top: 6px;
    }
    .entry.jarvis {
      margin-bottom: 4px;
    }

    .entry-time {
      font-family: var(--mono);
      font-size: 0.75rem;
      color: var(--text-faint);
      padding-top: 2px;
      font-variant-numeric: tabular-nums;
    }

    .entry-role {
      font-family: var(--mono);
      font-size: 0.72rem;
      font-weight: 600;
      letter-spacing: 0.05em;
      padding-top: 2px;
    }
    .entry.user .entry-role { color: var(--accent); }
    .entry.jarvis .entry-role { color: var(--green); }
    .entry.sys .entry-role { color: var(--text-dim); }

    .entry-body {
      color: var(--text);
      word-break: break-word;
    }
    .entry.sys .entry-body {
      color: var(--text-dim);
      font-size: 0.86rem;
    }

    /* Choices bar */
    .choices {
      display: none;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      padding: 10px 22px;
      background: var(--surface);
      border-top: 1px solid var(--border);
    }
    .choices.visible { display: flex; }
    .choices-label {
      font-family: var(--mono);
      font-size: 0.75rem;
      color: var(--amber);
      margin-right: 4px;
    }

    /* Waveform + dock */
    .dock {
      background: var(--surface);
      border-top: 1px solid var(--border);
      padding: 12px 22px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .meter-strip {
      display: flex;
      align-items: center;
      gap: 10px;
      height: 22px;
    }
    .meter-label {
      font-family: var(--mono);
      font-size: 0.7rem;
      color: var(--text-faint);
      width: 66px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }
    canvas#waveCanvas {
      flex: 1;
      height: 20px;
      display: block;
    }

    .cmd-row {
      display: flex;
      gap: 8px;
      align-items: stretch;
    }

    input[type="text"] {
      flex: 1;
      min-width: 140px;
      padding: 10px 13px;
      border-radius: 7px;
      border: 1px solid var(--border-strong);
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      font-size: 0.92rem;
      outline: none;
      transition: border-color 0.12s;
    }
    input[type="text"]::placeholder { color: var(--text-faint); }
    input[type="text"]:focus { border-color: var(--text-dim); }

    button {
      padding: 0 14px;
      min-height: 38px;
      border-radius: 7px;
      border: 1px solid var(--border-strong);
      background: var(--surface-2);
      color: var(--text);
      font-family: var(--sans);
      font-size: 0.84rem;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: background 0.12s, border-color 0.12s, color 0.12s;
      white-space: nowrap;
    }
    button:hover {
      background: var(--surface-3);
      border-color: #464e62;
    }
    button.primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #0b0c0f;
      font-weight: 600;
    }
    button.primary:hover {
      background: #ff7f47;
      border-color: #ff7f47;
    }
    button.recording {
      background: var(--accent-soft);
      border-color: var(--accent);
      color: var(--accent);
    }
    button.sm {
      min-height: 30px;
      padding: 0 10px;
      font-size: 0.78rem;
      border-radius: 5px;
    }

    .dock-footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px;
      font-size: 0.78rem;
      color: var(--text-dim);
    }

    .switch {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      cursor: pointer;
      user-select: none;
    }
    .switch input {
      accent-color: var(--accent);
      cursor: pointer;
    }

    /* Right Inspector Rail */
    .rail {
      background: var(--surface);
      overflow-y: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    .section {
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--border);
    }
    .section:last-child {
      border-bottom: none;
      padding-bottom: 0;
    }

    .sec-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-family: var(--mono);
      font-size: 0.7rem;
      font-weight: 600;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--text-dim);
    }

    .grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
    }

    .tile {
      justify-content: flex-start;
      padding: 7px 10px;
      min-height: 32px;
      font-size: 0.8rem;
      border-radius: 6px;
      background: var(--surface-2);
      border-color: var(--border);
      color: var(--text);
      text-align: left;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .tile:hover {
      border-color: var(--border-strong);
      background: var(--surface-3);
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 5px;
    }
    .field label, .kv-row {
      font-size: 0.78rem;
      color: var(--text-dim);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .kv-row strong {
      font-family: var(--mono);
      font-size: 0.75rem;
      color: var(--text);
      font-weight: 500;
    }

    select {
      width: 100%;
      padding: 7px 9px;
      border-radius: 6px;
      border: 1px solid var(--border-strong);
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      font-size: 0.8rem;
      outline: none;
    }
    select:focus { border-color: var(--text-dim); }

    input[type="range"] {
      width: 100%;
      accent-color: var(--accent);
      margin: 0;
    }

    .mic-test-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .rms-track {
      flex: 1;
      height: 6px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 3px;
      overflow: hidden;
    }
    .rms-fill {
      height: 100%;
      width: 0%;
      background: var(--green);
      transition: width 0.2s ease, background 0.2s ease;
    }
    .rms-text {
      font-family: var(--mono);
      font-size: 0.72rem;
      color: var(--text-dim);
      min-width: 58px;
      text-align: right;
    }
  </style>
</head>
<body>
  <div class="app">
    <header class="topbar">
      <div class="brand">
        <span id="led" class="led"></span>
        <span>JARVIS</span>
        <span class="brand-sub">// LOCAL DESKTOP CONSOLE</span>
      </div>
      <div class="top-meta">
        <span class="meta-tag">OS <strong id="osVal">...</strong></span>
        <span class="meta-tag">DISK <strong id="diskVal">...</strong></span>
        <span class="meta-tag">APPS <strong id="appsCount">...</strong></span>
        <span class="meta-tag"><span id="statusPill" class="status-text">READY</span></span>
      </div>
    </header>

    <main class="console">
      <div id="log" class="stream"></div>
      <div id="choices" class="choices"></div>

      <div class="dock">
        <div class="meter-strip">
          <span id="meterLabel" class="meter-label">IDLE</span>
          <canvas id="waveCanvas" width="600" height="20"></canvas>
        </div>

        <form id="cmdForm" class="cmd-row">
          <input id="cmdInput" type="text" placeholder="Type a command or press Python Mic to speak..." autocomplete="off" />
          <button type="submit" class="primary">Run</button>
          <button type="button" id="pythonMicBtn">Python Mic</button>
          <button type="button" id="browserMicBtn">Web Mic</button>
        </form>

        <div class="dock-footer">
          <div style="display:flex; gap:16px; flex-wrap:wrap;">
            <label class="switch">
              <input type="checkbox" id="speakToggle" checked />
              Voice reply
            </label>
            <label class="switch">
              <input type="checkbox" id="handsFreeToggle" />
              Hands-free loop
            </label>
          </div>
          <span style="font-family:var(--mono); font-size:0.72rem; color:var(--text-faint);">
            Wake word optional: "Jarvis, open ..."
          </span>
        </div>
      </div>
    </main>

    <aside class="rail">
      <section class="section">
        <div class="sec-head">
          <span>Quick Commands</span>
        </div>
        <div class="grid-2">
          <button type="button" class="tile" data-cmd="can you hear me">Hearing check</button>
          <button type="button" class="tile" data-cmd="what time is it">Current time</button>
          <button type="button" class="tile" data-cmd="what is the date">Today's date</button>
          <button type="button" class="tile" data-cmd="system status">System status</button>
          <button type="button" class="tile" data-cmd="open files">Home folder</button>
          <button type="button" class="tile" data-cmd="open folder downloads">Downloads</button>
          <button type="button" class="tile" data-cmd="tell me a joke">Joke</button>
          <button type="button" class="tile" data-cmd="help">Help</button>
        </div>
      </section>

      <section class="section">
        <div class="sec-head">
          <span>App Shortcuts</span>
          <span style="font-size:0.68rem;">config.json</span>
        </div>
        <div id="appTiles" class="grid-2"></div>
      </section>

      <section class="section">
        <div class="sec-head">
          <span>Audio Input</span>
        </div>
        <div class="field">
          <label for="micSelect">Device</label>
          <select id="micSelect"></select>
        </div>
        <div class="mic-test-row">
          <button type="button" id="testMicBtn" class="sm">Test Mic</button>
          <div class="rms-track"><div id="rmsFill" class="rms-fill"></div></div>
          <span id="micSignal" class="rms-text">--</span>
        </div>
      </section>

      <section class="section">
        <div class="sec-head">
          <span>Voice Output</span>
          <button type="button" id="testVoiceBtn" class="sm">Preview</button>
        </div>
        <div class="field">
          <label for="voiceSelect">Voice</label>
          <select id="voiceSelect"></select>
        </div>
        <div class="kv-row">
          <span>Rate</span>
          <strong id="rateVal">0.98</strong>
        </div>
        <input id="rateRange" type="range" min="0.75" max="1.30" step="0.02" value="0.98" />
        <div class="kv-row">
          <span>Pitch</span>
          <strong id="pitchVal">0.95</strong>
        </div>
        <input id="pitchRange" type="range" min="0.75" max="1.25" step="0.02" value="0.95" />
      </section>
    </aside>
  </div>

  <script>
    const logEl = document.getElementById("log");
    const choicesEl = document.getElementById("choices");
    const cmdForm = document.getElementById("cmdForm");
    const cmdInput = document.getElementById("cmdInput");
    const browserMicBtn = document.getElementById("browserMicBtn");
    const pythonMicBtn = document.getElementById("pythonMicBtn");
    const speakToggle = document.getElementById("speakToggle");
    const statusPill = document.getElementById("statusPill");
    const ledEl = document.getElementById("led");
    const meterLabel = document.getElementById("meterLabel");
    const waveCanvas = document.getElementById("waveCanvas");
    const waveCtx = waveCanvas.getContext("2d");
    const voiceSelect = document.getElementById("voiceSelect");
    const rateRange = document.getElementById("rateRange");
    const pitchRange = document.getElementById("pitchRange");
    const rateVal = document.getElementById("rateVal");
    const pitchVal = document.getElementById("pitchVal");
    const testVoiceBtn = document.getElementById("testVoiceBtn");
    const micSelect = document.getElementById("micSelect");
    const testMicBtn = document.getElementById("testMicBtn");
    const micSignal = document.getElementById("micSignal");
    const rmsFill = document.getElementById("rmsFill");
    const handsFreeToggle = document.getElementById("handsFreeToggle");
    const appTiles = document.getElementById("appTiles");

    let availableVoices = [];
    let isListeningLoop = false;
    let isSpeaking = false;
    let meterMode = "idle"; // idle | listening | speaking
    let wavePhase = 0;

    function drawWave() {
      const w = waveCanvas.width;
      const h = waveCanvas.height;
      waveCtx.clearRect(0, 0, w, h);
      const bars = 48;
      const gap = w / bars;
      for (let i = 0; i < bars; i++) {
        let amp = 2;
        let color = "#2a303d";
        if (meterMode === "listening") {
          amp = 3 + Math.abs(Math.sin(wavePhase + i * 0.45)) * (h - 5);
          color = "#ff6b2c";
        } else if (meterMode === "speaking") {
          amp = 3 + Math.abs(Math.cos(wavePhase * 1.3 + i * 0.35)) * (h - 6);
          color = "#22c55e";
        }
        const x = i * gap + 2;
        const y = (h - amp) / 2;
        waveCtx.fillStyle = color;
        waveCtx.fillRect(x, y, Math.max(2, gap - 4), amp);
      }
      wavePhase += 0.16;
      requestAnimationFrame(drawWave);
    }
    drawWave();

    function setStateUI(mode, label) {
      statusPill.textContent = label;
      ledEl.classList.remove("listening", "busy");
      if (mode === "listening") {
        ledEl.classList.add("listening");
        meterMode = "listening";
        meterLabel.textContent = "LISTEN";
      } else if (mode === "speaking") {
        meterMode = "speaking";
        meterLabel.textContent = "SPEAK";
      } else if (mode === "busy") {
        ledEl.classList.add("busy");
        meterMode = "idle";
        meterLabel.textContent = "EXEC";
      } else {
        meterMode = "idle";
        meterLabel.textContent = "IDLE";
      }
    }

    function nowStamp() {
      const d = new Date();
      return d.toTimeString().slice(0, 8);
    }

    function addMsg(sender, text) {
      const row = document.createElement("div");
      row.className = "entry " + sender;

      const t = document.createElement("span");
      t.className = "entry-time";
      t.textContent = nowStamp();

      const role = document.createElement("span");
      role.className = "entry-role";
      role.textContent = sender === "user" ? "USER" : sender === "jarvis" ? "JARVIS" : "SYSTEM";

      const body = document.createElement("div");
      body.className = "entry-body";
      body.textContent = text;

      row.appendChild(t);
      row.appendChild(role);
      row.appendChild(body);
      logEl.appendChild(row);
      logEl.scrollTop = logEl.scrollHeight;
    }

    function scoreVoice(v) {
      const name = (v.name || "").toLowerCase();
      const lang = (v.lang || "").toLowerCase();
      if (!lang.startsWith("en")) return -1;
      let score = 0;
      if (name.includes("natural") || name.includes("neural")) score += 100;
      if (name.includes("online")) score += 40;
      if (name.includes("google")) score += 60;
      if (name.includes("ryan") || name.includes("guy") || name.includes("daniel") || name.includes("uk english male")) score += 30;
      if (name.includes("aria") || name.includes("libby") || name.includes("samantha") || name.includes("sonia")) score += 20;
      if (lang === "en-gb") score += 10;
      if (!v.localService) score += 15;
      return score;
    }

    function populateVoices() {
      if (!("speechSynthesis" in window)) return;
      const all = window.speechSynthesis.getVoices() || [];
      const english = all
        .filter((v) => (v.lang || "").toLowerCase().startsWith("en"))
        .sort((a, b) => scoreVoice(b) - scoreVoice(a));
      availableVoices = english.length ? english : all;
      const savedName = localStorage.getItem("jarvis_voice_name");
      voiceSelect.innerHTML = "";
      availableVoices.forEach((v) => {
        const opt = document.createElement("option");
        opt.value = v.name;
        opt.textContent = `${v.name} (${v.lang})`;
        if (savedName && v.name === savedName) opt.selected = true;
        voiceSelect.appendChild(opt);
      });
      if (!savedName && availableVoices.length) {
        voiceSelect.selectedIndex = 0;
      }
    }

    if ("speechSynthesis" in window) {
      populateVoices();
      window.speechSynthesis.onvoiceschanged = populateVoices;
    }

    voiceSelect.addEventListener("change", () => {
      localStorage.setItem("jarvis_voice_name", voiceSelect.value);
    });
    rateRange.addEventListener("input", () => {
      rateVal.textContent = Number(rateRange.value).toFixed(2);
      localStorage.setItem("jarvis_voice_rate", rateRange.value);
    });
    pitchRange.addEventListener("input", () => {
      pitchVal.textContent = Number(pitchRange.value).toFixed(2);
      localStorage.setItem("jarvis_voice_pitch", pitchRange.value);
    });
    testVoiceBtn.addEventListener("click", () => {
      speakBrowser("All systems are online and ready for your command.");
    });

    const savedRate = localStorage.getItem("jarvis_voice_rate");
    if (savedRate) { rateRange.value = savedRate; rateVal.textContent = Number(savedRate).toFixed(2); }
    const savedPitch = localStorage.getItem("jarvis_voice_pitch");
    if (savedPitch) { pitchRange.value = savedPitch; pitchVal.textContent = Number(savedPitch).toFixed(2); }

    function speakBrowser(text, onDone) {
      if (!speakToggle.checked || !("speechSynthesis" in window) || !text) {
        if (onDone) onDone();
        return;
      }
      window.speechSynthesis.cancel();
      isSpeaking = true;
      setStateUI("speaking", "SPEAKING");
      const utter = new SpeechSynthesisUtterance(text);
      const selected = availableVoices.find((v) => v.name === voiceSelect.value);
      if (selected) utter.voice = selected;
      utter.rate = Number(rateRange.value) || 0.98;
      utter.pitch = Number(pitchRange.value) || 0.95;
      const finish = () => {
        isSpeaking = false;
        setStateUI("idle", isListeningLoop ? "HANDS-FREE" : "READY");
        if (onDone) onDone();
      };
      utter.onend = finish;
      utter.onerror = finish;
      window.speechSynthesis.speak(utter);
    }

    async function loadMics() {
      try {
        const res = await fetch("/api/mics");
        const data = await res.json();
        micSelect.innerHTML = "";
        (data.mics || []).forEach((m) => {
          const opt = document.createElement("option");
          opt.value = String(m.index);
          opt.textContent = `${m.index}: ${m.name}`;
          if (data.selected_index === m.index) opt.selected = true;
          micSelect.appendChild(opt);
        });
      } catch (_) {}
    }

    testMicBtn.addEventListener("click", async () => {
      micSignal.textContent = "...";
      const idx = micSelect.value ? Number(micSelect.value) : null;
      try {
        const res = await fetch("/api/mic-test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ device_index: idx }),
        });
        const data = await res.json();
        if (data.rms === null || data.rms === undefined) {
          rmsFill.style.width = "0%";
          micSignal.textContent = "ERR";
        } else {
          const pct = Math.min(100, Math.round((data.rms / 6000) * 100));
          rmsFill.style.width = `${data.rms > 0 ? Math.max(8, pct) : 0}%`;
          rmsFill.style.background = data.rms > 0 ? "var(--green)" : "var(--red)";
          micSignal.textContent = data.rms > 0 ? `RMS ${data.rms}` : "SILENT";
        }
      } catch (_) {
        micSignal.textContent = "ERR";
      }
    });

    function renderChoices(choices) {
      choicesEl.innerHTML = "";
      if (!choices || !choices.length) {
        choicesEl.classList.remove("visible");
        return;
      }
      choicesEl.classList.add("visible");
      const lbl = document.createElement("span");
      lbl.className = "choices-label";
      lbl.textContent = "SELECT FILE:";
      choicesEl.appendChild(lbl);

      choices.forEach((name, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "sm";
        btn.textContent = `${idx + 1}. ${name}`;
        btn.onclick = () => sendCommand(String(idx + 1));
        choicesEl.appendChild(btn);
      });
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "sm";
      cancelBtn.textContent = "Cancel";
      cancelBtn.onclick = () => sendCommand("cancel");
      choicesEl.appendChild(cancelBtn);
    }

    async function sendCommand(text) {
      const trimmed = (text || "").trim();
      if (!trimmed) return;
      addMsg("user", trimmed);
      setStateUI("busy", "RUNNING");
      try {
        const res = await fetch("/api/command", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: trimmed }),
        });
        const data = await res.json();
        addMsg("jarvis", data.reply || "Done.");
        renderChoices(data.pending_choices || []);
        speakBrowser(data.reply || "");
      } catch (_) {
        addMsg("sys", "Failed to reach local JARVIS server.");
        setStateUI("idle", "ERROR");
      }
    }

    async function loadStatus() {
      try {
        const res = await fetch("/api/status");
        const data = await res.json();
        document.getElementById("osVal").textContent = String(data.os || "").toUpperCase();
        document.getElementById("diskVal").textContent = `${data.free_gb} GB`;
        document.getElementById("appsCount").textContent = String(data.configured_apps);
        appTiles.innerHTML = "";
        (data.apps || []).forEach((app) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "tile";
          btn.textContent = app;
          btn.onclick = () => sendCommand(`open ${app}`);
          appTiles.appendChild(btn);
        });
      } catch (_) {}
    }

    cmdForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const val = cmdInput.value;
      cmdInput.value = "";
      sendCommand(val);
    });

    document.querySelectorAll("[data-cmd]").forEach((btn) => {
      btn.addEventListener("click", () => sendCommand(btn.getAttribute("data-cmd")));
    });

    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      browserMicBtn.title = "Browser SpeechRecognition unavailable — falls back to Python Mic";
      browserMicBtn.addEventListener("click", () => runPythonListen());
    } else {
      const rec = new SpeechRec();
      rec.lang = "en-US";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      let gotResult = false;

      browserMicBtn.addEventListener("click", () => {
        gotResult = false;
        browserMicBtn.classList.add("recording");
        setStateUI("listening", "WEB MIC");
        try { rec.start(); } catch (_) { runPythonListen(); }
      });

      rec.onresult = (event) => {
        gotResult = true;
        sendCommand(event.results[0][0].transcript);
      };
      rec.onerror = (event) => {
        browserMicBtn.classList.remove("recording");
        if (!gotResult && ["not-allowed", "service-not-allowed", "network", "audio-capture"].includes(event.error)) {
          addMsg("sys", `Web Mic unavailable (${event.error}); switching to Python Mic.`);
          runPythonListen();
        } else {
          setStateUI("idle", "READY");
        }
      };
      rec.onend = () => {
        browserMicBtn.classList.remove("recording");
        if (meterMode === "listening") setStateUI("idle", "READY");
      };
    }

    async function runPythonListen() {
      if (isSpeaking) return;
      pythonMicBtn.classList.add("recording");
      pythonMicBtn.textContent = handsFreeToggle.checked ? "Stop Loop" : "Listening...";
      setStateUI("listening", "LISTENING");
      const idx = micSelect.value ? Number(micSelect.value) : null;
      try {
        const res = await fetch("/api/listen", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ device_index: idx }),
        });
        const data = await res.json();
        if (data.error) {
          addMsg("sys", data.error);
          isListeningLoop = false;
        } else if (data.heard) {
          addMsg("user", data.heard);
          addMsg("jarvis", data.reply);
          renderChoices(data.pending_choices || []);
          await new Promise((resolve) => speakBrowser(data.reply, resolve));
          if (["stop", "quit"].includes((data.heard || "").trim().toLowerCase())) {
            isListeningLoop = false;
          }
        } else if (data.status === "unknown") {
          addMsg("sys", "Speech heard, but could not transcribe cleanly.");
        } else if (data.status === "request_error") {
          addMsg("sys", "Google speech service unreachable (check internet).");
          isListeningLoop = false;
        } else if (!handsFreeToggle.checked) {
          addMsg("sys", "Timed out waiting for speech. Check Audio Input or try Test Mic.");
        }
      } catch (_) {
        addMsg("sys", "Python microphone request failed.");
        isListeningLoop = false;
      } finally {
        pythonMicBtn.classList.remove("recording");
        pythonMicBtn.textContent = isListeningLoop ? "Stop Loop" : "Python Mic";
        if (!isSpeaking) setStateUI("idle", isListeningLoop ? "HANDS-FREE" : "READY");
        if (isListeningLoop && handsFreeToggle.checked) {
          setTimeout(runPythonListen, 220);
        }
      }
    }

    pythonMicBtn.addEventListener("click", () => {
      if (isListeningLoop) {
        isListeningLoop = false;
        pythonMicBtn.textContent = "Python Mic";
        setStateUI("idle", "READY");
        return;
      }
      if (handsFreeToggle.checked) {
        isListeningLoop = true;
      }
      runPythonListen();
    });

    handsFreeToggle.addEventListener("change", () => {
      if (!handsFreeToggle.checked) {
        isListeningLoop = false;
        pythonMicBtn.textContent = "Python Mic";
      }
    });

    addMsg("sys", "Console initialized. Select Python Mic to speak, click an App Shortcut, or type a command.");
    loadStatus();
    loadMics();
  </script>
</body>
</html>
"""


class WebAssistantContext:
    """Thread-safe shared state for HTTP requests."""

    def __init__(self, device_index: Optional[int] = None, config_path: Optional[Path] = None) -> None:
        """Initialize explicit state, lock, and optional VoiceIO."""
        self.lock = threading.Lock()
        self.state = AssistantState()
        self.device_index = device_index
        self.config_path = config_path
        self._voice_io: Optional[VoiceIO] = None

    def process_text(self, text: str) -> dict[str, Any]:
        """Run a command or pending choice through actions.py and return JSON payload."""
        with self.lock:
            if self.state.pending_choices:
                reply = handle_pending_choice(text, self.state)
            else:
                reply = handle_command(text, self.state, config_path=self.config_path)
            pending = [p.name for p in self.state.pending_choices]
        return {
            "heard": text,
            "reply": reply,
            "pending_choices": pending,
        }

    def listen_and_process(self, device_index: Optional[int] = None) -> dict[str, Any]:
        """Listen via Python microphone once and handle the recognized command."""
        with self.lock:
            if self._voice_io is None:
                self._voice_io = VoiceIO(
                    device_index=device_index if device_index is not None else self.device_index
                )
            elif device_index is not None and device_index != self._voice_io.device_index:
                self._voice_io.set_device_index(device_index)
            voice = self._voice_io

        try:
            heard = voice.listen(timeout=6, phrase_time_limit=8, speak_errors=False)
        except MicrophoneUnavailableError as exc:
            return {"error": str(exc), "status": "mic_error"}

        if heard is None:
            return {
                "heard": None,
                "status": voice.last_status,
                "device_index": voice.device_index,
            }
        result = self.process_text(heard)
        result["status"] = "heard"
        result["device_index"] = voice.device_index
        return result

    def get_mics_info(self) -> dict[str, Any]:
        """Return input microphones and auto-resolved working microphone index."""
        try:
            inputs = list_input_microphones()
            with self.lock:
                if self._voice_io is not None and self._voice_io.device_index is not None:
                    selected = self._voice_io.device_index
                else:
                    selected = resolve_working_mic(self.device_index)
                    if self._voice_io is None:
                        self._voice_io = VoiceIO(device_index=selected)
            return {
                "mics": [{"index": idx, "name": name} for idx, name in inputs],
                "selected_index": selected if selected is not None else get_default_input_index(),
            }
        except MicrophoneUnavailableError as exc:
            return {"mics": [], "selected_index": None, "error": str(exc)}


def make_handler(ctx: WebAssistantContext) -> type[BaseHTTPRequestHandler]:
    """Bind a request handler class to an explicit WebAssistantContext."""

    class JarvisRequestHandler(BaseHTTPRequestHandler):
        """HTTP handler serving the JARVIS HUD page and JSON command API."""

        def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/index.html"):
                self._send_html(HTML_PAGE)
                return
            if self.path == "/api/status":
                free_gb = int(shutil.disk_usage(Path.home()).free / (1024 ** 3))
                cfg = load_config(ctx.config_path)
                apps = cfg.get("apps", cfg)
                self._send_json(
                    {
                        "status": "online",
                        "os": detect_os(),
                        "free_gb": free_gb,
                        "configured_apps": len(apps),
                        "apps": list(apps.keys()),
                    }
                )
                return
            if self.path == "/api/mics":
                self._send_json(ctx.get_mics_info())
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def _read_json_body(self) -> Optional[dict[str, Any]]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json({"error": "Invalid Content-Length"}, status=HTTPStatus.BAD_REQUEST)
                return None
            if length <= 0:
                return {}
            raw_body = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                data = json.loads(raw_body)
                return data if isinstance(data, dict) else {}
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON body"}, status=HTTPStatus.BAD_REQUEST)
                return None

        def do_POST(self) -> None:  # noqa: N802
            if self.path == "/api/command":
                payload = self._read_json_body()
                if payload is None:
                    return
                text = str(payload.get("text", "")).strip()
                if not text:
                    self._send_json({"error": "Missing 'text' field"}, status=HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(ctx.process_text(text))
                return

            if self.path == "/api/listen":
                payload = self._read_json_body()
                if payload is None:
                    return
                dev = payload.get("device_index")
                device_index = int(dev) if isinstance(dev, int) else None
                self._send_json(ctx.listen_and_process(device_index=device_index))
                return

            if self.path == "/api/mic-test":
                payload = self._read_json_body()
                if payload is None:
                    return
                dev = payload.get("device_index")
                device_index = int(dev) if isinstance(dev, int) else None
                rms = probe_mic_rms(device_index=device_index, chunks=6)
                self._send_json({"rms": rms, "device_index": device_index})
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: Any) -> None:
            """Prefix HTTP server logs cleanly."""
            print(f"[WEB] {self.address_string()} - {format % args}")

    return JarvisRequestHandler


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    device_index: Optional[int] = None,
    config_path: Optional[Path] = None,
) -> ThreadingHTTPServer:
    """Create and return a configured ThreadingHTTPServer for JARVIS."""
    ctx = WebAssistantContext(device_index=device_index, config_path=config_path)
    return ThreadingHTTPServer((host, port), make_handler(ctx))


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse CLI options for the JARVIS web HUD server."""
    parser = argparse.ArgumentParser(description="JARVIS localhost web HUD server")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port number (default: 8765)")
    parser.add_argument("--mic", type=int, default=None, help="Microphone device index for Python Mic")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    """Start the JARVIS localhost web server and block until Ctrl+C."""
    args = parse_args(argv)
    try:
        server = create_server(host=args.host, port=args.port, device_index=args.mic)
    except OSError:
        server = create_server(host=args.host, port=0, device_index=args.mic)
    actual_port = server.server_address[1]
    print(f"[WEB] JARVIS HUD running at http://{args.host}:{actual_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[WEB] Shutting down JARVIS HUD.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
