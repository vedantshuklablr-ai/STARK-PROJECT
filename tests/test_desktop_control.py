from pathlib import Path

from actions import AssistantState, handle_command
import desktop_control


def test_create_copy_delete_confirmation(tmp_path):
    state = AssistantState()
    source = tmp_path / "example.txt"
    dest = tmp_path / "copy.txt"
    assert "Created" in handle_command(f"create file {source}", state)
    source.write_text("hello", encoding="utf-8")
    assert handle_command(f"copy {source} to {dest}", state) == "Done."
    assert dest.read_text(encoding="utf-8") == "hello"
    assert "Confirm" in handle_command(f"delete {dest}", state)
    assert dest.exists()
    assert handle_command("cancel", state) == "Cancelled."
    assert dest.exists()
    handle_command(f"delete {dest}", state)
    assert handle_command("confirm", state) == "Done."
    assert not dest.exists()


def test_overwrite_requires_confirmation(tmp_path):
    src, dst = tmp_path / "a.txt", tmp_path / "b.txt"
    src.write_text("new")
    dst.write_text("old")
    state = AssistantState()
    assert "Confirm" in handle_command(f"copy {src} to {dst}", state)
    assert dst.read_text() == "old"
    handle_command("confirm", state)
    assert dst.read_text() == "new"


def test_create_python_question(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    (tmp_path / "Desktop").mkdir()
    state = AssistantState()
    assert handle_command("create a new Python file on my Desktop", state) == "What should I name it?"
    assert "Created" in handle_command("example", state)
    assert (tmp_path / "Desktop" / "example.py").exists()


def test_dry_run_delete(tmp_path):
    path = tmp_path / "keep.txt"
    path.touch()
    state = AssistantState(dry_run=True)
    handle_command(f"delete {path}", state)
    handle_command("confirm", state)
    assert path.exists()


def test_browser_search_and_keys(monkeypatch):
    opened, keys = [], []
    monkeypatch.setattr(desktop_control.webbrowser, "open", opened.append)
    monkeypatch.setattr(desktop_control, "_keys", lambda *args: keys.append(args))
    state = AssistantState()
    assert "Searching" in handle_command("open YouTube and search for Python tutorials", state)
    assert "python" in opened[0].lower()
    assert handle_command("next tab", state) == "Done."
    assert keys == [(0x11, 0x09)]


def test_typing_requires_confirmation(monkeypatch):
    typed = []
    monkeypatch.setattr(desktop_control, "_type_text", typed.append)
    state = AssistantState()
    assert "Confirm" in handle_command("type text Hello world", state)
    assert not typed
    handle_command("confirm", state)
    assert typed == ["Hello world"]
