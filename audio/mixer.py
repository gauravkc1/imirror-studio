"""Real-time 48 kHz Float32 6-channel audio mixing engine for iMirror Studio.

Channels:
  1. iphone_audio     — Game/system audio received via AirPlay mirroring (when active)
  2. iphone_mic       — Honestly marked NOT exposed by standard AirPlay Screen Mirroring
  3. teammate_voice   — Honestly marked NOT separately exposed by AirPlay Screen Mirroring
  4. windows_mic      — Real Windows WASAPI microphone input capture
  5. desktop_audio    — Real Windows WASAPI loopback system audio capture
  6. bluetooth_audio  — Selectable Bluetooth/fallback Windows audio input with echo guard
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from app.config import AudioConfig
from app.logger import get_logger
from audio.bluetooth_input import evaluate_bluetooth_guard
from audio.device_manager import AudioDeviceManager
from audio.synchronizer import AudioRingBuffer, SyncDelayLine
from audio.wasapi_capture import WASAPIInputStream, WASAPILoopbackCapture

log = get_logger("audio.mixer")


@dataclass(frozen=True)
class ChannelSpec:
    key: str
    label: str
    protocol_supported: bool
    source_kind: str  # airplay, unsupported, wasapi_input, wasapi_loopback, bluetooth
    availability_note: str


CHANNEL_SPECS: list[ChannelSpec] = [
    ChannelSpec(
        key="iphone_audio",
        label="iPhone Audio",
        protocol_supported=True,
        source_kind="airplay",
        availability_note="Delivered by AirPlay receiver when connected (no fake audio when idle).",
    ),
    ChannelSpec(
        key="iphone_mic",
        label="iPhone Mic",
        protocol_supported=False,
        source_kind="unsupported",
        availability_note="Not exposed by standard iOS AirPlay Screen Mirroring.",
    ),
    ChannelSpec(
        key="teammate_voice",
        label="Teammate Voice",
        protocol_supported=False,
        source_kind="unsupported",
        availability_note="iOS does not separate voice-chat audio over AirPlay Screen Mirroring.",
    ),
    ChannelSpec(
        key="windows_mic",
        label="Windows Mic",
        protocol_supported=True,
        source_kind="wasapi_input",
        availability_note="Live Windows WASAPI microphone input.",
    ),
    ChannelSpec(
        key="desktop_audio",
        label="Desktop Audio",
        protocol_supported=True,
        source_kind="wasapi_loopback",
        availability_note="Live Windows WASAPI loopback system audio.",
    ),
    ChannelSpec(
        key="bluetooth_audio",
        label="Bluetooth Audio",
        protocol_supported=True,
        source_kind="bluetooth",
        availability_note="Selectable fallback input (echo guard suppresses duplicate audio).",
    ),
]


@dataclass
class ChannelMeterState:
    rms_db: float = -60.0
    peak_db: float = -60.0
    active: bool = False
    suppressed_by_echo_guard: bool = False
    status_text: str = "Inactive"


def compute_levels_db(block: np.ndarray) -> tuple[float, float]:
    """Return (rms_dbfs, peak_dbfs) clamped to [-60.0, 0.0]."""
    if block.size == 0:
        return -60.0, -60.0
    rms = float(np.sqrt(np.mean(np.square(block, dtype=np.float64))))
    peak = float(np.max(np.abs(block)))
    rms_db = 20.0 * math.log10(max(rms, 1e-4))
    peak_db = 20.0 * math.log10(max(peak, 1e-4))
    return max(-60.0, min(0.0, rms_db)), max(-60.0, min(0.0, peak_db))


def apply_soft_limiter(samples: np.ndarray, ceiling_db: float = -1.0) -> np.ndarray:
    """Smooth soft-knee saturation + hard ceiling protection."""
    ceiling = 10.0 ** (ceiling_db / 20.0)
    if ceiling <= 0.0:
        return np.zeros_like(samples)
    scaled = samples / ceiling
    # tanh soft-clipper keeps small signals nearly linear and limits peaks smoothly
    limited = np.tanh(scaled) * ceiling
    return np.clip(limited, -ceiling, ceiling).astype(np.float32)


class _ChannelRuntime:
    def __init__(self, spec: ChannelSpec, sample_rate: int = 48000) -> None:
        self.spec = spec
        self.buffer = AudioRingBuffer(capacity_frames=sample_rate, channels=2)
        self.delay = SyncDelayLine(sample_rate=sample_rate, max_delay_ms=500.0, channels=2)
        self.volume: float = 1.0
        self.muted: bool = False
        self.device_name: str = ""
        self.active: bool = False
        self.suppressed: bool = False
        self.rms_db: float = -60.0
        self.peak_db: float = -60.0
        self.status_text: str = "Unavailable" if not spec.protocol_supported else "Idle"
        self.capture: WASAPIInputStream | WASAPILoopbackCapture | None = None


class AudioMixerEngine:
    """Mixes active Float32 48 kHz channels on a real-time worker loop."""

    def __init__(
        self,
        config: AudioConfig,
        device_manager: AudioDeviceManager | None = None,
        on_master_pcm16: Callable[[bytes], None] | None = None,
    ) -> None:
        self.config = config
        self.sample_rate = config.sample_rate
        self.block_size = config.buffer_size
        self.device_manager = device_manager or AudioDeviceManager()
        self._on_master_pcm16 = on_master_pcm16

        self._lock = threading.Lock()
        self._channels: dict[str, _ChannelRuntime] = {}
        for spec in CHANNEL_SPECS:
            rt = _ChannelRuntime(spec, self.sample_rate)
            ch_cfg = config.channels.get(spec.key)
            if ch_cfg:
                rt.volume = ch_cfg.volume
                rt.muted = ch_cfg.muted
                rt.device_name = ch_cfg.device_name
                rt.delay.set_delay_ms(ch_cfg.sync_offset_ms)
            self._channels[spec.key] = rt

        self.master_volume = config.master_volume
        self.master_muted = config.master_muted
        self.limiter_enabled = config.limiter_enabled
        self.limiter_ceiling_db = config.limiter_ceiling_db
        self.echo_guard_enabled = config.echo_guard_enabled
        self.master_rms_db = -60.0
        self.master_peak_db = -60.0
        self.clipping_events = 0
        self.echo_guard_note = "Echo guard ready."

        self._running = False
        self._mix_thread: threading.Thread | None = None
        self._monitor_stream = None

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._mix_thread = threading.Thread(target=self._mix_loop, name="audio-mixer", daemon=True)
        self._mix_thread.start()
        log.info("Audio mixer engine started (%d Hz, Float32, block=%d)", self.sample_rate, self.block_size)

    def stop(self) -> None:
        self._running = False
        for key in list(self._channels.keys()):
            self.stop_channel_capture(key)
        self._stop_monitor()
        if self._mix_thread and self._mix_thread.is_alive():
            self._mix_thread.join(timeout=1.5)
        self._mix_thread = None
        log.info("Audio mixer engine stopped.")

    def set_channel_volume(self, key: str, volume: float) -> None:
        if key in self._channels:
            self._channels[key].volume = max(0.0, min(1.5, float(volume)))

    def set_channel_muted(self, key: str, muted: bool) -> None:
        if key in self._channels:
            self._channels[key].muted = bool(muted)

    def set_channel_sync_offset(self, key: str, offset_ms: float) -> None:
        if key in self._channels:
            self._channels[key].delay.set_delay_ms(offset_ms)

    def set_master_volume(self, volume: float) -> None:
        self.master_volume = max(0.0, min(1.5, float(volume)))

    def set_master_muted(self, muted: bool) -> None:
        self.master_muted = bool(muted)

    def set_limiter(self, enabled: bool, ceiling_db: float = -1.0) -> None:
        self.limiter_enabled = bool(enabled)
        self.limiter_ceiling_db = max(-12.0, min(-0.1, float(ceiling_db)))

    def set_echo_guard(self, enabled: bool) -> None:
        self.echo_guard_enabled = bool(enabled)

    def push_external_audio(self, key: str, frames_float32: np.ndarray) -> None:
        """Feed real audio frames into a channel (e.g., from AirPlay receiver)."""
        rt = self._channels.get(key)
        if rt is None or not rt.spec.protocol_supported:
            return
        rt.buffer.write(frames_float32)
        rt.active = True
        rt.status_text = "Receiving"

    def start_channel_capture(self, key: str, device_name: str = "") -> tuple[bool, str]:
        rt = self._channels.get(key)
        if rt is None:
            return False, f"Unknown channel '{key}'."
        if not rt.spec.protocol_supported:
            rt.status_text = "Not exposed by AirPlay"
            return False, rt.spec.availability_note

        self.stop_channel_capture(key)
        rt.device_name = device_name

        if rt.spec.source_kind == "wasapi_loopback":
            cap = WASAPILoopbackCapture(
                target_sample_rate=self.sample_rate,
                on_audio=rt.buffer.write,
            )
            ok = cap.start()
            if ok:
                rt.capture = cap
                rt.active = True
                rt.status_text = "WASAPI Loopback Live"
                return True, rt.status_text
            rt.status_text = f"Error: {cap.last_error}"
            return False, cap.last_error

        if rt.spec.source_kind in ("wasapi_input", "bluetooth"):
            dev = self.device_manager.find_input_by_name(device_name)
            if dev is None and rt.spec.source_kind == "wasapi_input":
                inputs = self.device_manager.input_devices()
                dev = inputs[0] if inputs else None
            if dev is None:
                rt.status_text = "No device selected"
                return False, "No matching Windows input device found."
            cap_in = WASAPIInputStream(
                device_index=dev.index,
                target_sample_rate=self.sample_rate,
                block_size=self.block_size,
                on_audio=rt.buffer.write,
            )
            ok = cap_in.start()
            if ok:
                rt.capture = cap_in
                rt.device_name = dev.name
                rt.active = True
                rt.status_text = f"Live ({dev.default_samplerate} Hz)"
                return True, rt.status_text
            rt.status_text = f"Error: {cap_in.last_error}"
            return False, cap_in.last_error

        rt.status_text = "Waiting for AirPlay audio"
        return False, rt.spec.availability_note

    def stop_channel_capture(self, key: str) -> None:
        rt = self._channels.get(key)
        if rt is None:
            return
        if rt.capture is not None:
            rt.capture.stop()
            rt.capture = None
        if rt.spec.protocol_supported:
            rt.active = False
            rt.buffer.clear()
            rt.rms_db = -60.0
            rt.peak_db = -60.0
            rt.status_text = "Idle"

    def set_monitor_output(self, enabled: bool, device_name: str = "") -> tuple[bool, str]:
        self._stop_monitor()
        if not enabled:
            return True, "Monitor output disabled."
        try:
            import sounddevice as sd

            dev = self.device_manager.find_output_by_name(device_name)
            if dev is None:
                outs = self.device_manager.output_devices()
                dev = outs[0] if outs else None
            if dev is None:
                return False, "No Windows output device found."
            self._monitor_ring = AudioRingBuffer(capacity_frames=self.sample_rate // 2, channels=2)

            def _out_cb(outdata, frames, _time_info, _status):
                outdata[:] = self._monitor_ring.read(frames)

            self._monitor_stream = sd.OutputStream(
                device=dev.index,
                channels=2,
                samplerate=self.sample_rate,
                blocksize=self.block_size,
                dtype="float32",
                latency="low",
                callback=_out_cb,
            )
            self._monitor_stream.start()
            return True, f"Monitoring on {dev.name}"
        except Exception as exc:
            log.warning("Monitor output failed: %s", exc)
            return False, str(exc)

    def _stop_monitor(self) -> None:
        if self._monitor_stream is not None:
            try:
                self._monitor_stream.stop()
                self._monitor_stream.close()
            except Exception:
                pass
            self._monitor_stream = None

    def process_block(self) -> np.ndarray:
        """Mix one block of Float32 stereo frames (public for deterministic unit tests)."""
        ip_rt = self._channels["iphone_audio"]
        bt_rt = self._channels["bluetooth_audio"]
        suppress_bt, guard_note = evaluate_bluetooth_guard(
            echo_guard_enabled=self.echo_guard_enabled,
            iphone_audio_active=ip_rt.active,
            iphone_audio_muted=ip_rt.muted,
            bluetooth_active=bt_rt.active,
            bluetooth_muted=bt_rt.muted,
        )
        bt_rt.suppressed = suppress_bt
        self.echo_guard_note = guard_note

        mix = np.zeros((self.block_size, 2), dtype=np.float32)

        for key, rt in self._channels.items():
            if not rt.spec.protocol_supported or not rt.active:
                rt.rms_db = -60.0
                rt.peak_db = -60.0
                continue
            raw = rt.buffer.read(self.block_size)
            delayed = rt.delay.process(raw)
            gain = 0.0 if (rt.muted or (key == "bluetooth_audio" and suppress_bt)) else rt.volume
            scaled = delayed * gain
            rms_db, peak_db = compute_levels_db(scaled)
            rt.rms_db = rms_db
            rt.peak_db = peak_db
            if gain > 0.0:
                mix += scaled

        if self.master_muted:
            mix.fill(0.0)
        else:
            mix *= self.master_volume

        raw_peak = float(np.max(np.abs(mix))) if mix.size else 0.0
        if raw_peak > 1.0:
            self.clipping_events += 1

        if self.limiter_enabled:
            mix = apply_soft_limiter(mix, self.limiter_ceiling_db)
        else:
            mix = np.clip(mix, -1.0, 1.0).astype(np.float32)

        self.master_rms_db, self.master_peak_db = compute_levels_db(mix)
        return mix

    def meter_snapshot(self) -> dict[str, ChannelMeterState]:
        with self._lock:
            snap = {
                k: ChannelMeterState(
                    rms_db=rt.rms_db,
                    peak_db=rt.peak_db,
                    active=rt.active,
                    suppressed_by_echo_guard=rt.suppressed,
                    status_text=rt.status_text,
                )
                for k, rt in self._channels.items()
            }
            return snap

    def _mix_loop(self) -> None:
        interval = self.block_size / float(self.sample_rate)
        next_tick = time.monotonic()
        while self._running:
            block = self.process_block()
            if self._monitor_stream is not None and hasattr(self, "_monitor_ring"):
                self._monitor_ring.write(block)
            if self._on_master_pcm16 is not None:
                pcm16 = (np.clip(block, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
                try:
                    self._on_master_pcm16(pcm16)
                except Exception:
                    pass
            next_tick += interval
            sleep_for = next_tick - time.monotonic()
            if sleep_for > 0:
                time.sleep(sleep_for)
            else:
                next_tick = time.monotonic()
