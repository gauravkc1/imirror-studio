"""Win32 ctypes window capture for external UxPlay AirPlay mirroring windows.

When UxPlay renders a live iPhone screen into its D3D11/GStreamer window, this
capturer reads actual rendered pixels via Win32 GDI PrintWindow/BitBlt and feeds
them into VideoPipeline so both the iMirror Studio preview and the OBS Browser
Source receive the genuine mirrored iPhone video.
"""

from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes

import numpy as np

from app.logger import get_logger
from video.video_pipeline import VideoPipeline

log = get_logger("video.capture")


class UxPlayWindowCapturer:
    """Captures frames from a running UxPlay window into a VideoPipeline."""

    def __init__(
        self,
        pipeline: VideoPipeline,
        window_title_hint: str = "iMirror",
        target_fps: int = 30,
    ) -> None:
        self.pipeline = pipeline
        self.window_title_hint = window_title_hint
        self.target_fps = max(5, min(60, target_fps))
        self._running = False
        self._thread: threading.Thread | None = None
        self.last_hwnd: int = 0
        self._cached_hwnd: int = 0
        self._next_hwnd_scan: float = 0.0

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if os.name != "nt":
            log.warning("Win32 window capture is only available on Windows.")
            return False
        if self._running:
            return True
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="uxplay-capture", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self.last_hwnd = 0

    def _find_target_hwnd(self) -> int:
        user32 = ctypes.windll.user32
        candidates: list[tuple[int, int, int]] = []

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            priority = _window_title_priority(title, self.window_title_hint)
            if not priority:
                return True

            rect = wintypes.RECT()
            if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
                return True
            width = rect.right - rect.left
            height = rect.bottom - rect.top
            if width < 100 or height < 100 or width > 4096 or height > 4096:
                return True

            candidates.append((priority, width * height, int(hwnd)))
            return True

        cb = WNDENUMPROC(callback)
        user32.EnumWindows(cb, 0)
        return max(candidates)[2] if candidates else 0

    def _loop(self) -> None:
        interval = 1.0 / self.target_fps
        while self._running:
            t0 = time.monotonic()
            if time.monotonic() >= self._next_hwnd_scan or not self._cached_hwnd:
                hwnd = self._find_target_hwnd()
                self._cached_hwnd = hwnd
                self._next_hwnd_scan = time.monotonic() + 1.0
            else:
                hwnd = self._cached_hwnd
                if not ctypes.windll.user32.IsWindow(hwnd):
                    hwnd = 0
                    self._cached_hwnd = 0
                    self._next_hwnd_scan = 0.0
            self.last_hwnd = hwnd
            if hwnd:
                frame = _capture_hwnd_rgb(hwnd)
                if frame is not None:
                    self.pipeline.submit_frame(frame, capture_ts=t0, source="airplay_window", hw_accel="d3d11")
            elapsed = time.monotonic() - t0
            sleep_for = interval - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)
            elif hwnd:
                self.pipeline.record_drop(1)


def _window_title_priority(title: str, hint: str) -> int:
    lowered = title.lower()
    if "imirror studio" in lowered or "uxplay-windows" in lowered:
        return 0
    if hint and hint.lower() in lowered:
        return 3
    if "direct3d11 renderer" in lowered:
        return 2
    if "uxplay" in lowered:
        return 1
    return 0


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def _capture_hwnd_rgb(hwnd: int) -> np.ndarray | None:
    if os.name != "nt":
        return None
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    w = rect.right - rect.left
    h = rect.bottom - rect.top
    if w < 100 or h < 100 or w > 4096 or h > 4096:
        return None

    hwnd_dc = user32.GetWindowDC(hwnd)
    if not hwnd_dc:
        return None
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
    old = gdi32.SelectObject(mem_dc, bmp)
    try:
        # PW_RENDERFULLCONTENT = 2 helps capture D3D/composited windows on Win 8.1+
        ok = user32.PrintWindow(hwnd, mem_dc, 2)
        if not ok:
            gdi32.BitBlt(mem_dc, 0, 0, w, h, hwnd_dc, 0, 0, 0x00CC0020)

        bmi = _BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        buf_size = w * h * 4
        buf = ctypes.create_string_buffer(buf_size)
        lines = gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
        if lines != h:
            return None
        bgra = np.frombuffer(buf.raw, dtype=np.uint8).reshape((h, w, 4))
        rgb = bgra[:, :, [2, 1, 0]].copy()
        return rgb
    except Exception:
        return None
    finally:
        gdi32.SelectObject(mem_dc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)
