"""Optional OBS Virtual Camera bridge (via pyvirtualcam when installed)."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass

import numpy as np

from app.logger import get_logger

log = get_logger("streaming.vcam")


@dataclass
class VirtualCameraStatus:
    available: bool
    active: bool
    detail: str


class VirtualCameraBridge:
    """Outputs real RGB video frames to OBS Virtual Camera if pyvirtualcam is installed."""

    def __init__(self, width: int = 1280, height: int = 720, fps: int = 30) -> None:
        self.width = width
        self.height = height
        self.fps = fps
        self._cam = None
        self._active = False
        self.available = importlib.util.find_spec("pyvirtualcam") is not None
        self.last_error = ""

    def status(self) -> VirtualCameraStatus:
        if not self.available:
            return VirtualCameraStatus(
                available=False,
                active=False,
                detail="Optional package 'pyvirtualcam' not installed (pip install pyvirtualcam + OBS Virtual Camera driver).",
            )
        if self._active:
            return VirtualCameraStatus(
                available=True,
                active=True,
                detail=f"Streaming {self.width}x{self.height} @ {self.fps} FPS to Virtual Camera.",
            )
        return VirtualCameraStatus(
            available=True,
            active=False,
            detail=self.last_error or "Ready (stopped).",
        )

    def start(self) -> bool:
        if self._active:
            return True
        if not self.available:
            self.last_error = "pyvirtualcam is not installed."
            return False
        try:
            import pyvirtualcam  # type: ignore

            self._cam = pyvirtualcam.Camera(width=self.width, height=self.height, fps=self.fps)
            self._active = True
            log.info("Virtual camera started: %s", self._cam.device)
            return True
        except Exception as exc:
            self.last_error = str(exc)
            log.warning("Failed to start virtual camera: %s", exc)
            return False

    def send_frame(self, frame_rgb: np.ndarray) -> None:
        if not self._active or self._cam is None:
            return
        if frame_rgb.shape[0] != self.height or frame_rgb.shape[1] != self.width:
            return
        try:
            self._cam.send(frame_rgb)
        except Exception as exc:
            self.last_error = str(exc)

    def stop(self) -> None:
        self._active = False
        if self._cam is not None:
            try:
                self._cam.close()
            except Exception:
                pass
            self._cam = None
