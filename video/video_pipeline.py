"""Thread-safe video frame pipeline with real FPS, orientation, latency, and drop metrics."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

import numpy as np

from app.logger import get_logger

log = get_logger("video.pipeline")


@dataclass(frozen=True)
class VideoMetrics:
    connected: bool = False
    width: int = 0
    height: int = 0
    orientation: str = "—"  # Portrait, Landscape, Square
    fps: float = 0.0
    total_frames: int = 0
    dropped_frames: int = 0
    latency_ms: float = 0.0
    hw_accel: str = "none"
    source: str = "none"  # none, airplay_window, ffmpeg


class VideoPipeline:
    """Distributes live RGB frames from receiver/capture to Qt UI & OBS MJPEG server."""

    def __init__(self, target_fps: int = 60, jpeg_quality: int = 82) -> None:
        self.target_fps = target_fps
        self.jpeg_quality = jpeg_quality

        self._lock = threading.Lock()
        self._latest_frame: np.ndarray | None = None
        self._latest_seq: int = 0
        self._latest_ts: float = 0.0
        self._latest_jpeg: bytes = b""
        self._latest_jpeg_seq: int = -1
        self._frame_times: deque[float] = deque(maxlen=90)
        self._total_frames: int = 0
        self._dropped_frames: int = 0
        self._last_latency_ms: float = 0.0
        self._hw_accel: str = "none"
        self._source: str = "none"
        self._listeners: list[Callable[[int], None]] = []
        self._cv2 = _try_import_cv2()
        self._jpeg_event = threading.Condition(self._lock)
        self._encoder_stop = threading.Event()
        self._encoder_thread = threading.Thread(
            target=self._jpeg_encoder_loop,
            name="video-jpeg-encoder",
            daemon=True,
        )
        self._encoder_thread.start()

    def close(self) -> None:
        self._encoder_stop.set()
        with self._lock:
            self._jpeg_event.notify_all()

    def _jpeg_encoder_loop(self) -> None:
        while not self._encoder_stop.is_set():
            with self._lock:
                if self._latest_jpeg_seq == self._latest_seq or self._latest_frame is None:
                    self._jpeg_event.wait(timeout=0.25)
                    continue
                seq = self._latest_seq
                frame = self._latest_frame

            jpeg = encode_rgb_to_jpeg(frame, quality=self.jpeg_quality, cv2_mod=self._cv2)
            with self._lock:
                if seq >= self._latest_jpeg_seq:
                    self._latest_jpeg = jpeg
                    self._latest_jpeg_seq = seq

    def add_frame_listener(self, callback: Callable[[int], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_frame_listener(self, callback: Callable[[int], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def submit_frame(
        self,
        frame_rgb: np.ndarray,
        capture_ts: float | None = None,
        source: str = "airplay",
        hw_accel: str = "none",
    ) -> int:
        """Push a new HxWx3 uint8 RGB frame into the pipeline."""
        if frame_rgb.ndim != 3 or frame_rgb.shape[2] != 3:
            return self._latest_seq
        now = time.monotonic()
        latency_ms = max(0.0, (now - capture_ts) * 1000.0) if capture_ts else 0.0

        with self._lock:
            self._latest_frame = frame_rgb
            self._latest_seq += 1
            seq = self._latest_seq
            self._latest_ts = now
            self._total_frames += 1
            self._frame_times.append(now)
            self._last_latency_ms = latency_ms
            self._source = source
            self._hw_accel = hw_accel
            listeners = list(self._listeners)
            self._jpeg_event.notify_all()

        for cb in listeners:
            try:
                cb(seq)
            except Exception:
                pass
        return seq

    def record_drop(self, count: int = 1) -> None:
        with self._lock:
            self._dropped_frames += count

    def clear(self) -> None:
        with self._lock:
            self._latest_frame = None
            self._latest_jpeg = b""
            self._latest_jpeg_seq = -1
            self._frame_times.clear()
            self._source = "none"
            self._last_latency_ms = 0.0
            self._jpeg_event.notify_all()

    def get_latest_frame(self, last_seen_seq: int = -1) -> tuple[int, np.ndarray | None]:
        with self._lock:
            if self._latest_frame is None or self._latest_seq == last_seen_seq:
                return self._latest_seq, None
            return self._latest_seq, self._latest_frame

    def wait_for_jpeg(self, last_seq: int, timeout: float = 0.5) -> tuple[int, bytes]:
        """Block briefly until a newer frame arrives, then encode to JPEG lazily."""
        with self._lock:
            if self._latest_seq == last_seq:
                self._jpeg_event.wait(timeout=timeout)
            if self._latest_frame is None or self._latest_seq == last_seq:
                return self._latest_seq, b""
            seq = self._latest_seq
            if self._latest_jpeg_seq == seq and self._latest_jpeg:
                return seq, self._latest_jpeg
            frame = self._latest_frame

        jpeg = encode_rgb_to_jpeg(frame, quality=self.jpeg_quality, cv2_mod=self._cv2)
        with self._lock:
            if seq >= self._latest_jpeg_seq:
                self._latest_jpeg = jpeg
                self._latest_jpeg_seq = seq
        return seq, jpeg

    def metrics(self) -> VideoMetrics:
        with self._lock:
            now = time.monotonic()
            frame = self._latest_frame
            active = frame is not None and (now - self._latest_ts) < 2.5
            h, w = (frame.shape[0], frame.shape[1]) if (active and frame is not None) else (0, 0)
            orientation = "—"
            if w and h:
                orientation = "Portrait" if h > w else ("Landscape" if w > h else "Square")

            fps = 0.0
            if len(self._frame_times) >= 2 and active:
                span = self._frame_times[-1] - self._frame_times[0]
                if span > 0:
                    fps = (len(self._frame_times) - 1) / span

            return VideoMetrics(
                connected=active,
                width=w,
                height=h,
                orientation=orientation,
                fps=fps,
                total_frames=self._total_frames,
                dropped_frames=self._dropped_frames,
                latency_ms=self._last_latency_ms if active else 0.0,
                hw_accel=self._hw_accel,
                source=self._source if active else "none",
            )


def _try_import_cv2():
    try:
        import cv2  # type: ignore

        return cv2
    except ImportError:
        return None


def encode_rgb_to_jpeg(frame_rgb: np.ndarray, quality: int = 82, cv2_mod=None) -> bytes:
    """Encode an RGB uint8 numpy frame into JPEG bytes using OpenCV or Qt fallback."""
    if cv2_mod is not None:
        bgr = cv2_mod.cvtColor(frame_rgb, cv2_mod.COLOR_RGB2BGR)
        ok, buf = cv2_mod.imencode(".jpg", bgr, [int(cv2_mod.IMWRITE_JPEG_QUALITY), int(quality)])
        if ok:
            return buf.tobytes()

    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage

    h, w, _ = frame_rgb.shape
    bytes_per_line = w * 3
    qimg = QImage(frame_rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
    qbuf = QBuffer()
    qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
    qimg.save(qbuf, "JPEG", int(quality))
    data = bytes(qbuf.data())
    qbuf.close()
    return data
