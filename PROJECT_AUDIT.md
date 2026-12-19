# JARVIS project audit

## Architecture

- `main.py` runs the terminal and microphone loop.
- `voice_io.py` owns microphone calibration, Google speech recognition and local pyttsx3 output.
- `engine.py` serializes commands through `actions.handle_command` and records events.
- `actions.py` parses commands and implements app discovery, file search, clipboard handling and URL opening.
- `web_ui.py` provides the existing dashboard and uses the engine for command processing.
- `config.json` contains app mappings and settings. `tests/test_apps.py` covers app behavior and a few command paths.

No separate server or skills package is needed to understand the current entry points. The dashboard already has a server entry point in `web_ui.py`.

## Working evidence

On this Windows environment Python 3.12.16 compiled the project modules successfully. The existing suite returned 29 passed. The app diagnostic found VS Code and Antigravity via Start Menu shortcuts and Chrome via configuration. Antigravity IDE was missing. These checks do not establish that a GUI actually opens.

The terminal supports keyboard mode, microphone selection and dry runs. Voice output has a text fallback when the TTS engine raises an exception. The engine handles pending file choices and the dashboard shares its command handler.

## Functional problems and gaps

| Priority | Finding | Cause | Files to modify |
| --- | --- | --- | --- |
| High | A missing microphone exits voice mode | Startup and listening catch the microphone exception and return an error exit code | main.py, voice_io.py |
| High | Keyboard mode still initializes speech output | The main loop always calls speak, even with --text | main.py, voice_io.py |
| Medium | Repeated listening timeouts trigger calibration | Timeouts increment the same counter as recognition failures | voice_io.py |
| Medium | Automatic microphone selection can choose a noisy device | Selection compares a short amplitude sample against a fixed threshold | voice_io.py |
| Medium | TTS may block the interaction loop | runAndWait is synchronous | voice_io.py |
| Medium | App discovery does not prove an app launches | Diagnostics check paths and shortcuts only; shortcut targets can be stale | actions.py |
| Medium | Automated coverage is concentrated on apps | No dedicated tests for voice failures, clipboard, config or dashboard behavior | tests/ |
| Low | Dependency versions can drift | Requirements specify lower bounds without a tested development environment definition | requirements.txt, requirements-dev.txt |

## Dependencies and platform limits

PyAudio needs a working PortAudio backend and OS microphone permissions. Speech recognition uses the Google service and needs network access. Available TTS voices depend on the OS. macOS and Linux behavior has not been exercised on real installations. Python 3.10 and 3.11 compatibility has not been verified here.

## Recommended sequence

1. Add functional tests for configuration, command routing and startup failure handling.
2. Improve microphone failure recovery and distinguish silence from recognition errors. Test with mocked audio.
3. Verify TTS fallback and keyboard startup, then test app launch failure and fallback paths.
4. Expand clipboard, file and dashboard functional tests using temporary files and mocked services.
5. Update setup and troubleshooting documentation and record platform limitations.

Keep the existing engine and dashboard entry points. Make small changes and rerun relevant tests after each phase.

## Scope and limits

This audit covers application architecture and functional reliability. Authentication, origin validation and other cybersecurity review items remain unassessed. No real microphone, speaker, network recognition or GUI launch was verified. No application code was changed during this audit.
