"""Bluetooth fallback audio input management and echo-duplicate prevention."""

from __future__ import annotations

from dataclasses import dataclass

from audio.device_manager import AudioDeviceInfo, AudioDeviceManager


@dataclass
class BluetoothFallbackStatus:
    available_devices: list[AudioDeviceInfo]
    selected_device: str
    echo_guard_triggered: bool
    note: str


def evaluate_bluetooth_guard(
    echo_guard_enabled: bool,
    iphone_audio_active: bool,
    iphone_audio_muted: bool,
    bluetooth_active: bool,
    bluetooth_muted: bool,
) -> tuple[bool, str]:
    """Return (should_suppress_bluetooth, explanation) to prevent duplicate audio."""
    if not echo_guard_enabled:
        return False, "Echo guard disabled."
    if iphone_audio_active and not iphone_audio_muted and bluetooth_active and not bluetooth_muted:
        return (
            True,
            "Echo guard active: iPhone mirrored audio is live, so Bluetooth fallback "
            "is suppressed to prevent duplicate game audio.",
        )
    return False, "No duplicate audio conflict."


def inspect_bluetooth_inputs(device_manager: AudioDeviceManager, selected_name: str) -> BluetoothFallbackStatus:
    bt_devs = device_manager.bluetooth_input_devices()
    if bt_devs:
        note = (
            f"Found {len(bt_devs)} Bluetooth-capable Windows audio input(s). "
            "Pair your iPhone via Windows Bluetooth A2DP sink/fallback if AirPlay audio is unavailable."
        )
    else:
        note = (
            "No Bluetooth audio input detected. You can still select any Windows "
            "audio input device as a fallback source."
        )
    return BluetoothFallbackStatus(
        available_devices=bt_devs,
        selected_device=selected_name,
        echo_guard_triggered=False,
        note=note,
    )
