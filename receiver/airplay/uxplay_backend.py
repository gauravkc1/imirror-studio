"""UxPlay (GPLv3) external AirPlay 2 receiver engine adapter.

When a Windows build of UxPlay (`uxplay.exe`, e.g., from leapbtw/uxplay-windows
or compiled via MSYS2) is present, iMirror Studio launches it as a managed child
process to obtain full, real AirPlay 2 screen mirroring including FairPlay SAP v3
key exchange, H.264/H.265 decoding, and audio streaming.

License note: UxPlay is licensed under GPLv3 and invoked as a separate process.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
from dataclasses import dataclass
from typing import Callable

from app.diagnostics import find_uxplay
from app.logger import get_logger

log = get_logger("receiver.uxplay")

_RES_RE = re.compile(r"(\d{3,4})\s*[xX]\s*(\d{3,4})")
_FPS_RE = re.compile(r"(\d{2,3})\s*(?:fps|Hz)", re.IGNORECASE)


@dataclass
class UxPlayEvent:
    kind: str  # started, client_connected, client_disconnected, resolution, error, stopped, log
    message: str = ""
    width: int = 0
    height: int = 0
    fps: int = 0


class UxPlayBackend:
    """Manages an external UxPlay executable process cleanly."""

    def __init__(
        self,
        receiver_name: str,
        explicit_path: str = "",
        max_width: int = 1920,
        max_height: int = 1080,
        max_fps: int = 60,
        require_pin: bool = False,
        on_event: Callable[[UxPlayEvent], None] | None = None,
    ) -> None:
        self.receiver_name = receiver_name
        self.explicit_path = explicit_path
        self.max_width = max_width
        self.max_height = max_height
        self.max_fps = max_fps
        self.require_pin = require_pin
        self._on_event = on_event

        self._proc: subprocess.Popen[str] | None = None
        self._reader_thread: threading.Thread | None = None
        self._running = False
        self.executable_path: str | None = find_uxplay(explicit_path)
        self.last_error = ""

    @property
    def available(self) -> bool:
        self.executable_path = find_uxplay(self.explicit_path)
        return self.executable_path is not None

    @property
    def running(self) -> bool:
        return self._running and self._proc is not None and self._proc.poll() is None

    def build_command(self) -> list[str]:
        exe = find_uxplay(self.explicit_path)
        if not exe:
            raise FileNotFoundError("uxplay.exe not found.")
        cmd = [
            exe,
            "-n",
            self.receiver_name,
            "-s",
            f"{self.max_width}x{self.max_height}@{self.max_fps}",
            "-fps",
            str(self.max_fps),
            "-vs",
            "d3d11videosink",
        ]
        if self.require_pin:
            cmd.append("-pin")
        return cmd

    def start(self) -> bool:
        if self.running:
            return True
        self.last_error = ""
        exe = find_uxplay(self.explicit_path)
        if not exe:
            self.last_error = (
                "UxPlay executable not found. Install uxplay-windows or specify "
                "uxplay.exe path in Settings."
            )
            return False
        self.executable_path = exe
        cmd = self.build_command()
        try:
            log.info("Starting UxPlay backend: %s", " ".join(cmd))
            is_gui_wrapper = os.path.basename(exe).lower() == "uxplay-windows.exe"
            self._proc = subprocess.Popen(
                cmd,
                cwd=os.path.dirname(exe) or None,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=(subprocess.CREATE_NO_WINDOW if (os.name == "nt" and not is_gui_wrapper) else 0),
            )
            self._running = True
            self._reader_thread = threading.Thread(
                target=self._monitor_output, name="uxplay-monitor", daemon=True
            )
            self._reader_thread.start()
            self._emit(UxPlayEvent(kind="started", message=f"Launched {exe}"))
            return True
        except Exception as exc:
            self.last_error = str(exc)
            log.error("Failed to launch UxPlay: %s", exc)
            self._emit(UxPlayEvent(kind="error", message=str(exc)))
            return False

    def stop(self) -> None:
        self._running = False
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.5)
        self._reader_thread = None
        self._emit(UxPlayEvent(kind="stopped", message="UxPlay stopped"))

    def _emit(self, event: UxPlayEvent) -> None:
        if self._on_event:
            try:
                self._on_event(event)
            except Exception:
                pass

    def _monitor_output(self) -> None:
        proc = self._proc
        if proc is None:
            return
        if proc.stdout is not None:
            for raw_line in proc.stdout:
                if not self._running:
                    break
                line = raw_line.strip()
                if not line:
                    continue
                log.info("[UxPlay] %s", line)
                low = line.lower()

                if "accepted connection" in low or "connection request from" in low or "airplay connection" in low:
                    self._emit(UxPlayEvent(kind="client_connected", message=line))
                elif "connection closed" in low or "disconnected" in low or "raop_stop" in low:
                    self._emit(UxPlayEvent(kind="client_disconnected", message=line))

                m_res = _RES_RE.search(line)
                if m_res:
                    w, h = int(m_res.group(1)), int(m_res.group(2))
                    m_fps = _FPS_RE.search(line)
                    fps = int(m_fps.group(1)) if m_fps else 0
                    if 240 <= w <= 4096 and 240 <= h <= 4096:
                        self._emit(
                            UxPlayEvent(kind="resolution", message=line, width=w, height=h, fps=fps)
                        )
                else:
                    self._emit(UxPlayEvent(kind="log", message=line))

        # GUI builds (e.g. uxplay-windows.exe) may close stdout immediately while still running.
        while self._running and proc.poll() is None:
            import time
            time.sleep(0.5)

        code = proc.poll()
        if self._running and code not in (None, 0):
            self.last_error = f"UxPlay exited with code {code}"
            self._emit(UxPlayEvent(kind="error", message=self.last_error))
        self._running = False
