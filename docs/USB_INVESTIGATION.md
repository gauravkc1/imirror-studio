# iPhone USB Screen Mirroring Investigation (Windows)

## Summary

- **USB Hardware Detection:** Implemented in `receiver/usb/device_detector.py` using Windows PnP enumeration (`VID_05AC`).
- **USB Screen Mirroring Status:** **Blocked / Not implemented** without an extra USB driver switch backend.

## Why USB Tethering != USB Mirroring

Connecting an iPhone over USB and enabling Personal Hotspot exposes an **Apple Mobile Device Ethernet** (`RNDIS` / network class) adapter. That provides IP networking over USB, **not** native screen frames. (Running AirPlay *over* a USB-tethered LAN segment is technically possible when both sides allow mDNS/RTSP on that interface, but it is still wireless-protocol mirroring carried over IP.)

## How Native USB Screen Mirroring Actually Works (CoreMediaIO / QuickTime)

On macOS, QuickTime uses Apple's proprietary `com.apple.cmio.iOSScreenCaptureAssistant` framework to send a vendor-specific USB control request to the iPhone (`VID_05AC:PID_12A8`). This switches the device into a hidden composite USB configuration exposing bulk endpoints (`SubClass 0x2A`) carrying raw H.264 video and PCM/AAC audio.

## Technical Hurdles on Windows 10/11

1. **500 ms Re-enumeration Race Window:** After sending the configuration-switch control transfer via `libusb` / `UsbDk`, Windows must bind a user-space WinUSB driver and claim the streaming interface within ~500 ms or iOS reverts automatically.
2. **Apple Drivers Required:** Apple Mobile Device Support (from iTunes / Apple Devices) must be present.
3. **iOS 16+ Restrictions:** Recent research tools (`quicktime_video_hack`, `pymobiledevice3`) report that modern iOS versions often require **Trust This Computer** and **Developer Mode** enabled — which conflicts with this project's zero-Developer-Mode requirement.

Therefore, iMirror Studio explicitly marks native USB mirroring as **Blocked** rather than claiming fake support.
