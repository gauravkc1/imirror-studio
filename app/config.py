"""Persistent configuration management for iMirror Studio."""

from __future__ import annotations

import json
import os
import platform
import socket
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CONFIG_DIR = Path(
    os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
) / "iMirror Studio"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.json"


def default_computer_name() -> str:
    """Return a clean AirPlay receiver name derived from the Windows hostname."""
    hostname = socket.gethostname().strip() or platform.node().strip() or "Windows-PC"
    return f"iMirror ({hostname})"


def default_device_id() -> str:
    """Generate a stable pseudo-MAC address suitable for AirPlay mDNS records."""
    raw = uuid.getnode()
    octets = [(raw >> (8 * i)) & 0xFF for i in reversed(range(6))]
    # Set locally administered bit to avoid collisions with real NIC MACs.
    octets[0] = (octets[0] | 0x02) & 0xFE
    return ":".join(f"{b:02X}" for b in octets)


@dataclass
class ChannelConfig:
    """Persistent settings for one audio mixer channel."""

    device_name: str = ""
    volume: float = 1.0  # 0.0 to 1.5 (150% max boost)
    muted: bool = False
    sync_offset_ms: float = 0.0
    monitor: bool = False


@dataclass
class VideoConfig:
    max_width: int = 1920
    max_height: int = 1080
    target_fps: int = 60
    hw_accel: str = "auto"  # auto, d3d11va, cuda, qsv, amf, none
    scaling_mode: str = "fit"  # fit, fill, stretch, native
    preserve_aspect_ratio: bool = True
    ffmpeg_path: str = ""


@dataclass
class AudioConfig:
    sample_rate: int = 48000
    buffer_size: int = 480  # 10 ms at 48 kHz
    master_volume: float = 1.0
    master_muted: bool = False
    limiter_enabled: bool = True
    limiter_ceiling_db: float = -1.0
    echo_guard_enabled: bool = True  # Prevent duplicate iPhone + Bluetooth audio
    monitor_device_name: str = ""
    monitor_enabled: bool = False
    channels: dict[str, ChannelConfig] = field(
        default_factory=lambda: {
            "iphone_audio": ChannelConfig(volume=1.0),
            "iphone_mic": ChannelConfig(volume=1.0, muted=True),
            "teammate_voice": ChannelConfig(volume=1.0, muted=True),
            "windows_mic": ChannelConfig(volume=1.0),
            "desktop_audio": ChannelConfig(volume=0.8),
            "bluetooth_audio": ChannelConfig(volume=1.0, muted=True),
        }
    )


@dataclass
class ReceiverConfig:
    receiver_name: str = field(default_factory=default_computer_name)
    device_id: str = field(default_factory=default_device_id)
    rtsp_port: int = 7000
    raop_port: int = 5000
    backend: str = "auto"  # auto, native, uxplay
    uxplay_path: str = ""
    auto_start_discovery: bool = True
    auto_reconnect: bool = True
    require_pin: bool = False
    advertise_mdns: bool = True
    preferred_interface_ip: str = ""
    capture_external_window: bool = True


@dataclass
class StreamingConfig:
    obs_host: str = "127.0.0.1"
    obs_port: int = 8765
    auto_start_obs_server: bool = True
    jpeg_quality: int = 82
    obs_target_fps: int = 60
    enable_audio_stream: bool = True
    enable_virtual_camera: bool = False
    recording_dir: str = field(
        default_factory=lambda: str(Path.home() / "Videos" / "iMirror Studio")
    )
    recording_container: str = "mp4"


@dataclass
class GeneralConfig:
    launch_on_startup: bool = False
    start_minimized: bool = False
    theme: str = "dark"
    check_dependencies_on_start: bool = True
    log_level: str = "INFO"


@dataclass
class AppConfig:
    """Top-level persisted application configuration."""

    version: int = 1
    general: GeneralConfig = field(default_factory=GeneralConfig)
    receiver: ReceiverConfig = field(default_factory=ReceiverConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    streaming: StreamingConfig = field(default_factory=StreamingConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        cfg = cls()
        if not isinstance(data, dict):
            return cfg

        _apply_dataclass(cfg.general, data.get("general"))
        _apply_dataclass(cfg.receiver, data.get("receiver"))
        _apply_dataclass(cfg.video, data.get("video"))
        _apply_dataclass(cfg.streaming, data.get("streaming"))

        audio_data = data.get("audio")
        if isinstance(audio_data, dict):
            channels_data = audio_data.get("channels")
            audio_scalar = {k: v for k, v in audio_data.items() if k != "channels"}
            _apply_dataclass(cfg.audio, audio_scalar)
            if isinstance(channels_data, dict):
                for ch_key, ch_vals in channels_data.items():
                    if ch_key in cfg.audio.channels and isinstance(ch_vals, dict):
                        _apply_dataclass(cfg.audio.channels[ch_key], ch_vals)

        cfg.validate()
        return cfg

    def validate(self) -> None:
        """Clamp out-of-range values to safe runtime bounds."""
        self.receiver.rtsp_port = _clamp_port(self.receiver.rtsp_port, 7000)
        self.receiver.raop_port = _clamp_port(self.receiver.raop_port, 5000)
        self.streaming.obs_port = _clamp_port(self.streaming.obs_port, 8765)
        self.streaming.obs_host = "127.0.0.1"  # Enforce local-only binding.
        self.streaming.jpeg_quality = max(30, min(98, int(self.streaming.jpeg_quality)))
        self.streaming.obs_target_fps = max(5, min(60, int(self.streaming.obs_target_fps)))

        self.video.target_fps = max(15, min(120, int(self.video.target_fps)))
        self.video.max_width = max(320, min(3840, int(self.video.max_width)))
        self.video.max_height = max(240, min(2160, int(self.video.max_height)))
        if self.video.hw_accel not in ("auto", "d3d11va", "cuda", "qsv", "amf", "none"):
            self.video.hw_accel = "auto"

        if self.audio.sample_rate not in (44100, 48000):
            self.audio.sample_rate = 48000
        self.audio.buffer_size = max(128, min(4096, int(self.audio.buffer_size)))
        self.audio.master_volume = max(0.0, min(1.5, float(self.audio.master_volume)))
        self.audio.limiter_ceiling_db = max(
            -12.0, min(-0.1, float(self.audio.limiter_ceiling_db))
        )
        for ch in self.audio.channels.values():
            ch.volume = max(0.0, min(1.5, float(ch.volume)))
            ch.sync_offset_ms = max(-500.0, min(500.0, float(ch.sync_offset_ms)))


def _apply_dataclass(target: Any, source: Any) -> None:
    if not isinstance(source, dict):
        return
    for key, value in source.items():
        if hasattr(target, key):
            setattr(target, key, value)


def _clamp_port(value: Any, fallback: int) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError):
        return fallback
    return port if 1024 <= port <= 65535 else fallback


class ConfigManager:
    """Loads, saves, and persists AppConfig JSON cleanly."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_CONFIG_FILE
        self.config = AppConfig()

    def load(self) -> AppConfig:
        if not self.path.exists():
            self.config = AppConfig()
            self.save()
            return self.config
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.config = AppConfig.from_dict(raw)
        except (OSError, json.JSONDecodeError, ValueError):
            self.config = AppConfig()
        return self.config

    def save(self) -> None:
        self.config.validate()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.config.to_dict(), indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            fallback = Path(__file__).resolve().parent.parent / ".imirror_data" / "config.json"
            fallback.parent.mkdir(parents=True, exist_ok=True)
            self.path = fallback
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.config.to_dict(), indent=2), encoding="utf-8")
            tmp.replace(self.path)

    def reset(self) -> AppConfig:
        self.config = AppConfig()
        self.save()
        return self.config
