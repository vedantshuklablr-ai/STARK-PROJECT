"""Command parsing, clipboard resolution, filesystem lookup, and launching for JARVIS."""

from __future__ import annotations

import json
import os
import platform
import random
import re
import shlex
import shutil
import subprocess
import time
import sys
import urllib.parse
import urllib.request
import webbrowser
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Literal, Optional

import pyperclip

OSName = Literal["windows", "macos", "linux"]
ClipboardKindFilter = Literal["any", "link", "file", "folder"]
IntentType = Literal[
    "open_clipboard",
    "open_files",
    "open_folder",
    "open_file",
    "open_app",
    "terminal_text",
    "open_project",
    "find_item",
    "check_apps",
    "open_website",
    "web_search",
    "time_query",
    "date_query",
    "system_status",
    "greeting",
    "wellbeing",
    "hearing_check",
    "identity",
    "help",
    "thanks",
    "joke",
    "wake_ping",
    "unknown",
]

FILLER_WORDS: frozenset[str] = frozenset({"a", "an", "the", "my", "please", "up", "for"})
WAKE_PREFIXES: tuple[tuple[str, ...], ...] = (
    ("hey", "jarvis"),
    ("ok", "jarvis"),
    ("okay", "jarvis"),
    ("hi", "jarvis"),
    ("jarvis",),
)
SEARCH_FOLDERS: tuple[str, ...] = (
    "Desktop",
    "Documents",
    "Downloads",
    "Pictures",
    "Music",
    "Videos",
)
FILE_SEARCH_FOLDERS: tuple[str, ...] = ("Desktop", "Documents", "Downloads")
MAX_FILE_RESULTS: int = 200
MAX_FOLDER_DEPTH: int = 3
MAX_CLIPBOARD_LENGTH: int = 2000
MAX_CLIPBOARD_LINES: int = 5
CLIPBOARD_SKIP_LINES: frozenset[str] = frozenset(
    {"x-special/nautilus-clipboard", "copy", "cut"}
)
REFUSED_CLIPBOARD_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".exe",
        ".com",
        ".bat",
        ".cmd",
        ".msi",
        ".msp",
        ".ps1",
        ".psm1",
        ".vbs",
        ".vbe",
        ".js",
        ".jse",
        ".wsf",
        ".wsh",
        ".hta",
        ".scr",
        ".lnk",
        ".url",
        ".reg",
        ".jar",
        ".dll",
        ".sh",
        ".bash",
        ".command",
        ".desktop",
        ".appimage",
        ".run",
        ".bin",
        ".pkg",
    }
)
CLIPBOARD_PHRASE_FILTERS: dict[tuple[str, ...], ClipboardKindFilter] = {
    ("open", "this"): "any",
    ("open", "that"): "any",
    ("open", "it"): "any",
    ("open", "copied"): "any",
    ("open", "clipboard"): "any",
    ("open", "what", "i", "copied"): "any",
    ("open", "link"): "link",
    ("open", "url"): "link",
    ("open", "this", "link"): "link",
    ("open", "this", "url"): "link",
    ("open", "this", "website"): "link",
    ("open", "this", "page"): "link",
    ("open", "that", "link"): "link",
    ("open", "that", "url"): "link",
    ("open", "that", "website"): "link",
    ("open", "that", "page"): "link",
    ("open", "copied", "link"): "link",
    ("open", "copied", "url"): "link",
    ("open", "copied", "website"): "link",
    ("open", "copied", "page"): "link",
    ("open", "this", "file"): "file",
    ("open", "that", "file"): "file",
    ("open", "copied", "file"): "file",
    ("open", "this", "folder"): "folder",
    ("open", "that", "folder"): "folder",
    ("open", "copied", "folder"): "folder",
}
DESKTOP_FIELD_CODES: frozenset[str] = frozenset(
    {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m"}
)
CHOICE_MAP: dict[str, int] = {
    "1": 0,
    "one": 0,
    "first": 0,
    "2": 1,
    "two": 1,
    "second": 1,
    "3": 2,
    "three": 2,
    "third": 2,
}
JOKES: tuple[str, ...] = (
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "There are 10 types of people in the world: those who understand binary, and those who don't.",
    "I would tell you a UDP joke, but you might not get it.",
)
DEFAULT_CONFIG_PATH: Path = Path(__file__).resolve().parent / "config.json"


@dataclass
class AssistantState:
    """Explicit mutable session state passed between commands."""

    pending_choices: list[Path] = field(default_factory=list)
    last_target: Optional[dict[str, str]] = None
    dry_run: bool = False
    desktop_pending: Any = None
    desktop_question: Any = None
    awaiting_speech: bool = False
    event_sink: Optional[Callable[[str], None]] = None


@dataclass(frozen=True)
class ParsedCommand:
    """Structured representation of a normalized voice command."""

    intent: IntentType
    target: str = ""
    kind_filter: ClipboardKindFilter = "any"


def detect_os() -> OSName:
    """Return 'windows', 'macos', or 'linux' based on platform.system()."""
    system = platform.system().lower()
    if system == "windows":
        return "windows"
    if system == "darwin":
        return "macos"
    return "linux"


def _strip_edge_punctuation(text: str) -> str:
    """Remove punctuation while keeping internal dots, hyphens, and underscores."""
    cleaned = re.sub(r"[^\w\s.\-]", " ", text)
    cleaned = re.sub(r"(?<!\w)[.\-]+|[.\-]+(?!\w)", " ", cleaned)
    return cleaned


def normalize_text(text: str) -> list[str]:
    """Lowercase text, strip punctuation, and drop configured filler words."""
    cleaned = _strip_edge_punctuation(text.lower())
    return [tok for tok in cleaned.split() if tok and tok not in FILLER_WORDS]


def strip_wake_words(tokens: list[str]) -> tuple[list[str], bool]:
    """Strip a leading wake phrase like 'jarvis' or 'hey jarvis' from tokens."""
    for prefix in WAKE_PREFIXES:
        size = len(prefix)
        if len(tokens) >= size and tuple(tokens[:size]) == prefix:
            return tokens[size:], True
    return tokens, False


def parse_command(text: str) -> ParsedCommand:
    # Preserve punctuation in filenames and paths before normalizing speech.
    raw = re.sub(r"^(?:(?:hey|ok|okay|hi)\s+)?jarvis\b[\s,]*", "", text.strip(), flags=re.I)
    raw = re.sub(r"^please\s+|\s+please[.!?]?$", "", raw, flags=re.I).strip()
    raw = re.sub(r"^(?:can|could|would) you\s+(?:please\s+)?", "", raw, flags=re.I)
    if re.match(r"^(?:cd\b|(?:python(?:3|\.exe)?|py)\s|[.\\/].*python(?:\.exe)?\s)", raw, re.I):
        return ParsedCommand(intent="terminal_text")
    if re.fullmatch(r"(?:open|launch|start)\s+(?:my|the|this|current)\s+project\s+(?:in|with)\s+(?:vs\s*code|visual studio code|code)", raw, re.I):
        return ParsedCommand(intent="open_project")
    match = re.match(r"^(?:find|locate|search for)\s+(?:(?:my|the)\s+)?(?:(?:file|folder)\s+)?(.+)$", raw, re.I)
    if match:
        return ParsedCommand(intent="find_item", target=match.group(1).strip().strip('"'))
    match = re.match(r"^open\s+(?:(?:my|the)\s+)?(file|folder)\s+(.+)$", raw, re.I)
    if match:
        return ParsedCommand(intent="open_" + match.group(1).lower(), target=match.group(2).strip().strip('"'))
    if re.match(r"^(?:launch|start)\s+", raw, re.I):
        text = re.sub(r"^(?:launch|start)\s+", "open ", raw, flags=re.I)
    else:
        text = raw
    site = re.match(r"^(?:open\s+(?:website|site)|go\s+to)\s+(.+)$", text, re.I)
    if site:
        return ParsedCommand(intent="open_website", target=site.group(1).strip())
    named_site = re.fullmatch(r"open\s+(?:the\s+)?(youtube|github|chatgpt)", text, re.I)
    if named_site:
        return ParsedCommand(intent="open_website", target={
            "youtube": "https://youtube.com", "github": "https://github.com",
            "chatgpt": "https://chatgpt.com",
        }[named_site.group(1).lower()])
    """Parse raw text into a structured ParsedCommand without executing any side effects."""
    raw_tokens = normalize_text(text.replace(",", " then "))
    if not raw_tokens:
        return ParsedCommand(intent="unknown")

    tokens, had_wake = strip_wake_words(raw_tokens)
    if not tokens:
        return ParsedCommand(intent="wake_ping") if had_wake else ParsedCommand(intent="unknown")

    token_tuple = tuple(tokens)
    if token_tuple in CLIPBOARD_PHRASE_FILTERS:
        return ParsedCommand(
            intent="open_clipboard",
            kind_filter=CLIPBOARD_PHRASE_FILTERS[token_tuple],
        )

    joined = " ".join(tokens)
    if joined == "check apps":
        return ParsedCommand(intent="check_apps")

    # Rules 1-4 in strict priority order
    if tokens == ["open", "files"]:
        return ParsedCommand(intent="open_files")

    if len(tokens) >= 3 and tokens[0] == "open" and tokens[1] == "folder":
        return ParsedCommand(intent="open_folder", target=" ".join(tokens[2:]))

    if len(tokens) >= 3 and tokens[0] == "open" and tokens[1] == "file":
        return ParsedCommand(intent="open_file", target=" ".join(tokens[2:]))

    if len(tokens) >= 3 and tokens[0] == "open" and tokens[1] in ("website", "site"):
        return ParsedCommand(intent="open_website", target=" ".join(tokens[2:]))

    if len(tokens) >= 2 and tokens[0] == "open":
        return ParsedCommand(intent="open_app", target=" ".join(tokens[1:]))

    # Web search & website navigation
    if len(tokens) >= 3 and tokens[:2] == ["go", "to"]:
        return ParsedCommand(intent="open_website", target=" ".join(tokens[2:]))

    if len(tokens) >= 3 and tokens[:2] == ["search", "google"]:
        return ParsedCommand(intent="web_search", target=" ".join(tokens[2:]))

    if len(tokens) >= 2 and tokens[0] in ("search", "google", "look"):
        return ParsedCommand(intent="web_search", target=" ".join(tokens[1:]))

    # Conversational & utility responses
    if joined in ("what time is it", "tell me time", "current time", "whats time", "time"):
        return ParsedCommand(intent="time_query")

    if joined in ("what is date", "what date is it", "todays date", "what day is it", "date", "day"):
        return ParsedCommand(intent="date_query")

    if joined in ("system status", "system info", "disk space", "check system", "status"):
        return ParsedCommand(intent="system_status")

    if joined in ("can you hear me", "do you hear me", "are you listening", "test"):
        return ParsedCommand(intent="hearing_check")

    if joined in ("how are you", "how are you doing", "hows it going", "are you there", "you there"):
        return ParsedCommand(intent="wellbeing")

    if joined in ("who are you", "what is your name", "whats your name"):
        return ParsedCommand(intent="identity")

    if joined in ("help", "what can you do", "commands"):
        return ParsedCommand(intent="help")

    if joined in ("thank you", "thanks"):
        return ParsedCommand(intent="thanks")

    if joined in ("tell me joke", "joke", "say joke"):
        return ParsedCommand(intent="joke")

    if tokens[0] in ("hello", "hi", "hey") or joined in (
        "good morning",
        "good afternoon",
        "good evening",
    ):
        return ParsedCommand(intent="greeting", target=joined)

    return ParsedCommand(intent="unknown", target=joined)


def parse_choice(text: str) -> int | Literal["cancel"] | None:
    """Parse a user selection ('1'-'3', 'one'-'third', or 'cancel') into a 0-based index."""
    cleaned = _strip_edge_punctuation(text.lower())
    tokens = cleaned.split()
    if not tokens:
        return None
    if "cancel" in tokens:
        return "cancel"
    for token in tokens:
        if token in CHOICE_MAP:
            return CHOICE_MAP[token]
    return None


def parse_command_string(command: str, os_name: OSName) -> list[str]:
    """Split a command string into an argument list with shlex and expand env/home paths."""
    if os_name == "windows":
        raw_parts = shlex.split(command, posix=False)
        parts: list[str] = []
        for part in raw_parts:
            if len(part) >= 2 and part[0] == part[-1] and part[0] in ('"', "'"):
                part = part[1:-1]
            parts.append(part)
    else:
        parts = shlex.split(command, posix=True)
    return [os.path.expanduser(os.path.expandvars(part)) for part in parts if part]


def load_config(config_path: Optional[Path] = None) -> dict[str, Any]:
    """Load config.json fresh on each call; warn and return {} if missing or invalid."""
    path = config_path or DEFAULT_CONFIG_PATH
    try:
        raw_text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"[WARN] Config file not found at {path}; continuing with empty config.")
        return {}
    except OSError as exc:
        print(f"[WARN] Could not read config file {path}: {exc}; continuing with empty config.")
        return {}

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        print(f"[WARN] Invalid JSON in {path}: {exc}; continuing with empty config.")
        return {}

    if not isinstance(data, dict):
        print(f"[WARN] Config root in {path} must be a JSON object; continuing with empty config.")
        return {}

    return {str(k).strip().lower(): v for k, v in data.items()}


def open_path(path: Path, os_name: Optional[OSName] = None, *, dry_run: bool = False) -> None:
    """Open a file or directory using the OS default application without a shell."""
    if dry_run:
        label = path.name or str(path)
        print(f"[ACTION] (dry-run) would open {label}")
        return
    active_os = os_name or detect_os()
    if active_os == "windows":
        os.startfile(str(path))  # type: ignore[attr-defined]
        return
    if active_os == "macos":
        subprocess.Popen(["open", str(path)])
        return
    subprocess.Popen(["xdg-open", str(path)])


def open_url(url: str, *, dry_run: bool = False) -> None:
    """Open an HTTP/HTTPS web URL in the default browser (never os.startfile)."""
    if dry_run:
        label = urllib.parse.urlparse(url).netloc or url
        print(f"[ACTION] (dry-run) would open {label}")
        return
    webbrowser.open(url)


def launch_app(
    args: list[str],
    *,
    label: str = "",
    dry_run: bool = False,
    shortcut_path: Optional[Path] = None,
) -> None:
    """Launch an application argument list or Windows shortcut without a shell."""
    resolved_label = label or (shortcut_path.stem if shortcut_path else (Path(args[0]).name if args else ""))
    if dry_run:
        print(f"[ACTION] (dry-run) would open {resolved_label}")
        return
    if shortcut_path is not None:
        target = resolve_shortcut(shortcut_path)
        args = [str(target)] if target else ["explorer.exe", str(shortcut_path)]
    if not args:
        raise FileNotFoundError("Empty command argument list")
    options: dict[str, Any] = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if detect_os() == "windows":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        if Path(args[0]).suffix.lower() in (".cmd", ".bat"):
            flags |= subprocess.CREATE_NO_WINDOW
        options["creationflags"] = flags
    else:
        options["start_new_session"] = True
    process = subprocess.Popen(args, **options)
    time.sleep(0.8)
    if process.poll() not in (None, 0):
        raise OSError("Application exited unsuccessfully")


def resolve_shortcut(path: Path) -> Optional[Path]:
    """Resolve a Windows shortcut when the optional COM package is available."""
    try:
        from win32com.client import Dispatch
        shortcut = Dispatch("WScript.Shell").CreateShortcut(str(path))
        if shortcut.Arguments:
            return None
        target = Path(shortcut.TargetPath)
        return target if target.is_file() else None
    except Exception as exc:
        print(f"[DEBUG] Cannot resolve shortcut: {exc}")
        return None


def _emit_privacy_log(state: AssistantState, message: str) -> None:
    """Send a privacy-safe event message (no full paths or clipboard secrets) to sink."""
    if state.event_sink is not None:
        state.event_sink(message)


def _safe_is_dir(path: Path) -> bool:
    """Return True if path is an accessible directory, False on OSError."""
    try:
        return path.is_dir()
    except OSError:
        return False


def _bfs_find_folder(roots: list[Path], query: str, max_depth: int) -> Optional[Path]:
    """Breadth-first search for a folder matching query (exact match preferred over partial)."""
    queue: deque[tuple[Path, int]] = deque()
    seen: set[Path] = set()
    first_partial: Optional[Path] = None

    for root in roots:
        if not _safe_is_dir(root):
            continue
        name_lower = root.name.lower()
        if name_lower == query:
            return root
        if first_partial is None and query in name_lower:
            first_partial = root
        queue.append((root, 0))
        seen.add(root)

    while queue:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        try:
            with os.scandir(current) as entries:
                subdirs = sorted(
                    (Path(entry.path) for entry in entries if entry.is_dir(follow_symlinks=False)),
                    key=lambda p: p.name.lower(),
                )
        except OSError:
            continue

        for subdir in subdirs:
            if subdir.name.startswith(".") or subdir in seen:
                continue
            seen.add(subdir)
            name_lower = subdir.name.lower()
            if name_lower == query:
                return subdir
            if first_partial is None and query in name_lower:
                first_partial = subdir
            queue.append((subdir, depth + 1))

    return first_partial


def find_folder(query: str, home: Optional[Path] = None) -> Optional[Path]:
    """Find a folder in standard user folders first, then home, up to max depth 3."""
    base_home = home or Path.home()
    normalized_query = query.lower().strip()
    priority_roots = [base_home / name for name in SEARCH_FOLDERS if _safe_is_dir(base_home / name)]

    match = _bfs_find_folder(priority_roots, normalized_query, MAX_FOLDER_DEPTH)
    if match is not None:
        return match

    return _bfs_find_folder([base_home], normalized_query, MAX_FOLDER_DEPTH)


def _collect_matching_files(
    directory: Path,
    query: str,
    results: list[Path],
    limit: int,
) -> None:
    """Recursively collect non-hidden files matching query via pathlib up to limit."""
    if len(results) >= limit:
        return
    try:
        entries = sorted(directory.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return

    subdirs: list[Path] = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            if entry.is_symlink():
                continue
            if entry.is_file():
                if query in entry.name.lower():
                    results.append(entry)
                    if len(results) >= limit:
                        return
            elif entry.is_dir():
                subdirs.append(entry)
        except OSError:
            continue

    for subdir in subdirs:
        if len(results) >= limit:
            return
        _collect_matching_files(subdir, query, results, limit)


def find_files(
    query: str,
    home: Optional[Path] = None,
    limit: int = MAX_FILE_RESULTS,
) -> list[Path]:
    """Search Desktop, Documents, and Downloads recursively for matching files."""
    base_home = home or Path.home()
    normalized_query = query.lower().strip()
    results: list[Path] = []

    for folder_name in FILE_SEARCH_FOLDERS:
        root = base_home / folder_name
        if _safe_is_dir(root):
            _collect_matching_files(root, normalized_query, results, limit)
        if len(results) >= limit:
            break

    results.sort(
        key=lambda p: (
            0 if normalized_query in (p.stem.lower(), p.name.lower()) else 1,
            len(p.name),
            p.name.lower(),
        )
    )
    return results


def find_project_items(query: str) -> list[Path]:
    """Search the current JARVIS project, omitting generated directories."""
    root = Path(__file__).resolve().parent
    matches: list[Path] = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if not name.startswith(".")
                   and name not in {"__pycache__", "node_modules", "venv"}]
        for name in [*dirs, *files]:
            if query.casefold() in name.casefold():
                matches.append(Path(directory) / name)
        if len(matches) >= 200:
            break
    return sorted(matches[:200], key=lambda p: (p.name.casefold() != query.casefold(), len(p.parts), str(p)))


def _lookup_config_command(
    app_query: str,
    config: dict[str, Any],
    os_name: OSName,
) -> Optional[tuple[str, str]]:
    """Return (matched_key, command_str) from config via exact then partial match."""
    matched_key: Optional[str] = None
    if app_query in config:
        matched_key = app_query
    else:
        for key in config:
            if app_query in key:
                matched_key = key
                break
        if matched_key is None:
            for key in config:
                if len(key) >= 3 and key in app_query:
                    matched_key = key
                    break

    if matched_key is None:
        return None

    value = config[matched_key]
    if isinstance(value, str):
        return (matched_key, value) if value.strip() else None
    if isinstance(value, dict):
        os_cmd = value.get(os_name)
        if isinstance(os_cmd, str) and os_cmd.strip():
            return (matched_key, os_cmd)
    return None


def find_windows_shortcut(app_query: str, dirs: Optional[list[Path]] = None) -> Optional[Path]:
    """Search Windows Start Menu directories for a matching .lnk file."""
    if dirs is None:
        dirs = []
        program_data = os.environ.get("ProgramData", r"C:\ProgramData")
        dirs.append(Path(program_data) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        app_data = os.environ.get("APPDATA")
        if app_data:
            dirs.append(Path(app_data) / "Microsoft" / "Windows" / "Start Menu" / "Programs")

    partial: Optional[Path] = None
    for root in dirs:
        if not _safe_is_dir(root):
            continue
        try:
            candidates = sorted(root.rglob("*.lnk"), key=lambda p: p.name.lower())
        except OSError:
            continue
        for candidate in candidates:
            stem_lower = candidate.stem.lower()
            if stem_lower == app_query:
                return candidate
            if partial is None and app_query in stem_lower:
                partial = candidate
    return partial


def find_macos_app(app_query: str, dirs: Optional[list[Path]] = None) -> Optional[Path]:
    """Search macOS Applications directories for a matching .app bundle."""
    if dirs is None:
        dirs = [Path("/Applications"), Path.home() / "Applications"]

    partial: Optional[Path] = None
    for root in dirs:
        if not _safe_is_dir(root):
            continue
        queue: deque[tuple[Path, int]] = deque([(root, 0)])
        while queue:
            current, depth = queue.popleft()
            try:
                entries = sorted(current.iterdir(), key=lambda p: p.name.lower())
            except OSError:
                continue
            for entry in entries:
                if entry.name.startswith(".") or not _safe_is_dir(entry):
                    continue
                if entry.suffix.lower() == ".app":
                    stem_lower = entry.stem.lower()
                    if stem_lower == app_query:
                        return entry
                    if partial is None and app_query in stem_lower:
                        partial = entry
                elif depth < 1:
                    queue.append((entry, depth + 1))
    return partial


def parse_desktop_file(path: Path) -> Optional[tuple[str, str]]:
    """Return (Name, Exec) from a .desktop [Desktop Entry] section, or None if hidden."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    in_entry = False
    name: Optional[str] = None
    exec_line: Optional[str] = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            if in_entry:
                break
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key in ("Hidden", "NoDisplay") and value.lower() == "true":
            return None
        if key == "Name" and name is None:
            name = value
        elif key == "Exec" and exec_line is None:
            exec_line = value

    if not exec_line:
        return None
    return (name or path.stem, exec_line)


def parse_desktop_exec(exec_line: str) -> list[str]:
    """Parse a .desktop Exec value with shlex, removing freedesktop field codes."""
    tokens = shlex.split(exec_line, posix=True)
    cleaned: list[str] = []
    for token in tokens:
        if token in DESKTOP_FIELD_CODES:
            continue
        cleaned.append(token.replace("%%", "%"))
    return cleaned


def find_linux_desktop_entry(
    app_query: str,
    dirs: Optional[list[Path]] = None,
) -> Optional[tuple[Path, str, str]]:
    """Search Linux application directories for a matching .desktop entry."""
    if dirs is None:
        dirs = [
            Path("/usr/share/applications"),
            Path.home() / ".local" / "share" / "applications",
        ]

    partial: Optional[tuple[Path, str, str]] = None
    for root in dirs:
        if not _safe_is_dir(root):
            continue
        try:
            files = sorted(root.rglob("*.desktop"), key=lambda p: p.name.lower())
        except OSError:
            continue
        for desktop_file in files:
            parsed = parse_desktop_file(desktop_file)
            if parsed is None:
                continue
            display_name, exec_line = parsed
            name_lower = display_name.lower()
            stem_lower = desktop_file.stem.lower()
            if app_query in (name_lower, stem_lower):
                return (desktop_file, display_name, exec_line)
            if partial is None and (app_query in name_lower or app_query in stem_lower):
                partial = (desktop_file, display_name, exec_line)
    return partial


def _format_display_name(raw_name: str) -> str:
    """Format an app or folder name for spoken error messages."""
    return " ".join(part.capitalize() for part in raw_name.split())


def _is_refused_executable(path: Path) -> bool:
    """Return True if path has an executable/script extension or is a .app bundle dir."""
    if path.suffix.lower() in REFUSED_CLIPBOARD_EXTENSIONS:
        return True
    try:
        if path.is_dir() and path.name.lower().endswith(".app"):
            return True
    except OSError:
        return True
    return False


def _strip_matching_quotes(text: str) -> str:
    """Strip surrounding whitespace and one pair of matching single/double quotes."""
    trimmed = text.strip()
    if len(trimmed) >= 2 and trimmed[0] == trimmed[-1] and trimmed[0] in ('"', "'"):
        return trimmed[1:-1].strip()
    return trimmed


def _is_windows_drive_path(text: str) -> bool:
    """Return True if text starts with a drive letter like 'C:\\' or 'C:/'."""
    return len(text) >= 3 and text[0].isalpha() and text[1] == ":" and text[2] in ("\\", "/")


def parse_clipboard_line(
    raw_line: str,
) -> tuple[Literal["ok", "refused", "invalid"], Optional[dict[str, str]]]:
    """Parse a single clipboard line into a validated target dict, refused status, or invalid."""
    cand = _strip_matching_quotes(raw_line)
    if not cand or any(ch in cand for ch in ("\x00", "\r", "\n")):
        return ("invalid", None)

    lower = cand.lower()

    # 1. HTTP/HTTPS or www. URL
    if lower.startswith(("http://", "https://", "www.")):
        if any(ch.isspace() for ch in cand):
            return ("invalid", None)
        url = f"https://{cand}" if lower.startswith("www.") else cand
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return ("ok", {"kind": "link", "label": parsed.netloc, "value": url})
        return ("invalid", None)

    # 2. Local file:// URI
    if lower.startswith("file://"):
        parsed = urllib.parse.urlparse(cand)
        if parsed.netloc.lower() not in ("", "localhost"):
            return ("invalid", None)
        local_path_str = urllib.request.url2pathname(urllib.parse.unquote(parsed.path))
        if not local_path_str:
            return ("invalid", None)
        cand = local_path_str
        lower = cand.lower()

    # 3. Reject any non-local URI scheme (e.g. javascript:, ms-msdt:, steam:, data:)
    if ":" in cand and not _is_windows_drive_path(cand):
        return ("invalid", None)

    # 4. Path must be absolute or start with ~ (expanduser only; no env var expansion)
    is_tilde = cand == "~" or cand.startswith(("~/", "~\\"))
    path_obj = Path(cand)
    if not (is_tilde or path_obj.is_absolute()):
        return ("invalid", None)

    try:
        expanded = path_obj.expanduser()
        if not expanded.exists():
            return ("invalid", None)
        resolved = expanded.resolve()
    except OSError:
        return ("invalid", None)

    if _is_refused_executable(resolved):
        return ("refused", None)

    try:
        if resolved.is_dir():
            label = resolved.name or str(resolved)
            return ("ok", {"kind": "folder", "label": label, "value": str(resolved)})
        if resolved.is_file():
            return ("ok", {"kind": "file", "label": resolved.name, "value": str(resolved)})
    except OSError:
        return ("invalid", None)

    return ("invalid", None)


def _matches_kind_filter(target: dict[str, str], kind_filter: ClipboardKindFilter) -> bool:
    """Return True if parsed target matches the requested clipboard kind filter."""
    if kind_filter == "any":
        return True
    return target["kind"] == kind_filter


def _open_resolved_target(
    target: dict[str, str],
    state: AssistantState,
    os_name: OSName,
) -> str:
    """Open a validated URL, file, or folder target and update state.last_target."""
    kind = target["kind"]
    label = target["label"]
    value = target["value"]

    try:
        if kind == "app":
            return _launch_configured_or_discovered_app(value, load_config(), os_name, state)
        if kind == "link":
            print(f"[ACTION] Opening link: {value}")
            open_url(value, dry_run=state.dry_run)
            state.last_target = dict(target)
            _emit_privacy_log(state, f"Opened link {label}")
            return f"Opening {label}"

        path_obj = Path(value)
        if not path_obj.exists():
            return "That file no longer exists."

        if kind == "folder":
            print(f"[ACTION] Opening folder: {value}")
            open_path(path_obj, os_name, dry_run=state.dry_run)
            state.last_target = dict(target)
            _emit_privacy_log(state, f"Opened folder {label}")
            return f"Opening folder {label}"

        print(f"[ACTION] Opening file: {value}")
        open_path(path_obj, os_name, dry_run=state.dry_run)
        state.last_target = dict(target)
        _emit_privacy_log(state, f"Opened file {label}")
        return f"Opening {label}"
    except FileNotFoundError:
        return "That file no longer exists."
    except (PermissionError, OSError):
        return "I couldn't open that."


def _handle_open_clipboard(
    kind_filter: ClipboardKindFilter,
    state: AssistantState,
    os_name: OSName,
) -> str:
    """Resolve and open a link, file, or folder from the local clipboard or last_target."""
    try:
        raw_clip = pyperclip.paste()
    except Exception:
        _emit_privacy_log(state, "Clipboard read failed")
        return "I can't read the clipboard"

    matched_target: Optional[dict[str, str]] = None
    if isinstance(raw_clip, str) and len(raw_clip) <= MAX_CLIPBOARD_LENGTH:
        non_empty = [line.strip() for line in raw_clip.splitlines() if line.strip()]
        for line in non_empty[:MAX_CLIPBOARD_LINES]:
            if line.lower() in CLIPBOARD_SKIP_LINES:
                continue
            status, candidate = parse_clipboard_line(line)
            if status == "refused":
                _emit_privacy_log(state, "Refused executable file from clipboard")
                return "I won't open executable files from the clipboard."
            if status == "ok" and candidate is not None and _matches_kind_filter(candidate, kind_filter):
                matched_target = candidate
                break

    if matched_target is not None:
        return _open_resolved_target(matched_target, state, os_name)

    # Privacy: never print, speak, or log raw clipboard contents when nothing valid matched.
    print("[INFO] clipboard had no openable link or path")
    _emit_privacy_log(state, "clipboard had no openable link or path")

    if state.last_target is not None and _matches_kind_filter(state.last_target, kind_filter):
        return _open_resolved_target(state.last_target, state, os_name)

    return "Copy a link or file path first, then say open this."


APP_NAMES = {"vscode": "VS Code", "chrome": "Chrome", "antigravity": "Antigravity",
             "antigravity-ide": "Antigravity IDE"}
APP_ALIASES = {
    "vscode": ("vs code", "v s code", "vscode", "visual studio code", "code", "code editor"),
    "chrome": ("chrome", "google chrome", "chrome browser", "crome"),
    "antigravity": ("antigravity", "anti gravity", "anti-gravity", "gravity", "antigravity app"),
    "antigravity-ide": ("antigravity ide", "anti gravity ide", "antigravity editor", "anti gravity editor"),
}


def app_key(name: str, config: dict[str, Any]) -> Optional[str]:
    words = " ".join(normalize_text(name)).replace("i d e", "ide")
    compact = re.sub(r"[\s-]", "", words)
    for key, aliases in APP_ALIASES.items():
        if any(compact == re.sub(r"[\s-]", "", alias) for alias in aliases):
            if key == "antigravity" and words.replace("-", " ") in ("antigravity", "anti gravity", "gravity"):
                return "antigravity-ide" if config.get("settings", {}).get("antigravity_default") == "ide" else key
            return key
    return None


def app_config(config: dict[str, Any]) -> dict[str, Any]:
    return config.get("apps", config)


def _config_candidates(key: str, config: dict[str, Any], os_name: OSName):
    value = app_config(config).get(key)
    if isinstance(value, dict):
        value = value.get(os_name)
    for item in value if isinstance(value, list) else [value]:
        if not isinstance(item, str) or not item.strip():
            continue
        expanded = os.path.expanduser(os.path.expandvars(item.strip().strip('"')))
        try:
            args = ([expanded] if Path(expanded).is_file() or
                    (os_name == "windows" and ("\\" in expanded or "/" in expanded))
                    else parse_command_string(item, os_name))
        except (ValueError, OSError) as exc:
            print(f"[DEBUG] Invalid config: {exc}")
            continue
        if args:
            if args[0] == "open" and len(args) == 3 and args[1] == "-a":
                yield ("mac", [args[2]])
            elif Path(args[0]).is_file() or shutil.which(args[0]):
                yield ("config", args)
            else:
                print(f"[WARN] Config target missing: {args[0]}")


def _builtin_candidates(key: str, os_name: OSName):
    names = {"vscode": "Visual Studio Code", "chrome": "Google Chrome",
             "antigravity": "Antigravity", "antigravity-ide": "Antigravity IDE"}
    name = names[key]

    def paths(values):
        for value in values:
            path = os.path.expanduser(os.path.expandvars(value))
            if Path(path).is_file():
                yield ("path", [path])
            else:
                print(f"[DEBUG] Missing path: {path}")

    def commands(values):
        for value in values:
            found = shutil.which(value)
            if found:
                yield ("path", [found])
            else:
                print(f"[DEBUG] Not on PATH: {value}")

    def menu():
        if os_name == "windows":
            match = find_windows_shortcut(name.lower())
            if match and match.stem.lower() == name.lower():
                yield ("shortcut", [str(match)])
        else:
            match = find_linux_desktop_entry(name.lower())
            if match and match[1].lower() == name.lower():
                try:
                    yield ("desktop", parse_desktop_exec(match[2]))
                except ValueError:
                    print("[DEBUG] Invalid desktop command")

    if os_name == "macos":
        yield ("mac", [name])
        if key in ("vscode", "antigravity-ide"):
            yield from commands(["code" if key == "vscode" else "agy-ide"])
    elif os_name == "windows":
        if key == "chrome":
            try:
                import winreg
                for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as reg:
                            yield from paths([winreg.QueryValueEx(reg, None)[0]])
                    except OSError:
                        continue
            except ImportError:
                pass
            yield from paths([r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                              r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                              r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"])
        elif key == "vscode":
            yield from paths([r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
                              r"%ProgramFiles%\Microsoft VS Code\Code.exe",
                              r"%ProgramFiles(x86)%\Microsoft VS Code\Code.exe"])
        else:
            exe = name + ".exe"
            yield from paths([rf"%LOCALAPPDATA%\Programs\{name}\{exe}", rf"%ProgramFiles%\{name}\{exe}"])
        yield from menu()
        if key in ("vscode", "antigravity-ide"):
            yield from commands(["code" if key == "vscode" else "agy-ide"])
    else:
        commands_by_key = {"vscode": ["code"], "chrome": ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"],
                           "antigravity": ["antigravity"], "antigravity-ide": ["antigravity-ide", "agy-ide"]}
        yield from commands(commands_by_key[key])
        if key == "vscode":
            yield from paths(["/usr/share/code/code", "/snap/bin/code"])
        flat = {"vscode": "com.visualstudio.code", "chrome": "com.google.Chrome"}.get(key)
        if flat and shutil.which("flatpak"):
            try:
                if subprocess.run(["flatpak", "info", flat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                    yield ("flatpak", ["flatpak", "run", flat])
            except OSError as exc:
                print(f"[DEBUG] Flatpak: {exc}")
        yield from menu()


def app_candidates(key: str, config: dict[str, Any], os_name: OSName):
    yield from _config_candidates(key, config, os_name)
    yield from _builtin_candidates(key, os_name)


def mac_available(name: str) -> bool:
    try:
        return subprocess.run(["open", "-Ra", name], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def launch_known(key: str, alias: str, config: dict[str, Any], os_name: OSName, state: AssistantState,
                 project: Optional[Path] = None) -> bool:
    for strategy, args in app_candidates(key, config, os_name):
        if strategy == "mac":
            if not mac_available(args[0]):
                print(f"[DEBUG] macOS app missing: {args[0]}")
                continue
            args = ["open", "-a", args[0]]
        if project is not None:
            if strategy == "shortcut":
                try:
                    from win32com.client import Dispatch
                    target = Dispatch("WScript.Shell").CreateShortcut(args[0]).TargetPath
                    if not target or not Path(target).is_file():
                        continue
                    args = [target]
                    strategy = "path"
                except (ImportError, OSError, AttributeError) as exc:
                    print(f"[DEBUG] Cannot resolve shortcut target: {exc}")
                    continue
            args = [*args, str(project)]
        if not args:
            continue
        print(f'[ACTION] app={key} alias="{alias}" strategy={strategy} target={args[0]}')
        try:
            if strategy == "shortcut":
                launch_app([], label=APP_NAMES[key], dry_run=state.dry_run, shortcut_path=Path(args[0]))
            else:
                launch_app(args, label=APP_NAMES[key], dry_run=state.dry_run)
            _emit_privacy_log(state, f"Opened {APP_NAMES[key]}")
            return True
        except OSError as exc:
            print(f"[DEBUG] {strategy} failed: {exc}")
    return False


def check_apps(config: dict[str, Any], os_name: OSName) -> int:
    found = 0
    print(f"{'APP':<18} {'STATUS':<8} {'STRATEGY':<12} TARGET")
    for key in APP_NAMES:
        match = None
        for strategy, args in app_candidates(key, config, os_name):
            if strategy == "mac" and not mac_available(args[0]):
                continue
            if args:
                match = (strategy, args)
                break
        if match:
            found += 1
        strategy, args = match or ("-", ["-"])
        print(f"{key:<18} {'FOUND' if match else 'MISSING':<8} {strategy:<12} {' '.join(args)}")
    return found


def _launch_configured_or_discovered_app(
    app_query: str,
    config: dict[str, Any],
    os_name: OSName,
    state: AssistantState,
) -> str:
    """Resolve and launch an application via config, PATH, or OS-specific lookup."""
    key = app_key(app_query, config)
    if key:
        if launch_known(key, app_query, config, os_name, state):
            state.last_target = {"kind": "app", "label": APP_NAMES[key], "value": key}
            return f"Opening {APP_NAMES[key]}"
        if key.startswith("antigravity"):
            other = "antigravity" if key == "antigravity-ide" else "antigravity-ide"
            if launch_known(other, app_query, config, os_name, state):
                state.last_target = {"kind": "app", "label": APP_NAMES[other], "value": other}
                return f"{APP_NAMES[key]} isn't installed, opening {APP_NAMES[other]} instead"
            return "I couldn't find Antigravity. Add its path to config.json."
        return f"I couldn't find {APP_NAMES[key]}. Add its path to config.json."
    if app_query == "browser":
        open_url("about:blank", dry_run=state.dry_run)
        return "Opening Browser"
    config = app_config(config)
    display_name = _format_display_name(app_query)

    # 4a. config.json lookup (exact then partial)
    config_match = _lookup_config_command(app_query, config, os_name)
    if config_match is not None:
        matched_key, cmd_str = config_match
        args = parse_command_string(cmd_str, os_name)
        label = _format_display_name(matched_key)
        print(f"[ACTION] Matched config '{matched_key}' -> launching {args}")
        try:
            launch_app(args, label=label, dry_run=state.dry_run)
            state.last_target = {"kind": "app", "label": label, "value": matched_key}
            _emit_privacy_log(state, f"Opened {label}")
            return f"Opening {label}"
        except (FileNotFoundError, PermissionError, OSError):
            return f"I couldn't open {display_name}"

    # 4b. shutil.which fallback
    which_path = shutil.which(app_query) if app_query in {"devin", "grok-code", "grok code"} else None
    if which_path is not None:
        args = [which_path]
        print(f"[ACTION] Matched PATH '{app_query}' -> launching {args}")
        try:
            launch_app(args, label=display_name, dry_run=state.dry_run)
            _emit_privacy_log(state, f"Opened {display_name}")
            return f"Opening {display_name}"
        except (FileNotFoundError, PermissionError, OSError):
            return f"I couldn't open {display_name}"

    # 4c. OS-specific application lookup
    if os_name == "windows":
        shortcut = find_windows_shortcut(app_query)
        if shortcut is not None:
            print(f"[ACTION] Matched Start Menu shortcut '{shortcut.name}' -> opening {shortcut}")
            try:
                launch_app([], label=shortcut.stem, dry_run=state.dry_run, shortcut_path=shortcut)
                _emit_privacy_log(state, f"Opened {shortcut.stem}")
                return f"Opening {shortcut.stem}"
            except (FileNotFoundError, PermissionError, OSError):
                return f"I couldn't open {display_name}"

    elif os_name == "macos":
        app_bundle = find_macos_app(app_query)
        if app_bundle is not None:
            args = ["open", "-a", app_bundle.stem]
            print(f"[ACTION] Matched macOS app '{app_bundle.name}' -> launching {args}")
            try:
                launch_app(args, label=app_bundle.stem, dry_run=state.dry_run)
                _emit_privacy_log(state, f"Opened {app_bundle.stem}")
                return f"Opening {app_bundle.stem}"
            except (FileNotFoundError, PermissionError, OSError):
                return f"I couldn't open {display_name}"

    else:
        desktop_match = find_linux_desktop_entry(app_query)
        if desktop_match is not None:
            desktop_path, entry_name, exec_line = desktop_match
            if shutil.which("gtk-launch"):
                args = ["gtk-launch", desktop_path.name]
            else:
                args = parse_desktop_exec(exec_line)
            print(f"[ACTION] Matched Linux desktop entry '{desktop_path.name}' -> launching {args}")
            try:
                launch_app(args, label=entry_name, dry_run=state.dry_run)
                _emit_privacy_log(state, f"Opened {entry_name}")
                return f"Opening {entry_name}"
            except (FileNotFoundError, PermissionError, OSError):
                return f"I couldn't open {display_name}"

    return f"I couldn't open {display_name}"


def _open_website_target(target: str, state: AssistantState) -> str:
    """Normalize a spoken domain or URL and open it in the default browser."""
    cleaned = target.strip().replace(" dot ", ".").replace(" ", "")
    url = cleaned if cleaned.startswith(("http://", "https://")) else f"https://{cleaned}"
    parsed = urllib.parse.urlparse(url)
    label = parsed.netloc or cleaned
    print(f"[ACTION] Opening website -> {url}")
    try:
        open_url(url, dry_run=state.dry_run)
        state.last_target = {"kind": "link", "label": label, "value": url}
        _emit_privacy_log(state, f"Opened link {label}")
        return f"Opening {label}"
    except (OSError, PermissionError):
        return "I couldn't open that."


def _format_time_reply(now: datetime) -> str:
    """Format a human-friendly spoken time response."""
    return f"It's {now.strftime('%I:%M %p').lstrip('0')}"


def _format_date_reply(now: datetime) -> str:
    """Format a human-friendly spoken date response."""
    return f"Today is {now.strftime('%A, %B')} {now.day}, {now.year}"


def _build_system_status_reply(os_name: OSName) -> str:
    """Return a concise OS and disk free-space summary."""
    usage = shutil.disk_usage(Path.home())
    free_gb = int(usage.free / (1024 ** 3))
    return f"Running on {os_name.capitalize()}. You have {free_gb} gigabytes free on your main drive."


STATIC_REPLIES: dict[IntentType, Callable[[], str]] = {
    "wake_ping": lambda: "Yes? I'm listening. How can I help?",
    "hearing_check": lambda: "Yes, I can hear you loud and clear.",
    "wellbeing": lambda: "I'm online and ready to help.",
    "identity": lambda: "I am JARVIS, your desktop voice assistant.",
    "help": lambda: (
        "You can ask me to open what you copied, open apps, files, or folders, "
        "search Google, open a website, tell you the time or date, or check system status."
    ),
    "thanks": lambda: "You're welcome.",
    "joke": lambda: random.choice(JOKES),
}


def handle_pending_choice(
    text: str,
    state: AssistantState,
    os_name: Optional[OSName] = None,
) -> str:
    """Resolve a pending multi-file choice from user speech or cancel it."""
    if not state.pending_choices:
        return "There is no pending choice."

    if parse_command(text).intent == "open_clipboard":
        return "Which one? Say 1, 2 or 3"

    choice = parse_choice(text)
    if choice == "cancel":
        state.pending_choices.clear()
        return "Cancelled"

    if choice is None or choice >= len(state.pending_choices):
        return f"Please say a number between 1 and {len(state.pending_choices)}, or say cancel"

    selected = state.pending_choices[choice]
    state.pending_choices.clear()
    active_os = os_name or detect_os()
    print(f"[ACTION] Selected match {choice + 1} -> opening {selected}")
    try:
        open_path(selected, active_os, dry_run=state.dry_run)
        state.last_target = {"kind": "file", "label": selected.name, "value": str(selected)}
        _emit_privacy_log(state, f"Opened file {selected.name}")
        return f"Opening {selected.name}"
    except FileNotFoundError:
        return "That file no longer exists."
    except (PermissionError, OSError):
        return f"I couldn't open {selected.name}"


def handle_command(
    text: str,
    state: AssistantState,
    config_path: Optional[Path] = None,
    os_name: Optional[OSName] = None,
) -> str:
    """Handle a spoken command using explicit state and return the reply to speak."""
    if state.awaiting_speech:
        state.awaiting_speech = False
        if text.strip().lower() == "cancel":
            return "Cancelled."
        return text.strip() or "What should I say?"
    speech = re.fullmatch(r"(?:(?:hey|ok|okay)\s+)?(?:jarvis[ ,]+)?(?:speak|say)(?:\s+(.+))?", text.strip(), re.I)
    if speech:
        if speech.group(1):
            return speech.group(1)
        state.awaiting_speech = True
        return "What should I say?"
    from desktop_control import execute
    desktop_reply = execute(text, state)
    if desktop_reply is not None:
        return desktop_reply
    if state.pending_choices:
        return handle_pending_choice(text, state, os_name=os_name)

    active_os = os_name or detect_os()
    config = load_config(config_path)
    command = parse_command(text)

    phrase = re.sub(r"^(?:jarvis[ ,]+)?(?:please\s+)?", "", text.strip(), flags=re.I)
    if re.fullmatch(r"(?:find|locate) (?:my |the )?(?:jarvis|current) project[.!?]?", phrase, re.I):
        return f"Your JARVIS project is at {Path(__file__).resolve().parent}"
    if re.fullmatch(r"(?:open|launch) (?:my |the |this |current )?project (?:in|with) antigravity(?: ide)?[.!?]?", phrase, re.I):
        key = "antigravity-ide" if re.search(r"\bide\b", phrase, re.I) else "antigravity"
        if launch_known(key, APP_NAMES[key], config, active_os, state, project=Path(__file__).resolve().parent):
            return "Opening this project in " + APP_NAMES[key]
        return "I couldn't open this project in " + APP_NAMES[key]

    if command.intent == "terminal_text":
        return "I can open apps and files, but I can't run terminal commands."

    if command.intent == "open_project":
        project = Path(__file__).resolve().parent
        if launch_known("vscode", "vs code", config, active_os, state, project=project):
            return "Opening this project in VS Code"
        return "I couldn't open this project in VS Code."

    if command.intent == "find_item":
        matches = find_project_items(command.target)
        if not matches:
            matches = find_files(command.target)
        if not matches:
            folder = find_folder(command.target)
            matches = [folder] if folder else []
        if not matches:
            return f"I couldn't find {command.target}."
        return "Found " + ", ".join(str(path) for path in matches[:3])

    if command.intent == "open_clipboard":
        if strip_wake_words(normalize_text(text))[0] == ["open", "it"] and state.last_target:
            return _open_resolved_target(state.last_target, state, active_os)
        return _handle_open_clipboard(command.kind_filter, state, active_os)

    if command.intent == "open_files":
        home_dir = Path.home()
        print(f"[ACTION] Matched 'open files' -> opening {home_dir}")
        try:
            open_path(home_dir, active_os, dry_run=state.dry_run)
            label = home_dir.name or str(home_dir)
            state.last_target = {"kind": "folder", "label": label, "value": str(home_dir)}
            _emit_privacy_log(state, f"Opened folder {label}")
            return "Opening your home folder"
        except (FileNotFoundError, PermissionError, OSError):
            return "I couldn't open your home folder"

    if command.intent == "open_folder":
        folder = find_folder(command.target)
        if folder is None:
            return f"I couldn't find a folder called {command.target}"
        print(f"[ACTION] Matched folder '{command.target}' -> opening {folder}")
        try:
            open_path(folder, active_os, dry_run=state.dry_run)
            state.last_target = {"kind": "folder", "label": folder.name, "value": str(folder)}
            _emit_privacy_log(state, f"Opened folder {folder.name}")
            return f"Opening folder {folder.name}"
        except (FileNotFoundError, PermissionError, OSError):
            return f"I couldn't open folder {folder.name}"

    if command.intent == "open_file":
        matches = [p for p in find_project_items(command.target) if p.is_file()]
        if not matches:
            matches = find_files(command.target)
        if not matches:
            return f"I couldn't find a file called {command.target}"
        if len(matches) == 1:
            match = matches[0]
            print(f"[ACTION] Matched file '{command.target}' -> opening {match}")
            try:
                open_path(match, active_os, dry_run=state.dry_run)
                state.last_target = {"kind": "file", "label": match.name, "value": str(match)}
                _emit_privacy_log(state, f"Opened file {match.name}")
                return f"Opening {match.name}"
            except FileNotFoundError:
                return "That file no longer exists."
            except (PermissionError, OSError):
                return f"I couldn't open {match.name}"

        top_matches = matches[:3]
        state.pending_choices = top_matches
        options = ", ".join(f"{idx}: {path.name}" for idx, path in enumerate(top_matches, start=1))
        return f"I found {options}. Which one? Say 1, 2 or 3"

    if command.intent == "open_app":
        parts = re.split(r"\s+(?:and|then)\s+", command.target)
        keys = [app_key(part, config) for part in parts]
        if len(parts) > 1 and all(keys):
            replies = [_launch_configured_or_discovered_app(part, config, active_os, state) for part in parts]
            if all(reply.startswith("Opening ") for reply in replies):
                return "Opening " + " and ".join(APP_NAMES[key] for key in keys if key)
            return ". ".join(replies)
        return _launch_configured_or_discovered_app(command.target, config, active_os, state)

    if command.intent == "check_apps":
        return f"Found {check_apps(config, active_os)} of 4 apps"

    if command.intent == "open_website":
        return _open_website_target(command.target, state)

    if command.intent == "web_search":
        url = f"https://www.google.com/search?q={urllib.parse.quote_plus(command.target)}"
        print(f"[ACTION] Web search -> {url}")
        try:
            open_url(url, dry_run=state.dry_run)
            state.last_target = {"kind": "link", "label": "www.google.com", "value": url}
            _emit_privacy_log(state, "Opened search www.google.com")
            return f"Searching Google for {command.target}"
        except (OSError, PermissionError):
            return "I couldn't open that."

    if command.intent == "time_query":
        return _format_time_reply(datetime.now())

    if command.intent == "date_query":
        return _format_date_reply(datetime.now())

    if command.intent == "system_status":
        return _build_system_status_reply(active_os)

    if command.intent == "greeting":
        if command.target.startswith("good "):
            return f"{command.target.capitalize()}! How can I help?"
        return "Hello! I'm listening. How can I help?"

    if command.intent in STATIC_REPLIES:
        return STATIC_REPLIES[command.intent]()

    if command.intent == "unknown":
        from knowledge import answer, question_from
        question = question_from(text)
        if question:
            return answer(question)

    if command.target:
        return "I don't know that command yet. Say help for available commands."
    return "I didn't catch a valid command. Say help to hear what I can do."


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="JARVIS application diagnostics")
    parser.add_argument("--check-apps", action="store_true")
    parser.add_argument("--dry-run", metavar="COMMAND")
    args = parser.parse_args()
    if args.check_apps:
        check_apps(load_config(), detect_os())
    elif args.dry_run:
        print(handle_command(args.dry_run, AssistantState(dry_run=True)))
    else:
        parser.print_help()
