"""Pure-stdlib RFC 6455 WebSocket server for local OBS audio & control streams."""

from __future__ import annotations

import base64
import hashlib
import socket
import struct
import threading
from typing import Callable

from app.logger import get_logger

log = get_logger("networking.ws")

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WebSocketClient:
    """Represents a single connected RFC 6455 WebSocket client."""

    def __init__(self, conn: socket.socket, path: str) -> None:
        self.conn = conn
        self.path = path
        self.alive = True
        self._send_lock = threading.Lock()

    def send_frame(self, opcode: int, payload: bytes) -> bool:
        if not self.alive:
            return False
        length = len(payload)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", length))
        try:
            with self._send_lock:
                self.conn.sendall(bytes(header) + payload)
            return True
        except OSError:
            self.alive = False
            return False

    def send_text(self, text: str) -> bool:
        return self.send_frame(0x1, text.encode("utf-8"))

    def send_binary(self, data: bytes) -> bool:
        return self.send_frame(0x2, data)

    def close(self) -> None:
        self.alive = False
        try:
            self.conn.close()
        except OSError:
            pass


def compute_accept_key(client_key: str) -> str:
    digest = hashlib.sha1((client_key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def perform_ws_handshake(conn: socket.socket) -> str | None:
    """Perform an HTTP Upgrade -> WebSocket handshake. Returns request path or None."""
    try:
        conn.settimeout(5.0)
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 16384:
            chunk = conn.recv(4096)
            if not chunk:
                return None
            data += chunk
        header_text = data.split(b"\r\n\r\n", 1)[0].decode("latin-1", errors="ignore")
        lines = header_text.split("\r\n")
        if not lines:
            return None
        parts = lines[0].split(" ")
        if len(parts) < 2 or parts[0].upper() != "GET":
            return None
        path = parts[1].split("?", 1)[0]

        headers: dict[str, str] = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        ws_key = headers.get("sec-websocket-key")
        if not ws_key or headers.get("upgrade", "").lower() != "websocket":
            return None

        accept = compute_accept_key(ws_key)
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        )
        conn.sendall(response.encode("ascii"))
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(1.0)
        return path
    except OSError:
        return None


class LocalWebSocketServer:
    """Multi-client WebSocket hub bound strictly to localhost (127.0.0.1)."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8766,
        on_text: Callable[[str, str], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self._on_text = on_text
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._clients_lock = threading.Lock()
        self._clients: list[WebSocketClient] = []

    @property
    def running(self) -> bool:
        return self._running

    @property
    def client_count(self) -> int:
        with self._clients_lock:
            return len(self._clients)

    def client_count_for_path(self, path: str) -> int:
        with self._clients_lock:
            return sum(1 for c in self._clients if c.path == path and c.alive)

    def start(self) -> bool:
        if self._running:
            return True
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((self.host, self.port))
            sock.listen(16)
            sock.settimeout(0.5)
            self._sock = sock
            self.port = sock.getsockname()[1]
            self._running = True
            self._thread = threading.Thread(target=self._accept_loop, name="ws-server", daemon=True)
            self._thread.start()
            log.info("WebSocket server listening on ws://%s:%d", self.host, self.port)
            return True
        except OSError as exc:
            log.error("Failed to start WebSocket server on %s:%d: %s", self.host, self.port, exc)
            return False

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._clients_lock:
            clients = list(self._clients)
            self._clients.clear()
        for client in clients:
            client.close()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def broadcast_binary(self, payload: bytes, path: str = "/audio") -> None:
        with self._clients_lock:
            targets = [c for c in self._clients if c.path == path and c.alive]
        if not targets:
            return
        dead: list[WebSocketClient] = []
        for client in targets:
            if not client.send_binary(payload):
                dead.append(client)
        if dead:
            self._remove_clients(dead)

    def broadcast_text(self, message: str, path: str | None = None) -> None:
        with self._clients_lock:
            targets = [
                c for c in self._clients if c.alive and (path is None or c.path == path)
            ]
        if not targets:
            return
        dead: list[WebSocketClient] = []
        for client in targets:
            if not client.send_text(message):
                dead.append(client)
        if dead:
            self._remove_clients(dead)

    def _remove_clients(self, dead: list[WebSocketClient]) -> None:
        with self._clients_lock:
            for c in dead:
                if c in self._clients:
                    self._clients.remove(c)
                c.close()

    def _accept_loop(self) -> None:
        while self._running and self._sock:
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(
                target=self._handle_client, args=(conn,), name="ws-client", daemon=True
            )
            t.start()

    def _handle_client(self, conn: socket.socket) -> None:
        path = perform_ws_handshake(conn)
        if not path:
            try:
                conn.close()
            except OSError:
                pass
            return
        client = WebSocketClient(conn, path)
        with self._clients_lock:
            self._clients.append(client)
        log.debug("WebSocket client connected on %s", path)
        try:
            while self._running and client.alive:
                frame = _read_client_frame(conn)
                if frame is None:
                    break
                opcode, payload = frame
                if opcode == 0x8:  # Close
                    break
                if opcode == 0x9:  # Ping
                    client.send_frame(0xA, payload)
                elif opcode == 0x1 and self._on_text:
                    try:
                        self._on_text(path, payload.decode("utf-8", errors="ignore"))
                    except Exception:
                        pass
        finally:
            self._remove_clients([client])
            log.debug("WebSocket client disconnected from %s", path)


def _recv_exact(conn: socket.socket, n: int) -> bytes | None:
    buf = bytearray()
    while len(buf) < n:
        try:
            chunk = conn.recv(n - len(buf))
        except socket.timeout:
            if not buf:
                return b""
            continue
        except OSError:
            return None
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def _read_client_frame(conn: socket.socket) -> tuple[int, bytes] | None:
    while True:
        hdr = _recv_exact(conn, 2)
        if hdr is None:
            return None
        if hdr == b"":
            return (0xA, b"")  # idle timeout tick
        b1, b2 = hdr[0], hdr[1]
        opcode = b1 & 0x0F
        masked = (b2 & 0x80) != 0
        length = b2 & 0x7F
        if length == 126:
            ext = _recv_exact(conn, 2)
            if not ext or len(ext) < 2:
                return None
            length = struct.unpack("!H", ext)[0]
        elif length == 127:
            ext = _recv_exact(conn, 8)
            if not ext or len(ext) < 8:
                return None
            length = struct.unpack("!Q", ext)[0]
        if length > 1024 * 1024:
            return None
        mask_key = _recv_exact(conn, 4) if masked else b""
        if masked and (not mask_key or len(mask_key) < 4):
            return None
        payload = _recv_exact(conn, length) if length > 0 else b""
        if payload is None:
            return None
        if masked and mask_key:
            payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        return opcode, payload
