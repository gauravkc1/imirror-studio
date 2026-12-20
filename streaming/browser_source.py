"""HTML5/JS OBS Browser Source page with MJPEG video + live Web Audio PCM16 playback."""

from __future__ import annotations


def render_browser_source_html(ws_port: int, sample_rate: int = 48000) -> str:
    """Return a clean self-contained HTML page served at http://127.0.0.1:8765/obs/."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>iMirror Studio — OBS Browser Source</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%;
    background: transparent;
    overflow: hidden;
    font-family: "Segoe UI", system-ui, sans-serif;
    color: #e2e8f0;
  }}
  #stage {{
    position: relative;
    width: 100%; height: 100%;
    display: flex; align-items: center; justify-content: center;
  }}
  #video {{
    max-width: 100%; max-height: 100%;
    object-fit: contain;
    display: none;
  }}
  #waiting {{
    text-align: center;
    padding: 24px 32px;
    border-radius: 14px;
    background: rgba(15, 23, 42, 0.78);
    border: 1px solid rgba(148, 163, 184, 0.25);
  }}
  #waiting h2 {{ font-size: 18px; font-weight: 600; margin-bottom: 6px; }}
  #waiting p {{ font-size: 13px; color: #94a3b8; }}
  #audio-btn {{
    position: fixed; bottom: 10px; right: 10px;
    padding: 6px 12px; font-size: 12px;
    background: rgba(15, 23, 42, 0.85); color: #38bdf8;
    border: 1px solid rgba(56, 189, 248, 0.4); border-radius: 6px;
    cursor: pointer; display: none;
  }}
</style>
</head>
<body>
<div id="stage">
  <img id="video" alt="iMirror Studio Live Stream" />
  <div id="waiting">
    <h2>iMirror Studio</h2>
    <p id="status-text">Waiting for live iPhone video stream…</p>
  </div>
</div>
<button id="audio-btn">Enable Audio</button>

<script>
(() => {{
  const videoEl = document.getElementById("video");
  const waitingEl = document.getElementById("waiting");
  const statusEl = document.getElementById("status-text");
  const audioBtn = document.getElementById("audio-btn");
  const params = new URLSearchParams(window.location.search);
  const wantAudio = params.get("audio") !== "0";
  const transparentWaiting = params.get("transparent") === "1";

  if (transparentWaiting) waitingEl.style.display = "none";

  function connectVideo() {{
    videoEl.src = "/obs/stream.mjpg?t=" + Date.now();
  }}

  async function pollStatus() {{
    try {{
      const res = await fetch("/obs/status", {{ cache: "no-store" }});
      if (!res.ok) return;
      const st = await res.json();
      if (st.video_connected) {{
        waitingEl.style.display = "none";
        videoEl.style.display = "block";
      }} else {{
        videoEl.style.display = "none";
        if (!transparentWaiting) waitingEl.style.display = "block";
        statusEl.textContent = st.receiver_detail || "Waiting for live iPhone video stream…";
      }}
    }} catch (_) {{}}
  }}

  connectVideo();
  pollStatus();
  setInterval(pollStatus, 1000);

  // Live PCM16 stereo audio playback over local WebSocket
  let audioCtx = null;
  let nextPlayTime = 0;

  function startAudio() {{
    if (!wantAudio) return;
    if (!audioCtx) {{
      audioCtx = new (window.AudioContext || window.webkitAudioContext)({{
        sampleRate: {sample_rate},
        latencyHint: "interactive"
      }});
      nextPlayTime = audioCtx.currentTime + 0.04;
    }}
    if (audioCtx.state === "suspended") {{
      audioCtx.resume().catch(() => {{ audioBtn.style.display = "block"; }});
    }}

    const ws = new WebSocket("ws://127.0.0.1:{ws_port}/audio");
    ws.binaryType = "arraybuffer";
    ws.onmessage = (evt) => {{
      if (!audioCtx || audioCtx.state !== "running") return;
      const int16 = new Int16Array(evt.data);
      const frames = Math.floor(int16.length / 2);
      if (frames <= 0) return;
      const buf = audioCtx.createBuffer(2, frames, {sample_rate});
      const left = buf.getChannelData(0);
      const right = buf.getChannelData(1);
      for (let i = 0; i < frames; i++) {{
        left[i] = int16[i * 2] / 32768.0;
        right[i] = int16[i * 2 + 1] / 32768.0;
      }}
      const src = audioCtx.createBufferSource();
      src.buffer = buf;
      src.connect(audioCtx.destination);
      const now = audioCtx.currentTime;
      if (nextPlayTime < now || nextPlayTime > now + 0.25) {{
        nextPlayTime = now + 0.03;
      }}
      src.start(nextPlayTime);
      nextPlayTime += buf.duration;
    }};
    ws.onclose = () => setTimeout(startAudio, 2000);
  }}

  audioBtn.addEventListener("click", () => {{
    audioBtn.style.display = "none";
    if (audioCtx) audioCtx.resume();
  }});

  if (wantAudio) startAudio();
}})();
</script>
</body>
</html>
"""
