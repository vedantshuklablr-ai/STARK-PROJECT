"""Explicit Windows desktop actions and file operations for JARVIS."""
from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any


def _path(value: str) -> Path:
    value = value.strip().strip('"')
    match = re.match(r"^(?:my |the )?(desktop|documents|downloads)(?:[\\/ ](.*))?$", value, re.I)
    if match:
        return Path.home() / match.group(1).capitalize() / (match.group(2) or "")
    path = Path(os.path.expandvars(value)).expanduser()
    return path if path.is_absolute() else Path(__file__).resolve().parent / path


def _keys(*keys: int) -> None:
    if os.name != "nt":
        raise OSError("Windows desktop control is unavailable")
    user32 = ctypes.windll.user32
    for key in keys:
        user32.keybd_event(key, 0, 0, 0)
    for key in reversed(keys):
        user32.keybd_event(key, 0, 2, 0)


def _click(x: int, y: int) -> None:
    if os.name != "nt":
        raise OSError("Windows desktop control is unavailable")
    api = ctypes.windll.user32
    if not api.SetCursorPos(x, y):
        raise OSError("Couldn't move the pointer")
    api.mouse_event(0x0002, 0, 0, 0, 0)
    api.mouse_event(0x0004, 0, 0, 0, 0)


def _type_text(text: str) -> None:
    if os.name != "nt":
        raise OSError("Windows desktop control is unavailable")
    from ctypes import wintypes
    class Keyboard(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("extra", ctypes.c_size_t)]
    class Mouse(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG),
                    ("data", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]
    class Payload(ctypes.Union):
        _fields_ = [("keyboard", Keyboard), ("mouse", Mouse)]
    class Input(ctypes.Structure):
        _fields_ = [("kind", wintypes.DWORD), ("payload", Payload)]
    encoded = text.encode("utf-16-le")
    send = ctypes.windll.user32.SendInput
    for i in range(0, len(encoded), 2):
        unit = int.from_bytes(encoded[i:i + 2], "little")
        events = (Input * 2)(
            Input(1, Payload(keyboard=Keyboard(0, unit, 4, 0, 0))),
            Input(1, Payload(keyboard=Keyboard(0, unit, 6, 0, 0))))
        if send(2, events, ctypes.sizeof(Input)) != 2:
            raise OSError("Windows prevented text input")


def _windows() -> list[tuple[int, str]]:
    if os.name != "nt":
        raise OSError("Windows desktop control is unavailable")
    from ctypes import wintypes
    api = ctypes.windll.user32
    api.IsWindowVisible.argtypes = [wintypes.HWND]
    api.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    api.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    found: list[tuple[int, str]] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    @callback_type
    def visit(hwnd, _):
        if api.IsWindowVisible(hwnd):
            length = api.GetWindowTextLengthW(hwnd)
            if length:
                title = ctypes.create_unicode_buffer(length + 1)
                api.GetWindowTextW(hwnd, title, length + 1)
                found.append((hwnd, title.value))
        return True
    api.EnumWindows(visit, 0)
    return found


def execute(text: str, state: Any) -> str | None:
    """Return None when this is not a desktop command."""
    raw = re.sub(r"^(?:(?:hey|ok|okay)\s+)?jarvis\b[ ,]*", "", text.strip(), flags=re.I)
    raw = re.sub(r"^(?:please|can you|could you)\s+", "", raw, flags=re.I).strip()
    low = raw.lower().rstrip(".!?")
    if low in ("confirm", "yes", "cancel", "no") and state.desktop_pending:
        operation = state.desktop_pending
        state.desktop_pending = None
        if low in ("cancel", "no"):
            return "Cancelled."
        if state.dry_run:
            return "Confirmed. Dry run only."
        try:
            kind, src, dst = operation
            if kind == "delete":
                shutil.rmtree(src) if src.is_dir() else src.unlink()
            elif kind == "copy":
                shutil.copy2(src, dst)
            elif kind in ("move", "rename"):
                os.replace(src, dst)
            elif kind == "close_window":
                from ctypes import wintypes
                api = ctypes.windll.user32
                if not api.IsWindow(wintypes.HWND(src)):
                    return "That window is already closed."
                api.PostMessageW(wintypes.HWND(src), 0x0010, 0, 0)
            elif kind == "key":
                _keys(src)
            elif kind == "click":
                _click(src, dst)
            elif kind == "type":
                _type_text(src)
            return "Done."
        except OSError as exc:
            return f"Couldn't complete the file operation. {exc}"

    if state.desktop_pending:
        state.desktop_pending = None

    if state.desktop_question:
        if low == "cancel":
            state.desktop_question = None
            return "Cancelled."
        kind, folder = state.desktop_question
        state.desktop_question = None
        if kind == "python":
            name = raw if raw.endswith(".py") else raw + ".py"
            raw = f"create file {Path(folder) / name}"
        else:
            raw = f"create {kind} {raw}"
        low = raw.lower()

    python_file = re.fullmatch(r"create (?:a |an )?(?:new )?python file(?: on (?:my |the )?(desktop|documents|downloads))?(?: (?:named|called) (.+))?", raw, re.I)
    if python_file:
        folder = (python_file.group(1) or "desktop").capitalize()
        name = python_file.group(2)
        if not name:
            state.desktop_question = ("python", str(Path.home() / folder))
            return "What should I name it?"
        name = name if name.endswith(".py") else name + ".py"
        raw = f"create file {Path.home() / folder / name}"

    search = re.fullmatch(r"(?:open )?(youtube|google)(?: and)? (?:search(?: for)?|look up) (.+)", raw, re.I)
    if search:
        site, query = search.groups()
        base = "https://www.youtube.com/results?search_query=" if site.lower() == "youtube" else "https://www.google.com/search?q="
        if not state.dry_run:
            webbrowser.open(base + urllib.parse.quote_plus(query))
        return f"Searching {site} for {query}."

    match = re.fullmatch(r"(delete|copy|move|rename)\s+(.+)", raw, re.I)
    if match:
        kind, rest = match.group(1).lower(), match.group(2)
        parts = re.split(r"\s+(?:to|into|as)\s+", rest, maxsplit=1, flags=re.I)
        src = _path(parts[0])
        if not src.exists():
            return "I couldn't find that item."
        if kind != "delete" and len(parts) != 2:
            return "Where should I put it?"
        dst = _path(parts[1]) if len(parts) == 2 else src
        if dst.is_dir() and kind in ("copy", "move"):
            dst = dst / src.name
        if src == dst and kind != "delete":
            return "The source and destination are the same."
        if kind == "delete" or dst.exists():
            state.desktop_pending = (kind, src, dst)
            return f"Confirm {kind} of {src.name}" + (" and overwrite the destination?" if kind != "delete" else "?")
        if state.dry_run:
            return f"Would {kind} {src.name}."
        try:
            if kind == "copy":
                shutil.copytree(src, dst) if src.is_dir() else shutil.copy2(src, dst)
            else:
                shutil.move(str(src), str(dst))
            return "Done."
        except OSError as exc:
            return f"Couldn't complete the file operation. {exc}"

    match = re.fullmatch(r"create (?:a |an )?(?:(?:new )?)(file|folder)(?: (?:named|called))?\s*(.*)", raw, re.I)
    if match:
        if not match.group(2).strip():
            state.desktop_question = (match.group(1), "")
            return "What should I name it?"
        dest = _path(match.group(2))
        if dest.exists():
            return "That item already exists."
        if state.dry_run:
            return f"Would create {dest.name}."
        try:
            dest.mkdir() if match.group(1).lower() == "folder" else dest.touch(exist_ok=False)
            return f"Created {dest.name}."
        except OSError as exc:
            return f"Couldn't create it. {exc}"

    if os.name != "nt":
        return None
    try:
        typing = re.fullmatch(r"type (?:text )?(.+)", raw, re.I)
        if typing:
            state.desktop_pending = ("type", typing.group(1), None)
            return "Confirm typing into the focused field?"
        utilities = {"open settings": ["explorer.exe", "ms-settings:"],
                     "open file explorer": ["explorer.exe"],
                     "open task manager": ["taskmgr.exe"]}
        if low in utilities:
            if not state.dry_run:
                subprocess.Popen(utilities[low])
            return "Opening " + low.removeprefix("open ") + "."
        shortcuts = {"next tab": (0x11, 0x09), "previous tab": (0x11, 0x10, 0x09),
                     "next browser tab": (0x11, 0x09), "previous browser tab": (0x11, 0x10, 0x09),
                     "new browser tab": (0x11, 0x54), "switch windows": (0x12, 0x09),
                     "new tab": (0x11, 0x54), "close tab": (0x11, 0x57),
                     "lock laptop": (0x5B, 0x4C), "lock computer": (0x5B, 0x4C),
                     "take a screenshot": (0x5B, 0x10, 0x53),
                     "turn up the volume": (0xAF,), "turn down the volume": (0xAE,),
                     "mute volume": (0xAD,)}
        if low in shortcuts:
            if not state.dry_run:
                _keys(*shortcuts[low])
            return "Done."
        click = re.fullmatch(r"click (?:at )?(\d+)(?:\s*,\s*|\s+)(\d+)", low)
        if click:
            state.desktop_pending = ("click", int(click.group(1)), int(click.group(2)))
            return "Confirm clicking at those coordinates?"
        key_names = {"enter": 0x0D, "escape": 0x1B, "tab": 0x09, "backspace": 0x08,
                     "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27}
        key = re.fullmatch(r"press (?:the )?(\w+)(?: key)?", low)
        if key and key.group(1) in key_names:
            if key.group(1) == "enter":
                state.desktop_pending = ("key", key_names["enter"], None)
                return "Confirm pressing Enter?"
            if not state.dry_run:
                _keys(key_names[key.group(1)])
            return "Key pressed."
        match = re.fullmatch(r"(switch to|close) (.+)", low)
        if match:
            matches = [(hwnd, title) for hwnd, title in _windows() if match.group(2) in title.lower()]
            if len(matches) != 1:
                return "I couldn't identify a unique window."
            hwnd, title = matches[0]
            if not state.dry_run:
                from ctypes import wintypes
                api = ctypes.windll.user32
                if match.group(1) == "close":
                    state.desktop_pending = ("close_window", hwnd, None)
                    return f"Confirm closing {title}?"
                api.ShowWindow(wintypes.HWND(hwnd), 9)
                if not api.SetForegroundWindow(wintypes.HWND(hwnd)):
                    return "Windows prevented switching to that window."
            return "Switching to " + title + "."
    except OSError as exc:
        return f"Desktop action failed. {exc}"
    return None
