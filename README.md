# STARK Project · JARVIS

A Python desktop voice assistant for Windows with spoken commands, local actions, a web dashboard and optional Gemini knowledge and speech.

## Features

- Open installed applications, websites, files and folders
- Search Google and YouTube
- Switch windows, control browser tabs and adjust volume
- Create, copy, move, rename and delete files with confirmation for deletion and overwriting
- Ask Gemini questions and hear replies
- Use keyboard mode when a microphone is unavailable

Windows desktop controls are platform specific. Voice recognition and Gemini require internet access.

## Setup on Windows

For the easiest start, double-click `START-JARVIS.bat`. It creates the virtual
environment and installs dependencies on first launch. Install Python 3.10–3.12
first. To start keyboard mode, run `START-JARVIS.bat --text` in PowerShell.

Install Python 3.10–3.12, then run in PowerShell from the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For Gemini, create an API key in [Google AI Studio](https://aistudio.google.com/apikey) and set it for your terminal session.

```powershell
$env:GEMINI_API_KEY = "YOUR_KEY"
```

You can also put the key in a local `.gemini-key` file. It is ignored by Git. Do not commit credentials. Gemini speech sends replies to Google and uses API quota. Set `$env:JARVIS_LOCAL_VOICE = "1"` to use local speech.

## Run

```powershell
.\.venv\Scripts\python.exe main.py
```

Other modes

```powershell
.\.venv\Scripts\python.exe main.py --text
.\.venv\Scripts\python.exe main.py --list-mics
.\.venv\Scripts\python.exe main.py --speak-test
.\.venv\Scripts\python.exe actions.py --check-apps
.\.venv\Scripts\python.exe web_ui.py
```

The dashboard defaults to http://127.0.0.1:5055. Press Ctrl+C to stop the terminal assistant.

## Example commands

- Jarvis, open VS Code
- Jarvis, open my project in VS Code
- Find main.py
- Open YouTube and search for Python tutorials
- Switch to Chrome
- Turn down the volume
- Create a new Python file on my Desktop
- Explain artificial intelligence

Use `confirm` or `cancel` when prompted. File deletion is permanent. Configure app paths and the Antigravity default in `config.json`.

## Project layout

- `main.py` runs the terminal assistant
- `engine.py` coordinates commands
- `actions.py` parses commands and launches apps
- `desktop_control.py` handles Windows controls and file operations
- `voice_io.py` manages microphone and local speech
- `knowledge.py` and `neural_voice.py` connect to Gemini
- `web_ui.py` serves the dashboard
- `tests/` contains automated tests

## Troubleshooting

Check microphone permissions and use `--list-mics` to select a device with `--mic INDEX`. Check `--check-apps` if an app is missing. For speech failures, verify audio output, internet access and Gemini quota. Windows may prevent switching to some windows.

## Tests

Install pytest and run `python -m pytest -q` in the virtual environment.
