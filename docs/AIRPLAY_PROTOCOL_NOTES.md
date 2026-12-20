# AirPlay Receiver Protocol Notes

## Protocols Required for Wireless Screen Mirroring (No iPhone App)

1. **mDNS / DNS-SD Discovery (UDP 5353, multicast `224.0.0.251`)**
   - `_airplay._tcp.local.` (TCP 7000) — screen mirroring discovery and TXT flags (`deviceid`, `features`, `flags`, `model`, `pi`, `pk`, `srcvers`, `vv`).
   - `_raop._tcp.local.` (TCP 5000) — AirTunes/audio service record (`<MAC>@<Name>`).
   - Implemented in `receiver/discovery/mdns_service.py` (`zeroconf` preferred, built-in RFC 6762 responder fallback).

2. **Extended RTSP / HTTP Control Plane (TCP 7000)**
   - `GET /info` returns a binary plist (`bplist00`) advertising display dimensions, FPS, audio formats, and capabilities.
   - `OPTIONS`, `GET_PARAMETER`, `SET_PARAMETER`, `POST /feedback`, `SETUP`, `RECORD`, `FLUSH`, `TEARDOWN`.
   - Implemented in `receiver/airplay/rtsp_server.py` and `receiver/airplay/plist_utils.py`.

3. **Pairing & FairPlay SAP v3 (`pair-setup`, `pair-verify`, `fp-setup`)**
   - Transient pairing uses Ed25519 + X25519 ECDH (`cryptography`).
   - Modern iOS (iOS 9–18) requires **FairPlay SAP v3** (`POST /fp-setup`) to exchange the AES-128-CTR mirroring key.
   - Because Apple's FairPlay SAP protocol is proprietary and undocumented, **iMirror Studio does not fabricate fake `fp-setup` responses**. Instead, it returns HTTP `501 Not Implemented` natively and integrates cleanly with **UxPlay (GPLv3)** (`receiver/airplay/uxplay_backend.py`) when installed.

4. **Known AirPlay Limitations**
   - DRM-protected apps (Netflix, Apple TV+, Disney+) refuse mirroring.
   - Standard AirPlay Screen Mirroring does **not** expose the iPhone microphone or a separate teammate voice-chat channel.
   - On Windows, UDP 5353 and TCP 7000 must be allowed through Windows Firewall on a **Private** network profile.
