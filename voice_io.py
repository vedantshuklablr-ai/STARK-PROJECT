"""Voice input (SpeechRecognition) and output (pyttsx3) utilities for JARVIS."""

from __future__ import annotations

import array
import math
import time
import os
import subprocess
from typing import Optional

import pyttsx3
import speech_recognition as sr


class MicrophoneUnavailableError(RuntimeError):
    """Raised when no working microphone or audio backend is available."""


def list_microphones() -> list[str]:
    """Return available microphone device names, or raise MicrophoneUnavailableError."""
    try:
        return list(sr.Microphone.list_microphone_names())
    except (OSError, AttributeError, ImportError) as exc:
        raise MicrophoneUnavailableError(
            f"Unable to enumerate microphones: {exc}"
        ) from exc


def list_input_microphones() -> list[tuple[int, str]]:
    """Return (device_index, name) pairs for audio devices that support input channels."""
    names = list_microphones()
    try:
        import pyaudio  # type: ignore[import-not-found]

        pa = pyaudio.PyAudio()
        try:
            inputs: list[tuple[int, str]] = []
            for idx in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(idx)
                if int(info.get("maxInputChannels", 0)) > 0:
                    label = str(info.get("name", names[idx] if idx < len(names) else f"Device {idx}"))
                    inputs.append((idx, label.replace("\r", " ").replace("\n", " ").strip()))
            return inputs
        finally:
            pa.terminate()
    except Exception:
        return list(enumerate(names))


def _chunk_rms(chunk: bytes, sample_width: int) -> int:
    """Compute integer RMS amplitude for 16-bit PCM bytes without deprecated audioop."""
    if not chunk or sample_width != 2:
        return 0
    samples = array.array("h")
    usable = len(chunk) - (len(chunk) % 2)
    if usable <= 0:
        return 0
    samples.frombytes(chunk[:usable])
    if not samples:
        return 0
    mean_sq = sum(s * s for s in samples) / len(samples)
    return int(math.sqrt(mean_sq))


def probe_mic_rms(device_index: Optional[int] = None, chunks: int = 5) -> Optional[int]:
    """Sample a few short audio frames and return peak RMS, or None if unavailable."""
    try:
        mic = sr.Microphone(device_index=device_index)
        with mic as source:
            stream = getattr(source, "stream", None)
            chunk_size = getattr(source, "CHUNK", 1024)
            sample_width = getattr(source, "SAMPLE_WIDTH", 2)
            if stream is None or not hasattr(stream, "read"):
                return None
            peak = 0
            for _ in range(chunks):
                try:
                    data = stream.read(chunk_size, exception_on_overflow=False)
                except TypeError:
                    data = stream.read(chunk_size)
                if isinstance(data, (bytes, bytearray)):
                    peak = max(peak, _chunk_rms(bytes(data), sample_width))
            return peak
    except Exception:
        return None


def get_default_input_index() -> Optional[int]:
    """Return the OS default PyAudio input device index, or None if unavailable."""
    try:
        import pyaudio  # type: ignore[import-not-found]

        pa = pyaudio.PyAudio()
        try:
            info = pa.get_default_input_device_info()
            return int(info["index"])
        finally:
            pa.terminate()
    except Exception:
        return None


def resolve_working_mic(preferred_index: Optional[int] = None) -> Optional[int]:
    """Return preferred_index, or auto-select a live non-silent mic if default is silent."""
    if preferred_index is not None:
        return preferred_index

    default_peak = probe_mic_rms(None)
    if default_peak is None or default_peak >= 15:
        return None

    for idx, name in list_input_microphones():
        lower = name.lower()
        if "sound mapper" in lower or "primary sound capture" in lower or "stereo mix" in lower:
            continue
        peak = probe_mic_rms(idx, chunks=4)
        if peak is not None and peak >= 15:
            print(f"[INFO] Default microphone returned silence; auto-selected device {idx}: {name}")
            return idx

    return None


class VoiceIO:
    """Manages microphone listening, ambient noise calibration, and TTS output."""

    def __init__(
        self,
        ambient_duration: float = 1.0,
        recalibrate_after: int = 3,
        device_index: Optional[int] = None,
        speech_rate: int = 175,
    ) -> None:
        """Initialize recognizer tuning and audio device settings."""
        self.recognizer: sr.Recognizer = sr.Recognizer()
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.8
        self.recognizer.phrase_threshold = 0.25
        self.recognizer.non_speaking_duration = 0.4

        self.ambient_duration: float = ambient_duration
        self.recalibrate_after: int = recalibrate_after
        self.device_index: Optional[int] = device_index
        self.speech_rate: int = speech_rate
        self.last_status: str = "idle"

        self._tts_engine: Optional[pyttsx3.Engine] = None
        self._tts_failed: bool = False
        self._calibrated: bool = False
        self._consecutive_failures: int = 0
        self._listening_announced: bool = False
        self._service_error_announced: bool = False

    def set_device_index(self, device_index: Optional[int]) -> None:
        """Switch active microphone device index and force recalibration."""
        self.device_index = device_index
        self._calibrated = False
        self._consecutive_failures = 0

    def _get_tts_engine(self) -> Optional[pyttsx3.Engine]:
        """Initialize and cache the pyttsx3 engine once, or return None on failure."""
        if self._tts_failed:
            return None
        if self._tts_engine is None:
            try:
                engine = pyttsx3.init()
                try:
                    engine.setProperty("rate", self.speech_rate)
                    engine.setProperty("volume", 1.0)
                    voices = engine.getProperty("voices") or []
                    preferred = self._select_preferred_voice(voices)
                    if preferred is not None:
                        engine.setProperty("voice", preferred)
                except Exception:
                    pass
                self._tts_engine = engine
            except Exception as exc:
                self._tts_failed = True
                print(
                    f"[WARN] Text-to-speech initialization failed ({exc}); "
                    "using text output only."
                )
                return None
        return self._tts_engine

    @staticmethod
    def _select_preferred_voice(voices: list[object]) -> Optional[str]:
        """Choose the most natural-sounding available English TTS voice id."""
        preferences = ("natural", "neural", "ryan", "george", "daniel", "guy", "zira", "david")
        for keyword in preferences:
            for voice in voices:
                name = str(getattr(voice, "name", "")).lower()
                voice_id = getattr(voice, "id", None)
                if keyword in name and voice_id:
                    return str(voice_id)
        return None

    def speak(self, text: str) -> None:
        """Print '[SAY] ...' and speak text via pyttsx3, falling back to print-only on error."""
        print(f"[SAY] {text}")
        from neural_voice import speak as speak_neural
        if speak_neural(text):
            return
        engine = self._get_tts_engine()
        if engine is None:
            self._speak_windows_fallback(text)
            return
        try:
            engine.say(text)
            engine.runAndWait()
        except Exception as exc:
            self._tts_engine = None
            try:
                retry_engine = self._get_tts_engine()
                if retry_engine is not None:
                    retry_engine.say(text)
                    retry_engine.runAndWait()
                    return
            except Exception:
                pass
            self._tts_failed = True
            self._tts_engine = None
            print(f"[WARN] Text-to-speech failed ({exc}); trying Windows speech.")
            self._speak_windows_fallback(text)

    @staticmethod
    def _speak_windows_fallback(text: str) -> None:
        """Use Windows Speech when pyttsx3 fails. Pass speech as stdin data."""
        if os.name != "nt":
            return
        script = ("[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
                  "Add-Type -AssemblyName System.Speech; "
                  "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "try { $voice.Speak([Console]::In.ReadToEnd()) } finally { $voice.Dispose() }")
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                input=text.encode("utf-8"), stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=120, check=False,
            )
            if result.returncode:
                print("[WARN] Windows speech also failed; using text output.")
        except (OSError, subprocess.TimeoutExpired):
            print("[WARN] Windows speech unavailable; using text output.")

    def _open_microphone(self) -> sr.Microphone:
        """Instantiate a Microphone instance, translating missing PyAudio/device errors."""
        try:
            return sr.Microphone(device_index=self.device_index)
        except (OSError, AttributeError, ImportError, ValueError) as exc:
            raise MicrophoneUnavailableError(
                f"Microphone or PyAudio backend is unavailable: {exc}"
            ) from exc

    def calibrate(self) -> None:
        """Adjust recognizer energy threshold for current ambient noise."""
        if self.device_index is None:
            self.device_index = resolve_working_mic(None)

        mic = self._open_microphone()
        try:
            print("[INFO] Calibrating microphone for ambient noise...")
            with mic as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=self.ambient_duration)
            clamped = max(50.0, min(float(self.recognizer.energy_threshold), 3500.0))
            self.recognizer.energy_threshold = clamped
            self._calibrated = True
            self._consecutive_failures = 0
            print(f"[INFO] Microphone ready (device={self.device_index}, threshold={int(clamped)}).")
        except (OSError, AttributeError, ValueError) as exc:
            raise MicrophoneUnavailableError(
                f"Failed to access microphone during calibration: {exc}"
            ) from exc

    def listen(
        self,
        timeout: float = 5,
        phrase_time_limit: float = 8,
        speak_errors: bool = True,
    ) -> Optional[str]:
        """Listen for a voice command and return recognized text, or None on timeout/error."""
        if not self._calibrated or self._consecutive_failures >= self.recalibrate_after:
            self.calibrate()

        mic = self._open_microphone()
        if not self._listening_announced:
            print("[LISTENING] Ready for speech.")
            self._listening_announced = True
        try:
            with mic as source:
                audio = self.recognizer.listen(
                    source,
                    timeout=timeout,
                    phrase_time_limit=phrase_time_limit,
                )
        except sr.WaitTimeoutError:
            self.last_status = "timeout"
            return None
        except (OSError, AttributeError, ValueError) as exc:
            self.last_status = "mic_error"
            raise MicrophoneUnavailableError(
                f"Microphone failed while listening: {exc}"
            ) from exc

        try:
            text = self.recognizer.recognize_google(audio)
        except sr.UnknownValueError:
            self._consecutive_failures += 1
            self.last_status = "unknown"
            if speak_errors:
                self.speak("Sorry, I didn't catch that")
            return None
        except sr.RequestError:
            self.last_status = "request_error"
            if speak_errors and not self._service_error_announced:
                self.speak("Speech service is unavailable")
            self._service_error_announced = True
            time.sleep(1)
            return None

        cleaned = text.strip()
        if not cleaned:
            self._consecutive_failures += 1
            self.last_status = "unknown"
            return None

        self._consecutive_failures = 0
        self._service_error_announced = False
        self.last_status = "heard"
        print(f"[HEARD] {cleaned}")
        return cleaned


def speak(text: str, io: Optional[VoiceIO] = None) -> None:
    """Speak text using the provided VoiceIO instance or a newly created one."""
    target = io if io is not None else VoiceIO()
    target.speak(text)


def listen(
    timeout: float = 5,
    phrase_time_limit: float = 8,
    io: Optional[VoiceIO] = None,
) -> Optional[str]:
    """Listen for speech using the provided VoiceIO instance or a newly created one."""
    target = io if io is not None else VoiceIO()
    return target.listen(timeout=timeout, phrase_time_limit=phrase_time_limit)
