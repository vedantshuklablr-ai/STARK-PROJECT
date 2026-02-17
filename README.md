# ╔══════════════════════════════════════╗
# ║  J.A.R.V.I.S — Mark VII            ║
# ║  Full System AI Assistant           ║
# ╚══════════════════════════════════════╝

## What's Included

```
JARVIS-System/
├── JARVIS-Ultimate.html     ← Main interface (open in browser)
├── jarvis-server.js         ← Local system control server
├── package.json             ← Node.js dependencies
├── START-JARVIS.bat         ← Windows startup script
├── start-jarvis.sh          ← Mac/Linux startup script
└── README.md                ← This file
```

---

## 🚀 Quick Start

### Step 1 — Install Node.js
Download from: https://nodejs.org (LTS version recommended)

### Step 2 — Start the Server

**Windows:**
Double-click `START-JARVIS.bat`

**Mac / Linux:**
```bash
chmod +x start-jarvis.sh
./start-jarvis.sh
```

**Manual:**
```bash
npm install
node jarvis-server.js
```

### Step 3 — Open the Interface
Open `JARVIS-Ultimate.html` in Google Chrome or Microsoft Edge.

That's it! The interface will auto-connect to the local server.

---

## 🎙️ Voice Commands

JARVIS listens to natural language. Just say or type:

### Launch Apps
- "Open YouTube"
- "Open Calculator"
- "Launch Spotify"
- "Open File Explorer"
- "Open Notepad"
- "Start Chrome"
- "Open Downloads folder"
- "Navigate to Documents"

### System Controls
- "Volume up" / "Volume down" / "Mute"
- "Take a screenshot"
- "Lock the computer"
- "Sleep"
- "System information"
- "Restart" (asks for confirmation)
- "Shutdown" (asks for confirmation)

### Chat & Knowledge
- "What time is it?"
- "Tell me a joke"
- "Give me a fun fact"
- "What can you do?"
- "Inspire me" / "Motivational quote"
- "Who am I?" (shows your profile)
- "Calculate 25 * 48"

### Search
- "Search PDF on machine learning"
- "Find images of Iron Man"
- "Open Google News"

---

## 🧠 Features

| Feature | Browser Only | With Server |
|---------|-------------|-------------|
| Chat & Voice | ✅ | ✅ |
| Open websites | ✅ | ✅ |
| Time-based greetings | ✅ | ✅ |
| PDF search | ✅ | ✅ |
| Image search | ✅ | ✅ |
| Open native apps (Notepad, VLC...) | ❌ | ✅ |
| Open folders | ❌ | ✅ |
| Volume control | ❌ | ✅ |
| Screenshot | ❌ | ✅ |
| Lock / Sleep / Shutdown | ❌ | ✅ |
| Real system info | ❌ | ✅ |

---

## 🔊 JARVIS Voice (Real Tony Stark Style)

JARVIS uses your browser's Text-to-Speech with a deep British male voice.

**Best results:**
- **Google Chrome** — Highest quality voices
- **Microsoft Edge** — Excellent with Microsoft David/James voices
- Chrome/Edge will use voices like: Daniel (UK), Google UK English Male

**Voice Settings** (in Profile panel):
- Speed: 0.5 → 1.4 (default: 0.9 — slightly slower for JARVIS effect)
- Pitch: 0.4 → 1.6 (default: 0.8 — deeper voice)

---

## 👤 Your Profile

Click **PROFILE** in the top right. Fill in:
- Name → JARVIS will address you by name
- Role / Title
- Location
- Interests

Your profile is saved automatically between sessions.

---

## ⚙️ Time-Based Greetings

JARVIS greets you based on time of day:
- **5 AM – 12 PM:** "Good morning, [Name]. It is 9:15 AM..."
- **12 PM – 5 PM:** "Good afternoon, [Name]. The time is..."
- **5 PM – 9 PM:** "Good evening, [Name]. All systems nominal..."
- **9 PM – 5 AM:** "Working late tonight? JARVIS is online..."

Scheduled greetings also fire at: 6 AM, 8 AM, 12 PM, 5 PM, 8 PM.

---

## 🔒 Security

The local server only accepts connections from **localhost (127.0.0.1)**.
External network access is blocked. Your data never leaves your machine.

---

## 🛠️ Troubleshooting

**"Server Offline" shown:**
→ Run `START-JARVIS.bat` (Windows) or `node jarvis-server.js`
→ Click "↺ RECONNECT SERVER" in the Profile panel

**No voice output:**
→ Use Chrome or Edge
→ Click anywhere on the page first (browsers require user interaction for audio)
→ Check your system volume

**App won't open (with server):**
→ Make sure the app is installed
→ Try the full app name: "Open Google Chrome" instead of "Open Chrome"

**Screenshot location:**
→ Windows: Clipboard (paste with CTRL+V)
→ Mac: ~/Desktop/jarvis-screenshot.png
→ Linux: ~/Desktop/jarvis-screenshot.png

---

## 📞 Requirements

- Node.js 16+ (for local server)
- Google Chrome or Microsoft Edge (for best voice quality)
- Windows 10/11, macOS 11+, or Ubuntu 20.04+
- Internet connection (for web searches and app launches via URL)

---

*J.A.R.V.I.S — Just A Rather Very Intelligent System — Mark VII*
*Engineered for maximum capability. Standing by, Sir.*
