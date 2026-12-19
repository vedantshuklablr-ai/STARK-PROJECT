"""Entry point and main voice interaction loop for JARVIS."""

from __future__ import annotations

import argparse
import sys
import traceback
from typing import Optional

from actions import detect_os, normalize_text, strip_wake_words
from engine import JarvisEngine
from voice_io import MicrophoneUnavailableError, VoiceIO, list_input_microphones

BANNER: str = (
    "========================================\n"
    "         J.A.R.V.I.S. ASSISTANT         \n"
    "========================================"
)


def print_banner() -> None:
    """Print startup banner with detected OS information."""
    print(BANNER)
    print(f"[INFO] OS detected: {detect_os()}")
    print("[INFO] Say 'stop' or 'quit' (or press Ctrl+C) to exit.\n")


def is_exit_command(text: str) -> bool:
    """Return True when the normalized utterance (ignoring wake words) is 'stop' or 'quit'."""
    tokens, _ = strip_wake_words(normalize_text(text))
    return tokens in (["stop"], ["quit"])


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse optional CLI flags for microphone selection, text mode, or dry-run."""
    parser = argparse.ArgumentParser(description="JARVIS desktop voice assistant")
    parser.add_argument("--speak-test", action="store_true",
                        help="Speak a test sentence and exit")
    parser.add_argument(
        "--list-mics",
        action="store_true",
        help="List available microphone device indices and exit",
    )
    parser.add_argument(
        "--mic",
        type=int,
        default=None,
        help="Microphone device index to use (from --list-mics)",
    )
    parser.add_argument(
        "--text",
        action="store_true",
        help="Read commands from keyboard input instead of microphone",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print/log actions without launching files, folders, URLs, or apps",
    )
    return parser.parse_args(argv)


def _read_text_utterance() -> Optional[str]:
    """Read a command from stdin in --text mode, returning None on empty line."""
    try:
        raw = input("[YOU] ").strip()
    except EOFError:
        return "quit"
    if not raw:
        return None
    print(f"[HEARD] {raw}")
    return raw


def main(argv: Optional[list[str]] = None) -> int:
    """Run the JARVIS voice assistant loop and return an OS exit code."""
    args = parse_args(argv)

    if args.speak_test:
        VoiceIO().speak("Hello, I am JARVIS. Voice output is ready.")
        return 0

    if args.list_mics:
        try:
            mics = list_input_microphones()
        except MicrophoneUnavailableError as exc:
            print(f"[ERROR] {exc}")
            return 1
        for idx, name in mics:
            print(f"{idx}: {name}")
        return 0

    print_banner()
    io = VoiceIO(device_index=args.mic)
    engine = JarvisEngine(dry_run=args.dry_run)

    if not args.text:
        try:
            io.calibrate()
        except MicrophoneUnavailableError as exc:
            print(f"[ERROR] {exc}")
            print("[INFO] Switching to keyboard mode. Use --list-mics to inspect devices.")
            args.text = True

    io.speak("JARVIS online")

    try:
        while True:
            try:
                utterance = _read_text_utterance() if args.text else io.listen()
                if utterance is None:
                    continue

                if is_exit_command(utterance):
                    io.speak("Goodbye")
                    return 0

                reply = engine.handle(utterance)
                io.speak(reply)
            except MicrophoneUnavailableError as exc:
                print(f"[ERROR] {exc}")
                print("[INFO] Switching to keyboard mode.")
                args.text = True
            except Exception:
                traceback.print_exc()
                io.speak("Something went wrong")
    except KeyboardInterrupt:
        print()
        io.speak("Goodbye")
        return 0


if __name__ == "__main__":
    sys.exit(main())
