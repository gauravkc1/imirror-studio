"""FFmpeg H.264/H.265 real-time decoder with Windows hardware acceleration probing."""

from __future__ import annotations

import os
import subprocess
import threading
import time
from typing import Callable

import numpy as np

from app.diagnostics import find_ffmpeg, probe_ffmpeg_hwaccels
from app.logger import get_logger

log = get_logger("video.decoder")


HW_ACCEL_PRIORITY = ("d3d11va", "cuda", "qsv", "amf")


def select_hw_accel(requested: str, ffmpeg_path: str | None) -> str:
    """Resolve the best available hardware acceleration mode."""
    if requested == "none" or not ffmpeg_path:
        return "none"
    available = [h.lower() for h in probe_ffmpeg_hwaccels(ffmpeg_path)]
    if requested != "auto":
        if requested.lower() in available:
            return requested.lower()
        log.warning("Requested hwaccel '%s' not supported by FFmpeg (%s); using software.", requested, available)
        return "none"
    for candidate in HW_ACCEL_PRIORITY:
        if candidate in available:
            return candidate
    return "none"


class FFmpegVideoDecoder:
    """Pipes Annex-B H.264/HEVC elementary packets into FFmpeg and emits RGB24 frames."""

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        codec: str = "h264",
        hw_accel: str = "auto",
        ffmpeg_path: str = "",
        on_frame: Callable[[np.ndarray, float], None] | None = None,
    ) -> None:
        self.width = width
        self.height = height
        self.codec = codec
        self.hw_accel_requested = hw_accel
        self.ffmpeg_path = find_ffmpeg(ffmpeg_path)
        self.active_hw_accel = "none"
        self._on_frame = on_frame

        self._proc: subprocess.Popen[bytes] | None = None
        self._reader: threading.Thread | None = None
        self._running = False
        self.last_error = ""

    @property
    def available(self) -> bool:
        return self.ffmpeg_path is not None

    @property
    def running(self) -> bool:
        return self._running and self._proc is not None and self._proc.poll() is None

    def build_command(self) -> list[str]:
        if not self.ffmpeg_path:
            raise FileNotFoundError("FFmpeg binary not found.")
        hw = select_hw_accel(self.hw_accel_requested, self.ffmpeg_path)
        self.active_hw_accel = hw
        cmd = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-fflags",
            "nobuffer+discardcorrupt",
            "-flags",
            "low_delay",
            "-strict",
            "experimental",
        ]
        if hw != "none":
            cmd.extend(["-hwaccel", hw])
        cmd.extend(
            [
                "-f",
                self.codec,
                "-i",
                "pipe:0",
                "-an",
                "-vsync",
                "0",
                "-vf",
                f"scale={self.width}:{self.height}",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "pipe:1",
            ]
        )
        return cmd

    def start(self) -> bool:
        if self.running:
            return True
        if not self.ffmpeg_path:
            self.last_error = "FFmpeg executable not found."
            return False
        try:
            cmd = self.build_command()
            log.info("Starting FFmpeg decoder (%s, hwaccel=%s)", self.codec, self.active_hw_accel)
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            self._running = True
            self._reader = threading.Thread(target=self._read_loop, name="ffmpeg-reader", daemon=True)
            self._reader.start()
            return True
        except Exception as exc:
            self.last_error = str(exc)
            log.error("Failed to start FFmpeg decoder: %s", exc)
            return False

    def push_packet(self, data: bytes) -> bool:
        if not self.running or self._proc is None or self._proc.stdin is None:
            return False
        try:
            self._proc.stdin.write(data)
            self._proc.stdin.flush()
            return True
        except OSError:
            return False

    def stop(self) -> None:
        self._running = False
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except OSError:
                pass
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
        if self._reader and self._reader.is_alive():
            self._reader.join(timeout=1.5)
        self._reader = None

    def _read_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        frame_bytes = self.width * self.height * 3
        while self._running:
            raw = proc.stdout.read(frame_bytes)
            if not raw or len(raw) < frame_bytes:
                break
            ts = time.monotonic()
            frame = np.frombuffer(raw, dtype=np.uint8).reshape((self.height, self.width, 3)).copy()
            if self._on_frame:
                try:
                    self._on_frame(frame, ts)
                except Exception:
                    pass
        self._running = False
