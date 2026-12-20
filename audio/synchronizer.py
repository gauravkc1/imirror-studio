"""Per-channel float32 ring buffer, resampler, and timestamp-based sync delay."""

from __future__ import annotations

import threading
import numpy as np

from app.logger import get_logger

log = get_logger("audio.sync")


class AudioRingBuffer:
    """Thread-safe interleaved stereo float32 ring buffer."""

    def __init__(self, capacity_frames: int = 48000, channels: int = 2) -> None:
        self.capacity = capacity_frames
        self.channels = channels
        self._buf = np.zeros((capacity_frames, channels), dtype=np.float32)
        self._write_idx = 0
        self._read_idx = 0
        self._available = 0
        self._lock = threading.Lock()
        self.overruns = 0
        self.underruns = 0

    def write(self, frames: np.ndarray) -> None:
        if frames.size == 0:
            return
        if frames.ndim == 1:
            frames = frames[:, None]
        if frames.shape[1] == 1 and self.channels == 2:
            frames = np.repeat(frames, 2, axis=1)
        elif frames.shape[1] > self.channels:
            frames = frames[:, : self.channels]
        n = frames.shape[0]
        frames = np.asarray(frames, dtype=np.float32)

        with self._lock:
            if n >= self.capacity:
                frames = frames[-self.capacity :]
                n = self.capacity
                self._buf[:] = frames
                self._read_idx = 0
                self._write_idx = 0
                self._available = self.capacity
                self.overruns += 1
                return

            free = self.capacity - self._available
            if n > free:
                drop = n - free
                self._read_idx = (self._read_idx + drop) % self.capacity
                self._available -= drop
                self.overruns += 1

            first = min(n, self.capacity - self._write_idx)
            self._buf[self._write_idx : self._write_idx + first] = frames[:first]
            rem = n - first
            if rem > 0:
                self._buf[:rem] = frames[first:]
            self._write_idx = (self._write_idx + n) % self.capacity
            self._available += n

    def read(self, count: int) -> np.ndarray:
        out = np.zeros((count, self.channels), dtype=np.float32)
        with self._lock:
            take = min(count, self._available)
            if take < count:
                self.underruns += 1
            if take > 0:
                first = min(take, self.capacity - self._read_idx)
                out[:first] = self._buf[self._read_idx : self._read_idx + first]
                rem = take - first
                if rem > 0:
                    out[first:take] = self._buf[:rem]
                self._read_idx = (self._read_idx + take) % self.capacity
                self._available -= take
        return out

    def available_frames(self) -> int:
        with self._lock:
            return self._available

    def clear(self) -> None:
        with self._lock:
            self._buf.fill(0.0)
            self._write_idx = 0
            self._read_idx = 0
            self._available = 0


class SyncDelayLine:
    """Applies positive millisecond offset delay for audio/video lip-sync alignment."""

    def __init__(self, sample_rate: int = 48000, max_delay_ms: float = 500.0, channels: int = 2) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.max_frames = int(sample_rate * max_delay_ms / 1000.0) + 1
        self._buf = np.zeros((self.max_frames, channels), dtype=np.float32)
        self._pos = 0
        self._delay_frames = 0

    def set_delay_ms(self, delay_ms: float) -> None:
        clamped = max(0.0, min(500.0, float(delay_ms)))
        self._delay_frames = int(round(clamped * self.sample_rate / 1000.0))

    def process(self, frames: np.ndarray) -> np.ndarray:
        if self._delay_frames <= 0:
            return frames
        n = frames.shape[0]
        out = np.empty_like(frames)
        for i in range(n):
            read_idx = (self._pos - self._delay_frames) % self.max_frames
            out[i] = self._buf[read_idx]
            self._buf[self._pos] = frames[i]
            self._pos = (self._pos + 1) % self.max_frames
        return out


def resample_to_target(frames: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Resample float32 audio (frames, channels) from src_rate to dst_rate."""
    if src_rate == dst_rate or frames.size == 0:
        return np.asarray(frames, dtype=np.float32)
    try:
        import soxr  # type: ignore

        return np.asarray(soxr.resample(frames, src_rate, dst_rate, quality="MQ"), dtype=np.float32)
    except ImportError:
        ratio = dst_rate / src_rate
        out_len = max(1, int(round(frames.shape[0] * ratio)))
        x_old = np.linspace(0.0, 1.0, frames.shape[0], endpoint=False)
        x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
        ch_out = [np.interp(x_new, x_old, frames[:, c]) for c in range(frames.shape[1])]
        return np.stack(ch_out, axis=1).astype(np.float32)
