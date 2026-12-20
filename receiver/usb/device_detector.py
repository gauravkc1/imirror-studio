"""Windows USB Apple device detector (VID_05AC) & honest capability reporting.

IMPORTANT:
- Detecting an iPhone on USB (or detecting Apple Mobile Device Ethernet USB
  tethering) is NOT native USB screen mirroring.
- Direct iPhone USB screen mirroring on Windows requires switching the device
  into Apple's proprietary QuickTime/CoreMediaIO AV streaming USB configuration
  via libusb/UsbDk control transfers within a ~500 ms race window, plus
  Apple Mobile Device Support drivers and (on iOS 16+) Developer Mode enabled.
- Therefore, this module honestly reports detected hardware and documents why
  USB mirroring is marked unavailable/blocked unless a native driver backend is
  installed and tested.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

from app.logger import get_logger

log = get_logger("receiver.usb")

APPLE_VID = "05AC"
KNOWN_APPLE_PIDS = {
    "12A8": "iPhone (Composite / USBMux)",
    "12AB": "iPad (Composite / USBMux)",
    "12AC": "iPad (Composite)",
    "12A0": "iPhone 4",
    "12A2": "iPhone 4S",
    "12A4": "iPhone 5",
    "12A6": "iPhone 5 (Recovery)",
    "1281": "Apple Mobile Device (Recovery Mode)",
    "1227": "Apple Mobile Device (DFU Mode)",
}


@dataclass
class AppleUSBDevice:
    name: str
    instance_id: str
    vid: str
    pid: str
    status: str
    device_class: str
    is_network_tether: bool
    mirroring_supported: bool = False
    limitation: str = (
        "Direct native USB screen mirroring requires CoreMediaIO/QuickTime USB "
        "protocol + WinUSB/UsbDk driver switching (and Developer Mode on iOS 16+). "
        "No screen frames are received over USB by this detector."
    )


def parse_pnp_json(raw_json: str) -> list[AppleUSBDevice]:
    """Parse PowerShell Get-PnpDevice JSON output into AppleUSBDevice objects."""
    if not raw_json or not raw_json.strip():
        return []
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        return []

    if isinstance(data, dict):
        items = [data]
    elif isinstance(data, list):
        items = data
    else:
        return []

    devices: list[AppleUSBDevice] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        inst = str(item.get("InstanceId") or "")
        if not inst or inst in seen:
            continue
        if f"VID_{APPLE_VID}" not in inst.upper():
            continue
        seen.add(inst)

        pid = _extract_pid(inst)
        friendly = str(item.get("FriendlyName") or KNOWN_APPLE_PIDS.get(pid, "Apple USB Device"))
        status = str(item.get("Status") or "Unknown")
        cls = str(item.get("Class") or "")
        is_net = (
            cls.lower() == "net"
            or "ethernet" in friendly.lower()
            or "rndis" in friendly.lower()
            or "tether" in friendly.lower()
        )
        devices.append(
            AppleUSBDevice(
                name=friendly,
                instance_id=inst,
                vid=APPLE_VID,
                pid=pid,
                status=status,
                device_class=cls,
                is_network_tether=is_net,
            )
        )
    return devices


def _extract_pid(instance_id: str) -> str:
    upper = instance_id.upper()
    idx = upper.find("PID_")
    if idx >= 0 and len(upper) >= idx + 8:
        return upper[idx + 4 : idx + 8]
    return "UNKNOWN"


def parse_pnputil_output(raw_text: str) -> list[AppleUSBDevice]:
    """Parse `pnputil /enum-devices /connected` text output for Apple VID_05AC."""
    if not raw_text:
        return []

    devices: list[AppleUSBDevice] = []
    seen: set[str] = set()
    block: dict[str, str] = {}

    def _flush() -> None:
        inst = block.get("instance id", "")
        if not inst or inst in seen or f"VID_{APPLE_VID}" not in inst.upper():
            block.clear()
            return
        seen.add(inst)
        pid = _extract_pid(inst)
        friendly = block.get("device description") or KNOWN_APPLE_PIDS.get(pid, "Apple USB Device")
        cls = block.get("class name", "")
        raw_status = block.get("status", "Unknown")
        status = "OK" if raw_status.lower() == "started" else raw_status
        is_net = (
            cls.lower() == "net"
            or "ethernet" in friendly.lower()
            or "rndis" in friendly.lower()
            or "tether" in friendly.lower()
        )
        devices.append(
            AppleUSBDevice(
                name=friendly,
                instance_id=inst,
                vid=APPLE_VID,
                pid=pid,
                status=status,
                device_class=cls,
                is_network_tether=is_net,
            )
        )
        block.clear()

    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            if block:
                _flush()
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            k = key.strip().lower()
            if k == "instance id" and block:
                _flush()
            block[k] = val.strip()
    if block:
        _flush()
    return devices


def _format_usb_summary(devices: list[AppleUSBDevice]) -> str:
    if not devices:
        return "No Apple USB device (VID_05AC) currently detected."
    tether_count = sum(1 for d in devices if d.is_network_tether)
    msg = f"Detected {len(devices)} Apple USB interface(s)"
    if tether_count:
        msg += f" ({tether_count} USB network tethering interface — NOT native video mirroring)"
    return msg


def scan_apple_usb_devices() -> tuple[list[AppleUSBDevice], str]:
    """Scan connected Windows USB PnP devices for Apple VID_05AC.

    Tries `pnputil /enum-devices /connected` first (fast, no WMI/CIM needed),
    then falls back to PowerShell `Get-PnpDevice`.
    """
    if os.name != "nt":
        return [], "USB PnP scanning is only supported on Windows."

    # 1. Fast CIM-free pnputil scan
    try:
        proc = subprocess.run(
            ["pnputil.exe", "/enum-devices", "/connected"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if proc.returncode == 0 and proc.stdout:
            devices = parse_pnputil_output(proc.stdout)
            return devices, _format_usb_summary(devices)
    except Exception as exc:
        log.debug("pnputil scan unavailable, falling back to Get-PnpDevice: %s", exc)

    # 2. Fallback: PowerShell Get-PnpDevice
    ps_cmd = (
        "Get-PnpDevice -PresentOnly | "
        "Where-Object { $_.InstanceId -like '*VID_05AC*' } | "
        "Select-Object FriendlyName, InstanceId, Status, Class | "
        "ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if proc.returncode != 0:
            err = (proc.stderr or "").strip()
            return [], f"PnP query unavailable: {err or f'exit {proc.returncode}'}"
        devices = parse_pnp_json(proc.stdout)
        return devices, _format_usb_summary(devices)
    except subprocess.TimeoutExpired:
        return [], "USB PnP scan timed out."
    except Exception as exc:
        log.debug("USB scan failed: %s", exc)
        return [], f"USB scan error: {exc}"
