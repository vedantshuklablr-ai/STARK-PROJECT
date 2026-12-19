import subprocess
from unittest.mock import Mock

import pytest
import actions as a


@pytest.mark.parametrize("phrase,key", [
    ("a vs code", "vscode"), ("the vs code", "vscode"), ("v s code", "vscode"),
    ("visual studio code", "vscode"), ("google chrome", "chrome"),
    ("anti gravity", "antigravity"), ("anti-gravity", "antigravity"),
    ("anti gravity ide", "antigravity-ide"), ("antigravity editor", "antigravity-ide"),
    ("antigravity i d e", "antigravity-ide"),
])
def test_alias(phrase, key):
    assert a.app_key(phrase, {}) == key


def test_default():
    assert a.app_key("antigravity", {"settings": {"antigravity_default": "ide"}}) == "antigravity-ide"
    assert a.app_key("antigravity app", {"settings": {"antigravity_default": "ide"}}) == "antigravity"


def test_multiple(monkeypatch):
    launch = Mock(return_value=True)
    monkeypatch.setattr(a, "launch_known", launch)
    assert a.handle_command("open vs code and chrome", a.AssistantState()) == "Opening VS Code and Chrome"
    assert launch.call_count == 2
    launch.reset_mock()
    monkeypatch.setattr(a, "_launch_configured_or_discovered_app", Mock(return_value="other"))
    assert a.handle_command("open steam and chrome", a.AssistantState()) == "other"
    a._launch_configured_or_discovered_app.assert_called_once()


@pytest.mark.parametrize("phrase,intent", [
    ("open file report", "open_file"), ("open files", "open_files"),
    ("open this", "open_clipboard"), ("open folder work", "open_folder"),
    ("open steam", "open_app"), ("open browser", "open_app"),
])
def test_existing_parse(phrase, intent):
    assert a.parse_command(phrase).intent == intent


def test_launch_failure_continues(monkeypatch):
    monkeypatch.setattr(a, "app_candidates", lambda *args: iter([("path", ["bad"]), ("path", ["good"])]))
    launch = Mock(side_effect=[OSError("failed"), None])
    monkeypatch.setattr(a, "launch_app", launch)
    assert a.launch_known("vscode", "code", {}, "windows", a.AssistantState())
    assert launch.call_count == 2


def test_antigravity_fallback(monkeypatch):
    monkeypatch.setattr(a, "launch_known", lambda key, *args: key == "antigravity")
    assert a._launch_configured_or_discovered_app("antigravity ide", {}, "linux", a.AssistantState()) == (
        "Antigravity IDE isn't installed, opening Antigravity instead")


def test_mac_missing(monkeypatch):
    monkeypatch.setattr(a.subprocess, "run", Mock(return_value=Mock(returncode=1)))
    launch = Mock()
    monkeypatch.setattr(a, "launch_app", launch)
    assert not a.launch_known("antigravity", "gravity", {}, "macos", a.AssistantState())
    launch.assert_not_called()


def test_linux_chrome_order(monkeypatch):
    which = Mock(side_effect=lambda name: "/bin/" + name if name == "chromium" else None)
    monkeypatch.setattr(a.shutil, "which", which)
    assert next(a._builtin_candidates("chrome", "linux")) == ("path", ["/bin/chromium"])
    assert [call.args[0] for call in which.call_args_list] == ["google-chrome", "google-chrome-stable", "chromium"]


def test_check_no_launch(monkeypatch, capsys):
    monkeypatch.setattr(a, "app_candidates", lambda *args: iter([("path", ["/app"])]))
    monkeypatch.setattr(a, "launch_app", Mock(side_effect=AssertionError))
    assert a.check_apps({}, "linux") == 4
    assert capsys.readouterr().out.count("FOUND") == 4


def test_launch_arguments(monkeypatch):
    monkeypatch.setattr(a, "detect_os", lambda: "linux")
    popen = Mock(return_value=Mock(poll=lambda: 1))
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(a.time, "sleep", lambda _: None)
    with pytest.raises(OSError):
        a.launch_app(["/path with spaces/app"])
    assert popen.call_args.args == (["/path with spaces/app"],)
    assert "shell" not in popen.call_args.kwargs


def test_browser_default(monkeypatch):
    opened = Mock()
    monkeypatch.setattr(a, "open_url", opened)
    assert a.handle_command("open browser", a.AssistantState()) == "Opening Browser"
    opened.assert_called_once()


def test_config_missing_falls_back(monkeypatch):
    monkeypatch.setattr(a, "_builtin_candidates", lambda *args: iter([("path", ["good"])]))
    config = {"apps": {"vscode": {"windows": r"C:\\missing folder\\Code.exe"}}}
    assert list(a.app_candidates("vscode", config, "windows")) == [("path", ["good"])]


def test_mac_launch(monkeypatch):
    run = Mock(return_value=Mock(returncode=0))
    launch = Mock()
    monkeypatch.setattr(a.subprocess, "run", run)
    monkeypatch.setattr(a, "launch_app", launch)
    assert a.launch_known("antigravity", "gravity", {}, "macos", a.AssistantState())
    assert run.call_args.args[0] == ["open", "-Ra", "Antigravity"]
    assert launch.call_args.args[0] == ["open", "-a", "Antigravity"]


def test_flatpak_requires_installed(monkeypatch):
    monkeypatch.setattr(a.shutil, "which", lambda name: "/bin/flatpak" if name == "flatpak" else None)
    monkeypatch.setattr(a.subprocess, "run", Mock(return_value=Mock(returncode=1)))
    monkeypatch.setattr(a, "find_linux_desktop_entry", lambda *args: None)
    assert list(a._builtin_candidates("chrome", "linux")) == []


def test_file_command(monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(a, "find_files", lambda _: [Path("report.txt")])
    opened = Mock()
    monkeypatch.setattr(a, "open_path", opened)
    assert a.handle_command("open file report", a.AssistantState()) == "Opening report.txt"
    opened.assert_called_once()
