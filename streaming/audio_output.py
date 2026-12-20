"""Audio output routing diagnostics for OBS Studio & Streamlabs Desktop."""

from __future__ import annotations

from dataclasses import dataclass

from audio.device_manager import AudioDeviceManager


@dataclass
class AudioOutputInfo:
    obs_browser_ws_active: bool
    obs_audio_clients: int
    virtual_cable_detected: bool
    virtual_cable_name: str
    note: str


_VIRTUAL_KEYWORDS = ("vb-audio", "cable", "voicemeeter", "virtual audio", "steam streaming")


def inspect_audio_output(
    device_manager: AudioDeviceManager,
    ws_active: bool,
    ws_audio_clients: int,
) -> AudioOutputInfo:
    cable_name = ""
    for dev in device_manager.output_devices():
        low = dev.name.lower()
        if any(k in low for k in _VIRTUAL_KEYWORDS):
            cable_name = dev.name
            break

    if cable_name:
        note = (
            f"Detected virtual audio device '{cable_name}'. You can route monitor output "
            "to it, or use the OBS Browser Source WebSocket audio stream directly."
        )
    else:
        note = (
            "No third-party virtual audio cable detected. OBS Browser Source receives "
            "mixed 48 kHz PCM16 audio over ws://127.0.0.1:<port>/audio. Enable "
            "'Control audio via OBS' in Browser Source properties to mix it inside OBS."
        )
    return AudioOutputInfo(
        obs_browser_ws_active=ws_active,
        obs_audio_clients=ws_audio_clients,
        virtual_cable_detected=bool(cable_name),
        virtual_cable_name=cable_name,
        note=note,
    )
