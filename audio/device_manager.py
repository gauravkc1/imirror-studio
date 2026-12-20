"""Windows audio device enumeration via WASAPI / PortAudio (sounddevice)."""

from __future__ import annotations

from dataclasses import dataclass

from app.logger import get_logger

log = get_logger("audio.devices")


@dataclass(frozen=True)
class AudioDeviceInfo:
    index: int
    name: str
    hostapi: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: int
    is_loopback_capable: bool = False
    is_bluetooth: bool = False


_BT_KEYWORDS = ("bluetooth", "airpods", "hands-free", "buds", "headset", "bt ", "wireless")


def _looks_bluetooth(name: str) -> bool:
    low = name.lower()
    return any(k in low for k in _BT_KEYWORDS)


class AudioDeviceManager:
    """Enumerates real Windows input, output, loopback, and Bluetooth audio devices."""

    def __init__(self) -> None:
        self._devices: list[AudioDeviceInfo] = []
        self.refresh()

    def refresh(self) -> list[AudioDeviceInfo]:
        try:
            import sounddevice as sd
        except ImportError:
            log.error("sounddevice is not installed; audio device enumeration unavailable.")
            self._devices = []
            return []

        result: list[AudioDeviceInfo] = []
        try:
            hostapis = sd.query_hostapis()
            raw_devices = sd.query_devices()
        except Exception as exc:
            log.error("Failed to query audio devices: %s", exc)
            self._devices = []
            return []

        # Prefer WASAPI host API entries when available
        wasapi_indices = [
            i for i, api in enumerate(hostapis) if "WASAPI" in api.get("name", "").upper()
        ]
        target_apis = set(wasapi_indices) if wasapi_indices else set(range(len(hostapis)))

        for idx, dev in enumerate(raw_devices):
            api_idx = dev.get("hostapi", -1)
            if api_idx not in target_apis:
                continue
            name = str(dev.get("name", f"Device {idx}"))
            api_name = hostapis[api_idx].get("name", "Unknown")
            in_ch = int(dev.get("max_input_channels", 0))
            out_ch = int(dev.get("max_output_channels", 0))
            sr = int(dev.get("default_samplerate", 48000))
            result.append(
                AudioDeviceInfo(
                    index=idx,
                    name=name,
                    hostapi=api_name,
                    max_input_channels=in_ch,
                    max_output_channels=out_ch,
                    default_samplerate=sr,
                    is_loopback_capable=(out_ch > 0 and "WASAPI" in api_name.upper()),
                    is_bluetooth=_looks_bluetooth(name),
                )
            )

        self._devices = result
        return list(result)

    def all_devices(self) -> list[AudioDeviceInfo]:
        return list(self._devices)

    def input_devices(self) -> list[AudioDeviceInfo]:
        return [d for d in self._devices if d.max_input_channels > 0]

    def output_devices(self) -> list[AudioDeviceInfo]:
        return [d for d in self._devices if d.max_output_channels > 0]

    def loopback_devices(self) -> list[AudioDeviceInfo]:
        return [d for d in self._devices if d.is_loopback_capable]

    def bluetooth_input_devices(self) -> list[AudioDeviceInfo]:
        return [d for d in self._devices if d.max_input_channels > 0 and d.is_bluetooth]

    def find_input_by_name(self, name: str) -> AudioDeviceInfo | None:
        if not name:
            return None
        for d in self.input_devices():
            if d.name == name:
                return d
        return None

    def find_output_by_name(self, name: str) -> AudioDeviceInfo | None:
        if not name:
            return None
        for d in self.output_devices():
            if d.name == name:
                return d
        return None
