"""Apple AirPlay extended RTSP / HTTP control server.

Listens on TCP (default port 7000) and handles real iPhone discovery probes
and control requests:
  - GET  /info
  - POST /pair-setup
  - POST /pair-verify     (honestly returns 501 unless full crypto state active)
  - POST /fp-setup        (honestly returns 501 — FairPlay SAP v3 requires UxPlay)
  - OPTIONS, GET_PARAMETER, SET_PARAMETER, SETUP, RECORD, FLUSH, TEARDOWN
  - POST /feedback

Never fabricates FairPlay decryption or fake video frames.
"""

from __future__ import annotations

import socket
import threading
from dataclasses import dataclass, field
from typing import Callable

from app.logger import get_logger
from receiver.airplay.plist_utils import build_server_info_plist, parse_plist_body
from receiver.authentication.pairing import AirPlayPairingManager

log = get_logger("receiver.rtsp")


@dataclass
class AirPlayRequest:
    method: str
    path: str
    protocol: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""


@dataclass
class ClientConnectionEvent:
    client_ip: str
    event_type: str  # connected, info, pair_setup, fp_setup_unsupported, setup, teardown, disconnected
    detail: str = ""


def parse_rtsp_request(conn: socket.socket) -> AirPlayRequest | None:
    """Read and parse one HTTP/RTSP request from a TCP stream."""
    buf = bytearray()
    while b"\r\n\r\n" not in buf and len(buf) < 65536:
        try:
            chunk = conn.recv(4096)
        except socket.timeout:
            return None
        except OSError:
            return None
        if not chunk:
            return None
        buf.extend(chunk)

    header_end = buf.find(b"\r\n\r\n")
    if header_end < 0:
        return None
    header_raw = bytes(buf[:header_end]).decode("latin-1", errors="replace")
    body = bytearray(buf[header_end + 4 :])

    lines = header_raw.split("\r\n")
    if not lines:
        return None
    req_parts = lines[0].split(" ")
    if len(req_parts) < 3:
        return None
    method, path, protocol = req_parts[0], req_parts[1], req_parts[2]

    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    try:
        content_length = int(headers.get("content-length", "0"))
    except ValueError:
        content_length = 0

    while len(body) < content_length and content_length < 2 * 1024 * 1024:
        try:
            chunk = conn.recv(min(8192, content_length - len(body)))
        except OSError:
            return None
        if not chunk:
            break
        body.extend(chunk)

    return AirPlayRequest(
        method=method.upper(),
        path=path,
        protocol=protocol,
        headers=headers,
        body=bytes(body[:content_length]),
    )


def format_rtsp_response(
    status_code: int,
    reason: str,
    cseq: str = "",
    body: bytes = b"",
    content_type: str = "",
    extra_headers: dict[str, str] | None = None,
    protocol: str = "RTSP/1.0",
) -> bytes:
    lines = [
        f"{protocol} {status_code} {reason}",
        "Server: AirTunes/220.68",
    ]
    if cseq:
        lines.append(f"CSeq: {cseq}")
    if content_type and body:
        lines.append(f"Content-Type: {content_type}")
    if extra_headers:
        for k, v in extra_headers.items():
            lines.append(f"{k}: {v}")
    lines.append(f"Content-Length: {len(body)}")
    lines.append("")
    lines.append("")
    return "\r\n".join(lines).encode("latin-1") + body


class AirPlayRTSPServer:
    """Native AirPlay RTSP/HTTP listener for discovery verification & session logging."""

    def __init__(
        self,
        receiver_name: str,
        device_id: str,
        port: int = 7000,
        max_width: int = 1920,
        max_height: int = 1080,
        max_fps: int = 60,
        pairing: AirPlayPairingManager | None = None,
        on_event: Callable[[ClientConnectionEvent], None] | None = None,
    ) -> None:
        self.receiver_name = receiver_name
        self.device_id = device_id
        self.port = port
        self.max_width = max_width
        self.max_height = max_height
        self.max_fps = max_fps
        self.pairing = pairing or AirPlayPairingManager()
        self._on_event = on_event

        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self.last_error = ""

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        self.last_error = ""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", self.port))
            sock.listen(16)
            sock.settimeout(0.5)
            self._sock = sock
            self.port = sock.getsockname()[1]
            self._running = True
            self._thread = threading.Thread(
                target=self._accept_loop, name="airplay-rtsp", daemon=True
            )
            self._thread.start()
            log.info("AirPlay RTSP/HTTP server listening on TCP 0.0.0.0:%d", self.port)
            return True
        except OSError as exc:
            self.last_error = f"Port {self.port} unavailable: {exc}"
            log.error("Failed to bind AirPlay RTSP port %d: %s", self.port, exc)
            return False

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        log.info("AirPlay RTSP/HTTP server stopped.")

    def _emit(self, client_ip: str, event_type: str, detail: str = "") -> None:
        if self._on_event:
            try:
                self._on_event(ClientConnectionEvent(client_ip, event_type, detail))
            except Exception:
                pass

    def _accept_loop(self) -> None:
        while self._running and self._sock:
            try:
                conn, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            client_ip = addr[0]
            log.info("AirPlay client TCP connected from %s:%d", client_ip, addr[1])
            self._emit(client_ip, "connected", f"Port {addr[1]}")
            threading.Thread(
                target=self._handle_client,
                args=(conn, client_ip),
                name=f"airplay-{client_ip}",
                daemon=True,
            ).start()

    def _handle_client(self, conn: socket.socket, client_ip: str) -> None:
        conn.settimeout(30.0)
        try:
            while self._running:
                req = parse_rtsp_request(conn)
                if req is None:
                    break
                response = self.handle_request(req, client_ip)
                conn.sendall(response)
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
            self._emit(client_ip, "disconnected")

    def handle_request(self, req: AirPlayRequest, client_ip: str) -> bytes:
        cseq = req.headers.get("cseq", "")
        proto = req.protocol if req.protocol.startswith(("RTSP", "HTTP")) else "RTSP/1.0"
        path_only = req.path.split("?", 1)[0]
        log.debug("AirPlay %s %s from %s (len=%d)", req.method, path_only, client_ip, len(req.body))

        if req.method == "OPTIONS":
            return format_rtsp_response(
                200,
                "OK",
                cseq=cseq,
                extra_headers={
                    "Public": "ANNOUNCE, SETUP, RECORD, PAUSE, FLUSH, TEARDOWN, "
                    "OPTIONS, GET_PARAMETER, SET_PARAMETER, POST, GET"
                },
                protocol=proto,
            )

        if path_only == "/info" and req.method == "GET":
            self._emit(client_ip, "info", "GET /info capability query")
            plist_body = build_server_info_plist(
                device_id=self.device_id,
                name=self.receiver_name,
                max_width=self.max_width,
                max_height=self.max_height,
                max_fps=self.max_fps,
                public_key=self.pairing.public_key,
            )
            return format_rtsp_response(
                200,
                "OK",
                cseq=cseq,
                body=plist_body,
                content_type="text/x-apple-plist+xml" if plist_body.startswith(b"<?xml") else "application/octet-stream",
                protocol=proto,
            )

        if path_only == "/pair-setup" and req.method == "POST":
            status, body, ctype = self.pairing.handle_pair_setup(req.body)
            self._emit(client_ip, "pair_setup", f"HTTP {status}")
            return format_rtsp_response(
                status,
                "OK" if status == 200 else "Not Implemented",
                cseq=cseq,
                body=body,
                content_type=ctype,
                protocol=proto,
            )

        if path_only == "/fp-setup" and req.method == "POST":
            msg = (
                "FairPlay SAP v3 handshake requested by iPhone, which requires "
                "the UxPlay (GPLv3) receiver backend."
            )
            log.warning("%s (client=%s)", msg, client_ip)
            self._emit(client_ip, "fp_setup_unsupported", msg)
            return format_rtsp_response(
                501,
                "Not Implemented",
                cseq=cseq,
                body=msg.encode("utf-8"),
                content_type="text/plain",
                protocol=proto,
            )

        if path_only == "/pair-verify" and req.method == "POST":
            return format_rtsp_response(
                501,
                "Not Implemented",
                cseq=cseq,
                body=b"Full pair-verify requires UxPlay receiver backend.",
                content_type="text/plain",
                protocol=proto,
            )

        if path_only == "/feedback" and req.method == "POST":
            return format_rtsp_response(200, "OK", cseq=cseq, protocol=proto)

        if req.method == "GET_PARAMETER":
            return format_rtsp_response(
                200,
                "OK",
                cseq=cseq,
                body=b"volume: 0.000000\r\n",
                content_type="text/parameters",
                protocol=proto,
            )

        if req.method == "SET_PARAMETER":
            return format_rtsp_response(200, "OK", cseq=cseq, protocol=proto)

        if req.method == "SETUP":
            info = parse_plist_body(req.body)
            summary = f"keys={list(info.keys())[:6]}" if info else f"len={len(req.body)}"
            self._emit(client_ip, "setup", summary)
            return format_rtsp_response(
                501,
                "Not Implemented",
                cseq=cseq,
                body=b"Encrypted AirPlay mirroring stream setup requires UxPlay backend.",
                content_type="text/plain",
                protocol=proto,
            )

        if req.method == "TEARDOWN":
            self._emit(client_ip, "teardown", "Client stopped mirroring")
            return format_rtsp_response(200, "OK", cseq=cseq, protocol=proto)

        return format_rtsp_response(200, "OK", cseq=cseq, protocol=proto)
