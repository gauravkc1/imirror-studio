# OBS Studio & Streamlabs Desktop Integration Guide

## Video + Audio Delivery Path

OBS Browser Source does **not** automatically capture Windows system audio. iMirror Studio therefore provides two real, synchronized local delivery streams bound strictly to `127.0.0.1`:

1. **Video:** `http://127.0.0.1:8765/obs/stream.mjpg` (MJPEG frames encoded lazily from `VideoPipeline`, never prerecorded).
2. **Audio:** `ws://127.0.0.1:8766/audio` (live 48 kHz stereo PCM16 frames from `AudioMixerEngine`), decoded in real time via Web Audio API inside `/obs/`.

## Setup Steps

1. Open **iMirror Studio → Streaming** and confirm the server says **RUNNING**.
2. Copy `http://127.0.0.1:8765/obs/`.
3. In **OBS Studio** or **Streamlabs Desktop**, click **+ → Browser** (`Browser Source`).
4. Paste the URL:
   - Use `http://127.0.0.1:8765/obs/?transparent=1` to keep the overlay invisible while waiting for an iPhone.
   - Use `http://127.0.0.1:8765/obs/?audio=0` if you prefer routing audio via a separate virtual audio cable.
5. Set dimensions to match your iPhone orientation (`1080x1920` portrait or `1920x1080` landscape) at `60 FPS`.
6. Check **Control audio via OBS** so the Browser Source gets its own volume fader in OBS.

## Optional Virtual Camera

Install `pyvirtualcam` (`pip install pyvirtualcam`) along with OBS Studio's Virtual Camera driver to expose iMirror Studio video as a separate DirectShow camera device.
