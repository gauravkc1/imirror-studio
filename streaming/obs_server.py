"""Local HTTP OBS Browser Source server (bound strictly to 127.0.0.1)."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from app.logger import get_logger
from networking.websocket_server import LocalWebSocketServer
from streaming.browser_source import render_browser_source_html
from video.video_pipeline import VideoPipeline

log = get_logger("streaming.obs")


class OBSLocalServer:
    """Serves /obs/, /obs/stream.mjpg, /obs/status + WebSocket PCM16 audio stream."""

    def __init__(
        self,
        video_pipeline: VideoPipeline,
        host: str = "127.0.0.1",
        port: int = 8765,
        sample_rate: int = 48000,
        status_provider: Callable[[], dict] | None = None,
    ) -> None:
        self.video_pipeline = video_pipeline
        self.host = "127.0.0.1"  # Never expose externally
        self.port = port
        self.sample_rate = sample_rate
        self._status_provider = status_provider

        self.ws_server = LocalWebSocketServer(host=self.host, port=port + 1 if port < 65535 else 0)
        self._http: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self.last_error = ""
        self.video_clients = 0
        self._clients_lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._running

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/obs/"

    def start(self) -> bool:
        if self._running:
            return True
        self.last_error = ""
        if not self.ws_server.start():
            log.warning("OBS audio WebSocket failed to bind; continuing with video-only HTTP.")

        parent = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):  # noqa: A002
                pass

            def do_GET(self):  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path in ("/obs", "/obs/", "/"):
                    html = render_browser_source_html(
                        ws_port=parent.ws_server.port,
                        sample_rate=parent.sample_rate,
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                    return

                if path == "/obs/status":
                    payload = parent._build_status_payload()
                    body = json.dumps(payload).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if path == "/obs/stream.mjpg":
                    self._serve_mjpeg()
                    return

                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _serve_mjpeg(self):
                boundary = "imirrorframe"
                self.send_response(200)
                self.send_header(
                    "Content-Type", f"multipart/x-mixed-replace; boundary={boundary}"
                )
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except OSError:
                    pass

                with parent._clients_lock:
                    parent.video_clients += 1
                last_seq = -1
                try:
                    while parent._running:
                        seq, jpeg = parent.video_pipeline.wait_for_jpeg(last_seq, timeout=0.5)
                        if not jpeg or seq == last_seq:
                            continue
                        last_seq = seq
                        part = (
                            f"--{boundary}\r\n"
                            "Content-Type: image/jpeg\r\n"
                            f"Content-Length: {len(jpeg)}\r\n\r\n"
                        ).encode("ascii") + jpeg + b"\r\n"
                        self.wfile.write(part)
                        self.wfile.flush()
                except (OSError, BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    with parent._clients_lock:
                        parent.video_clients = max(0, parent.video_clients - 1)

        try:
            http_srv = ThreadingHTTPServer((self.host, self.port), Handler)
            http_srv.daemon_threads = True
            self._http = http_srv
            self.port = http_srv.server_address[1]
            self._running = True
            self._thread = threading.Thread(
                target=http_srv.serve_forever, name="obs-http", daemon=True
            )
            self._thread.start()
            log.info("OBS Browser Source server running at %s (audio ws://%s:%d/audio)", self.url, self.host, self.ws_server.port)
            return True
        except OSError as exc:
            self.last_error = f"Cannot bind {self.host}:{self.port}: {exc}"
            log.error(self.last_error)
            self.ws_server.stop()
            return False

    def stop(self) -> None:
        self._running = False
        if self._http is not None:
            try:
                self._http.shutdown()
                self._http.server_close()
            except Exception:
                pass
            self._http = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self.ws_server.stop()
        log.info("OBS Browser Source server stopped.")

    def push_audio_pcm16(self, pcm16_bytes: bytes) -> None:
        if self._running and self.ws_server.client_count_for_path("/audio") > 0:
            self.ws_server.broadcast_binary(pcm16_bytes, path="/audio")

    def _build_status_payload(self) -> dict:
        vm = self.video_pipeline.metrics()
        extra = self._status_provider() if self._status_provider else {}
        return {
            "video_connected": vm.connected,
            "width": vm.width,
            "height": vm.height,
            "fps": round(vm.fps, 1),
            "orientation": vm.orientation,
            "video_clients": self.video_clients,
            "audio_clients": self.ws_server.client_count_for_path("/audio"),
            "ws_audio_port": self.ws_server.port,
            **extra,
        }
