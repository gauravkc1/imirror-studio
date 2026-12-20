# Architecture — iMirror Studio

```
┌──────────────────────────────────────────────────────────────────────┐
│                      PySide6 Desktop UI (ui/)                        │
│  Dashboard │ Mirroring │ Audio Mixer │ Streaming │ Devices │ Settings│
└───────────────▲────────────────────────▲────────────────────▲────────┘
                │                        │                    │
      ┌─────────┴──────────┐   ┌─────────┴─────────┐   ┌──────┴──────┐
      │   VideoPipeline    │   │ AudioMixerEngine  │   │ SessionMgr  │
      │  (video/pipeline)  │   │  48 kHz Float32   │   │ (receiver/) │
      └───▲────────────┬───┘   │  Soft Limiter +   │   └──┬──────┬───┘
          │            │       │  Echo Guard       │      │      │
  ┌───────┴────┐  ┌────▼─────┐ └────▲──────────┬───┘  ┌───▼──┐ ┌─▼─────┐
  │ FFmpeg Dec │  │ OBS HTTP │      │          │      │ mDNS │ │UxPlay │
  │ + Win32    │  │ 127.0.0.1│ ┌────┴─────┐ ┌──▼────┐ │+RTSP │ │(GPLv3)│
  │ Capturer   │  │ :8765    │ │ WASAPI   │ │WS PCM │ └──────┘ └───────┘
  └────────────┘  │ /obs/    │ │ Mic+Loop │ │:8766  │
                  └──────────┘ └──────────┘ └───────┘
```

## Key Design Decisions

1. **Zero Fake Data:** When disconnected, `VideoRendererWidget` and `/obs/` display an honest waiting state; `iphone_mic` and `teammate_voice` explicitly report that standard AirPlay Screen Mirroring does not expose them.
2. **Process-Isolated GPLv3 Integration:** Full FairPlay SAP v3 video decryption is delegated to an external `uxplay.exe` process when installed, preserving clean licensing boundaries.
3. **Pure Localhost Streaming:** The OBS HTTP/MJPEG and WebSocket PCM16 servers bind strictly to `127.0.0.1` so mirrored content and microphones are never exposed on the LAN.
4. **Native Windows Audio:** Microphone inputs use `sounddevice` (PortAudio/WASAPI); desktop audio uses direct `ole32.dll` COM `IAudioClient` loopback capture (`AUDCLNT_STREAMFLAGS_LOOPBACK`).
