"""Core stateful engine, privacy-safe jarvis.log writer, and event tracking."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from actions import (
    AssistantState,
    OSName,
    handle_command,
    handle_pending_choice,
)

DEFAULT_LOG_PATH: Path = Path(__file__).resolve().parent / "jarvis.log"


class JarvisEngine:
    """Thread-safe coordinator holding AssistantState, last_target, and privacy-safe logs."""

    def __init__(
        self,
        *,
        dry_run: bool = False,
        config_path: Optional[Path] = None,
        log_path: Optional[Path] = None,
        os_name: Optional[OSName] = None,
    ) -> None:
        """Initialize engine state, config path, and event log target."""
        self.lock = threading.Lock()
        self.config_path = config_path
        self.log_path = log_path or DEFAULT_LOG_PATH
        self.os_name = os_name
        self.events: list[dict[str, str]] = []
        self._listeners: list[Callable[[dict[str, str]], None]] = []
        self.state = AssistantState(dry_run=dry_run, event_sink=self.record_event)

    @property
    def dry_run(self) -> bool:
        """Return whether OS launches are simulated in dry-run mode."""
        return self.state.dry_run

    @property
    def last_target(self) -> Optional[dict[str, str]]:
        """Return the last successfully opened target dict {kind, label, value}."""
        return self.state.last_target

    @last_target.setter
    def last_target(self, value: Optional[dict[str, str]]) -> None:
        """Explicitly set last_target in state."""
        self.state.last_target = value

    @property
    def pending_choices(self) -> list[Path]:
        """Return current pending multi-file match paths."""
        return self.state.pending_choices

    def add_listener(self, listener: Callable[[dict[str, str]], None]) -> None:
        """Register an observer notified with privacy-safe event payloads."""
        self._listeners.append(listener)

    def record_event(self, message: str) -> None:
        """Append a privacy-safe event to memory, listeners, and jarvis.log."""
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        event = {"timestamp": stamp, "message": message}
        self.events.append(event)
        if len(self.events) > 200:
            del self.events[:-200]

        try:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"{stamp} {message}\n")
        except OSError:
            pass

        for listener in self._listeners:
            try:
                listener(event)
            except Exception:
                pass

    def handle(self, text: str) -> str:
        """Process a command or pending choice and return the short spoken reply."""
        with self.lock:
            if self.state.pending_choices:
                return handle_pending_choice(text, self.state, os_name=self.os_name)
            return handle_command(
                text,
                self.state,
                config_path=self.config_path,
                os_name=self.os_name,
            )

    def public_last_target(self) -> Optional[dict[str, str]]:
        """Return last_target without its full value/path for safe UI exposure."""
        lt = self.state.last_target
        if not lt:
            return None
        return {"kind": lt["kind"], "label": lt["label"]}
