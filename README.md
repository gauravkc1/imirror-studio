# iMirror Studio (Windows x64)

Windows-based iPhone screen mirroring receiver, real-time WASAPI audio mixer, and OBS Studio / Streamlabs integration studio.

> **Important:** iMirror Studio targets **Windows 10 / Windows 11 (64-bit, x64)** and does **not** require installing an iPhone app, iOS configuration profile, jailbreak, or developer mode for wireless AirPlay Screen Mirroring.

---

## Current Feature Status

| Feature | Status | Notes |
|---|---|---|
| Windows interface | Implemented | PySide6 dark studio UI (Dashboard, Mirroring, Audio Mixer, Streaming, Recording, Devices, Settings, About) |
| AirPlay discovery | Implemented | mDNS advertiser (`_airplay._tcp.local.` & `_raop._tcp.local.`) via `zeroconf` or built-in RFC 6762 responder |
| AirPlay connection | Implemented | Native RTSP/HTTP control server + managed UxPlay (GPLv3) FairPlay v3 bridge |
| iPhone video reception | Blocked | Requires UxPlay (`uxplay.exe`, GPLv3) installed on Windows + physical iPhone test |
| Video rendering | Implemented | Qt RGB renderer, FFmpeg HW decoder (`d3d11va`/`cuda`/`qsv`/`amf`), Win32 window capture for UxPlay |
| WASAPI capture | Implemented | `sounddevice` WASAPI mic input + native ctypes COM WASAPI loopback capture |
| Audio mixing | Implemented | 48 kHz Float32 6-channel bus, ring buffers, sync delay (ms), RMS/peak meters, soft limiter |
| Bluetooth fallback | Implemented | Selectable Bluetooth/fallback input with duplicate-source echo guard |
| OBS video | Implemented | Local MJPEG stream at `http://127.0.0.1:8765/obs/` |
| OBS audio | Implemented | Live PCM16 stereo WebSocket audio stream (`ws://127.0.0.1:8766/audio`) decoded by Browser Source |
| USB mirroring | Blocked | Apple CoreMediaIO USB protocol requires driver switching (`libusb`/UsbDk); hardware detector implemented |
| Windows installer | Implemented | PyInstaller `.spec`, Inno Setup `.iss`, and `build_windows.ps1` |

Statuses follow the strict engineering policy: nothing is marked **Tested** on real hardware until verified with a physical iPhone.

---

## Quick Start (Development)

```powershell
# Using Python 3.11+ / 3.12+ virtual environment
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

After setup, start the app without opening Visual Studio Code by double-clicking
`Start iMirror Studio.bat` in the project folder. This uses the project's `.venv`;
keep the project folder and its `.venv` together.

For full **FairPlay v3 encrypted iPhone AirPlay 2 mirroring** on Windows:
1. Install a Windows build of **UxPlay** (GPLv3), such as `leapbtw/uxplay-windows`, or compile `FDH2/UxPlay` via MSYS2.
2. In **iMirror Studio → Settings → Connection**, leave **Receiver Backend** on `auto` (or browse directly to `uxplay.exe`).
3. Ensure Windows Firewall allows **Private network** access for UDP `5353` (mDNS) and TCP `7000` (RTSP).
4. Optional for H.264/H.265 decoding: install FFmpeg (`winget install Gyan.FFmpeg`).

---

## OBS Studio & Streamlabs Setup

1. Open **iMirror Studio → Streaming** and ensure the local server is running.
2. Copy the Browser Source URL: `http://127.0.0.1:8765/obs/`
   - Append `?transparent=1` to hide the waiting overlay when disconnected.
   - Append `?audio=0` if you route audio separately via a virtual audio cable.
3. In **OBS Studio** or **Streamlabs Desktop**:
   - Add Source → **Browser** (`Browser Source`).
   - Paste `http://127.0.0.1:8765/obs/`.
   - Width: `1080`, Height: `1920` (portrait) or `1920 x 1080` (landscape), FPS: `60`.
   - Enable **Control audio via OBS** to expose the mixed 48 kHz audio stream as a mixer fader.

---

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Module layout and data flow
- [docs/AIRPLAY_PROTOCOL_NOTES.md](docs/AIRPLAY_PROTOCOL_NOTES.md) — mDNS, RTSP, pairing, and FairPlay v3 limits
- [docs/USB_INVESTIGATION.md](docs/USB_INVESTIGATION.md) — Why USB tethering != USB screen mirroring on Windows
- [docs/OBS_STREAMLABS_GUIDE.md](docs/OBS_STREAMLABS_GUIDE.md) — OBS/Streamlabs video & audio delivery paths
- [docs/LICENSES.md](docs/LICENSES.md) — Third-party libraries and licenses
