"""Gemini answers for explicit knowledge questions."""
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path


def question_from(text: str) -> str | None:
    cleaned = re.sub(r"^(?:(?:hey|ok|okay)\s+)?jarvis\b[ ,]*", "", text.strip(), flags=re.I)
    match = re.match(r"^(?:ask gemini|ask|explain|tell me about)\s+(.+)$", cleaned, re.I)
    if match:
        return cleaned if cleaned.lower().startswith("explain ") else match.group(1)
    if re.match(r"^(?:what|who|why|how|when|where|which)\b", cleaned, re.I):
        return cleaned
    return None


def answer(question: str) -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        try:
            key = Path(__file__).with_name(".gemini-key").read_text(encoding="utf-8").strip()
        except OSError:
            pass
    if not key:
        return "Set the GEMINI_API_KEY environment variable to enable knowledge answers."
    model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
        return "The Gemini model name is invalid."
    body = {
        "systemInstruction": {"parts": [{"text": "You are JARVIS. Answer concisely for spoken playback. State uncertainty when appropriate."}]},
        "contents": [{"role": "user", "parts": [{"text": question}]}],
    }
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return " ".join(p["text"] for p in parts if "text" in p and not p.get("thought")) or "Gemini returned no answer."
    except urllib.error.HTTPError as exc:
        return f"Gemini could not answer. The API returned error {exc.code}."
    except (OSError, ValueError, IndexError, TypeError):
        return "I couldn't reach Gemini or read its response."
