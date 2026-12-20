"""System, dependency, network, and media capability diagnostics."""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from app.logger import get_logger

log = get_logger("diagnostics")


@dataclass
class CheckResult:
    name: str
    status: str  # "ok", "warn", "missing"
    detail: str
    hint: str = ""


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def find_ffmpeg(explicit_path: str = "") -> str | None:
    if explicit_path and Path(explicit_path).is_file():
        return explicit_path
    found = shutil.which("ffmpeg")
    if found:
        return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    common_paths = [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
        str(Path(local_app) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"),
    ]
    for path in common_paths:
        if path and Path(path).is_file():
            return path
    if local_app:
        winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            for match in winget_pkgs.glob("Gyan.FFmpeg*/**/ffmpeg.exe"):
                if match.is_file():
                    return str(match)
    return None


def find_uxplay(explicit_path: str = "") -> str | None:
    if explicit_path and Path(explicit_path).is_file():
        return explicit_path
    for name in ("uxplay", "uxplay.exe", "uxplay-windows", "uxplay-windows.exe"):
        found = shutil.which(name)
        if found:
            return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    common_paths = [
        str(Path(prog_files) / "uxplay-windows" / "uxplay-windows.exe"),
        str(Path(prog_files) / "uxplay-windows" / "uxplay.exe"),
        str(Path(prog_files) / "UxPlay" / "uxplay.exe"),
        str(Path(local_app) / "Programs" / "uxplay-windows" / "uxplay-windows.exe"),
        str(Path(local_app) / "Programs" / "uxplay-windows" / "uxplay.exe"),
        str(Path.cwd() / "third_party" / "uxplay" / "uxplay.exe"),
    ]
    for path in common_paths:
        if path and Path(path).is_file():
            return path
    return None


def probe_ffmpeg_hwaccels(ffmpeg_path: str | None) -> list[str]:
    if not ffmpeg_path:
        return []
    try:
        proc = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-hwaccels"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        return [l for l in lines if l.lower() != "hardware acceleration methods:"]
    except Exception as exc:
        log.debug("Failed to probe FFmpeg hwaccels: %s", exc)
        return []


def run_diagnostics(ffmpeg_override: str = "", uxplay_override: str = "") -> list[CheckResult]:
    results: list[CheckResult] = []

    os_label = f"{platform.system()} {platform.release()} ({platform.machine()})"
    is_win_x64 = sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64")
    results.append(
        CheckResult(
            name="Operating System",
            status="ok" if is_win_x64 else "warn",
            detail=os_label,
            hint="" if is_win_x64 else "Target platform is Windows 10/11 64-bit (x64).",
        )
    )

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    results.append(
        CheckResult(
            name="Python Runtime",
            status="ok" if sys.version_info >= (3, 11) else "warn",
            detail=py_ver,
            hint="Python 3.12+ recommended." if sys.version_info < (3, 12) else "",
        )
    )

    for pkg, required, desc in [
        ("PySide6", True, "Desktop UI"),
        ("numpy", True, "Audio/video buffers"),
        ("sounddevice", True, "WASAPI audio I/O"),
        ("soxr", False, "48 kHz audio resampler"),
        ("zeroconf", False, "mDNS discovery (stdlib fallback active)"),
        ("cryptography", False, "AirPlay Ed25519/X25519 pairing crypto"),
        ("pyvirtualcam", False, "OBS Virtual Camera output"),
        ("cv2", False, "Fast JPEG encoding (Qt fallback active)"),
    ]:
        present = _has_module(pkg)
        results.append(
            CheckResult(
                name=f"Python: {pkg}",
                status="ok" if present else ("missing" if required else "warn"),
                detail=f"{'Installed' if present else 'Not installed'} — {desc}",
                hint="" if present else f"Install with: pip install {pkg}",
            )
        )

    ffmpeg = find_ffmpeg(ffmpeg_override)
    if ffmpeg:
        hw = probe_ffmpeg_hwaccels(ffmpeg)
        results.append(
            CheckResult(
                name="FFmpeg",
                status="ok",
                detail=f"{ffmpeg} (hwaccel: {', '.join(hw) if hw else 'software'})",
            )
        )
    else:
        results.append(
            CheckResult(
                name="FFmpeg",
                status="warn",
                detail="Not found on PATH",
                hint="Install FFmpeg (winget install Gyan.FFmpeg) or set path in Settings for H.264/H.265 decoding.",
            )
        )

    uxplay = find_uxplay(uxplay_override)
    if uxplay:
        results.append(
            CheckResult(
                name="UxPlay Receiver Engine (GPLv3)",
                status="ok",
                detail=uxplay,
            )
        )
    else:
        results.append(
            CheckResult(
                name="UxPlay Receiver Engine (GPLv3)",
                status="warn",
                detail="Not detected",
                hint="Built-in mDNS/RTSP server handles discovery & pairing negotiation. "
                "Install UxPlay for Windows (leapbtw/uxplay-windows) to enable full FairPlay v3 video decryption.",
            )
        )

    return results
