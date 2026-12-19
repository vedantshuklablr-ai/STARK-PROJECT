from unittest.mock import Mock

import actions
from voice_io import VoiceIO, sr
import pytest


@pytest.mark.parametrize("text,intent,target", [
    ("open YouTube", "open_website", "https://youtube.com"),
    ("could you open GitHub", "open_website", "https://github.com"),
    ("open ChatGPT", "open_website", "https://chatgpt.com"),
    ("find main.py", "find_item", "main.py"),
    ("Jarvis find my main.py", "find_item", "main.py"),
    ("open file main.py", "open_file", "main.py"),
    ("open my project in VS Code", "open_project", ""),
    ('cd "C:\\Users\\test"', "terminal_text", ""),
    (r".\.venv\Scripts\python.exe main.py", "terminal_text", ""),
])
def test_intents(text, intent, target):
    result = actions.parse_command(text)
    assert (result.intent, result.target) == (intent, target)


def test_project_dispatch(monkeypatch):
    launch = Mock(return_value=True)
    monkeypatch.setattr(actions, "launch_known", launch)
    assert actions.handle_command("open my project in VS Code", actions.AssistantState()) == "Opening this project in VS Code"
    assert launch.call_args.kwargs["project"].is_dir()


def test_terminal_not_executed(monkeypatch):
    launch = Mock(side_effect=AssertionError)
    monkeypatch.setattr(actions, "launch_app", launch)
    assert "can't run" in actions.handle_command("python main.py", actions.AssistantState())
    launch.assert_not_called()


def test_silence_does_not_recalibrate(monkeypatch):
    voice = VoiceIO()
    voice._calibrated = True
    voice.recognizer.listen = Mock(side_effect=sr.WaitTimeoutError())
    monkeypatch.setattr(voice, "_open_microphone", lambda: Mock(
        __enter__=Mock(return_value=object()), __exit__=Mock(return_value=False)))
    monkeypatch.setattr(voice, "calibrate", Mock(side_effect=AssertionError))
    for _ in range(5):
        assert voice.listen() is None
    assert voice.last_status == "timeout"
