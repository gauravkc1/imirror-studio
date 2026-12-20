"""Structured rotating file and in-memory ring-buffer logging."""

from __future__ import annotations

import logging
import os
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable


DEFAULT_LOG_DIR = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    / "iMirror Studio"
    / "logs"
)


@dataclass(frozen=True)
class LogEntry:
    timestamp: str
    level: str
    logger_name: str
    message: str


class RingBufferLogHandler(logging.Handler):
    """Stores recent log lines in memory for live display in Settings -> Logs."""

    def __init__(self, max_entries: int = 1000) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._entries: deque[LogEntry] = deque(maxlen=max_entries)
        self._listeners: list[Callable[[LogEntry], None]] = []

    def emit(self, record: logging.LogRecord) -> None:
        entry = LogEntry(
            timestamp=datetime.fromtimestamp(record.created).strftime("%H:%M:%S.%f")[:-3],
            level=record.levelname,
            logger_name=record.name,
            message=record.getMessage(),
        )
        with self._lock:
            self._entries.append(entry)
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(entry)
            except Exception:
                pass

    def add_listener(self, callback: Callable[[LogEntry], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[LogEntry], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def recent(self, limit: int = 300) -> list[LogEntry]:
        with self._lock:
            items = list(self._entries)
        return items[-limit:]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_RING_HANDLER: RingBufferLogHandler | None = None
_LOG_FILE_PATH: Path | None = None
_INIT_LOCK = threading.Lock()


def setup_logging(level: str = "INFO", log_dir: Path | None = None) -> RingBufferLogHandler:
    """Configure root logging for iMirror Studio."""
    global _RING_HANDLER, _LOG_FILE_PATH
    with _INIT_LOCK:
        target_dir = Path(log_dir) if log_dir is not None else DEFAULT_LOG_DIR
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            target_dir = Path(__file__).resolve().parent.parent / ".imirror_data" / "logs"
            target_dir.mkdir(parents=True, exist_ok=True)
        _LOG_FILE_PATH = target_dir / "imirror_studio.log"

        root = logging.getLogger("imirror")
        root.setLevel(getattr(logging, level.upper(), logging.INFO))
        root.propagate = False

        if _RING_HANDLER is None:
            fmt = logging.Formatter(
                "%(asctime)s [%(levelname)-7s] %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            file_handler = RotatingFileHandler(
                _LOG_FILE_PATH,
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setFormatter(fmt)
            root.addHandler(file_handler)

            console = logging.StreamHandler()
            console.setFormatter(fmt)
            root.addHandler(console)

            _RING_HANDLER = RingBufferLogHandler(max_entries=1500)
            root.addHandler(_RING_HANDLER)

        return _RING_HANDLER


def get_logger(name: str) -> logging.Logger:
    if not name.startswith("imirror"):
        name = f"imirror.{name}"
    return logging.getLogger(name)


def get_ring_handler() -> RingBufferLogHandler | None:
    return _RING_HANDLER


def get_log_file_path() -> Path | None:
    return _LOG_FILE_PATH
