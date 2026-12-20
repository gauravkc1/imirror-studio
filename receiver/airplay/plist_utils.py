"""AirPlay receiver protocol helpers (mDNS TXT records and binary plists)."""

from __future__ import annotations

import plistlib
from typing import Any


# Feature flags bitmask (subset advertised by AppleTV3,2 / AirPlay mirroring receivers)
AIRPLAY_FEATURES_HEX = "0x5A7FFFF7,0x1E"
AIRPLAY_SRCVERS = "220.68"
AIRPLAY_MODEL = "AppleTV3,2"
AIRPLAY_PI = "b08f5a79-db29-4384-b456-a4784d9e6055"


def build_airplay_txt_records(device_id: str, public_key_hex: str = "") -> dict[str, str]:
    """Return mDNS TXT records for _airplay._tcp.local."""
    txt = {
        "deviceid": device_id,
        "features": AIRPLAY_FEATURES_HEX,
        "flags": "0x4",
        "model": AIRPLAY_MODEL,
        "pi": AIRPLAY_PI,
        "srcvers": AIRPLAY_SRCVERS,
        "vv": "2",
        "rhd": "5.6.0.0",
    }
    if public_key_hex:
        txt["pk"] = public_key_hex
    return txt


def build_raop_txt_records(public_key_hex: str = "") -> dict[str, str]:
    """Return mDNS TXT records for _raop._tcp.local."""
    txt = {
        "ch": "2",
        "cn": "0,1,2,3",
        "da": "true",
        "et": "0,3,5",
        "ft": AIRPLAY_FEATURES_HEX,
        "md": "0,1,2",
        "am": AIRPLAY_MODEL,
        "pw": "false",
        "rhd": "5.6.0.0",
        "sf": "0x4",
        "sr": "44100",
        "ss": "16",
        "sv": "false",
        "tp": "UDP",
        "txtvers": "1",
        "vn": "65537",
        "vs": AIRPLAY_SRCVERS,
        "vv": "2",
    }
    if public_key_hex:
        txt["pk"] = public_key_hex
    return txt


def build_server_info_plist(
    device_id: str,
    name: str,
    max_width: int = 1920,
    max_height: int = 1080,
    max_fps: int = 60,
    public_key: bytes = b"",
) -> bytes:
    """Build binary plist response for AirPlay GET /info."""
    info: dict[str, Any] = {
        "audioFormats": [
            {"audioInputFormats": 67108860, "audioOutputFormats": 67108860, "type": 100},
            {"audioInputFormats": 67108860, "audioOutputFormats": 67108860, "type": 101},
        ],
        "audioLatencies": [
            {"audioType": "default", "inputLatencyMicros": False, "outputLatencyMicros": 400000, "type": 100},
            {"audioType": "media", "inputLatencyMicros": False, "outputLatencyMicros": 400000, "type": 101},
        ],
        "deviceID": device_id,
        "displays": [
            {
                "features": 14,
                "height": max_height,
                "heightPhysical": False,
                "heightPixels": max_height,
                "maxFPS": max_fps,
                "overscanned": False,
                "refreshRate": 1.0 / max_fps,
                "rotation": False,
                "uuid": "e5f7a68d-7b0f-4305-984b-974f677a150b",
                "width": max_width,
                "widthPhysical": False,
                "widthPixels": max_width,
            }
        ],
        "features": 0x1E5A7FFFF7,
        "keepAliveLowPower": 1,
        "keepAliveSendStatsAsBody": 1,
        "macAddress": device_id,
        "model": AIRPLAY_MODEL,
        "name": name,
        "pi": AIRPLAY_PI,
        "sourceVersion": AIRPLAY_SRCVERS,
        "statusFlags": 68,
        "vv": 2,
    }
    if public_key:
        info["pk"] = public_key
    return plistlib.dumps(info, fmt=plistlib.FMT_BINARY)


def parse_plist_body(body: bytes) -> dict[str, Any] | None:
    """Safely parse binary or XML plist body from AirPlay requests."""
    if not body:
        return None
    try:
        parsed = plistlib.loads(body)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except Exception:
        return None


def dump_binary_plist(payload: dict[str, Any]) -> bytes:
    return plistlib.dumps(payload, fmt=plistlib.FMT_BINARY)
