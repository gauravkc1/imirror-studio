# Third-Party Dependencies & Licenses

| Component | License | Role | Bundled? |
|---|---|---|---|
| Python 3.11+ / 3.12+ | PSF-2.0 | Runtime | Via PyInstaller build |
| PySide6 / Qt 6 | LGPLv3 | Desktop UI | Pip dependency |
| NumPy | BSD-3-Clause | Audio/video array processing | Pip dependency |
| sounddevice | MIT | PortAudio WASAPI audio I/O | Pip dependency |
| soxr | LGPLv2.1+ | 48 kHz audio resampling | Pip dependency |
| psutil | BSD-3-Clause | System diagnostics | Pip dependency |
| zeroconf *(optional)* | LGPLv2.1 | mDNS/DNS-SD discovery | Optional pip |
| cryptography *(optional)* | Apache-2.0 / BSD | Ed25519/X25519 AirPlay pairing | Optional pip |
| pyvirtualcam *(optional)* | GPLv2 | OBS Virtual Camera output | Optional pip |
| FFmpeg *(external)* | LGPLv2.1+ / GPLv2+ | H.264/H.265 HW decoding | External binary (separate process) |
| UxPlay *(external)* | GPLv3 | AirPlay 2 FairPlay v3 receiver | External binary (separate process) |
| Apple Bonjour *(optional)* | Apple Proprietary | Optional system mDNS | User-installed only |

> **GPL Compliance Note:** `UxPlay` is GPLv3. iMirror Studio invokes `uxplay.exe` strictly as a separate user-installed subprocess and does not link GPLv3 source code into its Python modules.
