"""Optional Gemini speech output, with Windows playback."""
import base64
import io
import json
import os
import time
import urllib.request
import wave
from pathlib import Path

_retry_after = 0.0


def speak(text: str) -> bool:
    global _retry_after
    if time.monotonic() < _retry_after:
        return False
    if os.name != "nt" or os.environ.get("JARVIS_LOCAL_VOICE") == "1":
        return False
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        try:
            key = Path(__file__).with_name(".gemini-key").read_text(encoding="utf-8").strip()
        except OSError:
            return False
    if not key:
        return False
    body = {
        "contents": [{"parts": [{"text": "Read this aloud naturally and clearly: " + text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}},
        },
    }
    request = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    try:
        import winsound
        print("[VOICE] Generating Gemini speech...", flush=True)
        with urllib.request.urlopen(request, timeout=8) as response:
            data = json.load(response)
        inline = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        audio = base64.b64decode(inline["data"], validate=True)
        if not audio.startswith(b"RIFF"):
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(24000)
                output.writeframes(audio)
            audio = buffer.getvalue()
        winsound.PlaySound(audio, winsound.SND_MEMORY)
        return True
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        _retry_after = time.monotonic() + 300
        print("[WARN] Gemini speech unavailable; using local Windows voice.")
        return False
