"""AirPlay 2 mDNS advertiser (_airplay._tcp.local. and _raop._tcp.local.).

Uses python-zeroconf when installed; otherwise falls back to a built-in
RFC 6762 / RFC 6763 UDP multicast DNS responder on 224.0.0.251:5353.
"""

from __future__ import annotations

import socket
import struct
import threading
import time

from app.logger import get_logger
from networking.transport import format_ip_bytes, get_primary_lan_ip
from receiver.airplay.plist_utils import build_airplay_txt_records, build_raop_txt_records

log = get_logger("receiver.mdns")

MDNS_GROUP = "224.0.0.251"
MDNS_PORT = 5353

TYPE_A = 1
TYPE_PTR = 12
TYPE_TXT = 16
TYPE_SRV = 33
TYPE_ANY = 255
CLASS_IN = 1
CLASS_IN_FLUSH = 0x8001


def _encode_dns_name(name: str) -> bytes:
    parts = [p for p in name.strip(".").split(".") if p]
    out = bytearray()
    for part in parts:
        raw = part.encode("utf-8")[:63]
        out.append(len(raw))
        out.extend(raw)
    out.append(0)
    return bytes(out)


def _decode_dns_name(packet: bytes, offset: int) -> tuple[str, int]:
    labels: list[str] = []
    jumped = False
    orig_offset = offset
    seen_jumps = 0
    while offset < len(packet) and seen_jumps < 10:
        length = packet[offset]
        if length == 0:
            offset += 1
            break
        if (length & 0xC0) == 0xC0:
            if offset + 1 >= len(packet):
                break
            pointer = ((length & 0x3F) << 8) | packet[offset + 1]
            if not jumped:
                orig_offset = offset + 2
                jumped = True
            offset = pointer
            seen_jumps += 1
            continue
        offset += 1
        labels.append(packet[offset : offset + length].decode("utf-8", errors="ignore"))
        offset += length
    return ".".join(labels), (orig_offset if jumped else offset)


def _encode_txt(records: dict[str, str]) -> bytes:
    out = bytearray()
    for k, v in records.items():
        entry = f"{k}={v}".encode("utf-8")[:255]
        out.append(len(entry))
        out.extend(entry)
    return bytes(out) if out else b"\x00"


def _build_rr(name: str, rtype: int, rclass: int, ttl: int, rdata: bytes) -> bytes:
    return (
        _encode_dns_name(name)
        + struct.pack("!HHIH", rtype, rclass, ttl, len(rdata))
        + rdata
    )


class AirPlayMDNSService:
    """Publishes _airplay._tcp.local. and _raop._tcp.local. records on the LAN."""

    def __init__(
        self,
        receiver_name: str,
        device_id: str,
        rtsp_port: int = 7000,
        raop_port: int = 5000,
        public_key_hex: str = "",
        ip_override: str = "",
    ) -> None:
        self.receiver_name = receiver_name
        self.device_id = device_id
        self.rtsp_port = rtsp_port
        self.raop_port = raop_port
        self.public_key_hex = public_key_hex
        self.ip_override = ip_override

        self.backend_name = "inactive"
        self.advertised_ip = ""
        self.last_error = ""
        self._running = False
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._zc = None
        self._zc_infos: list = []

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        self.last_error = ""
        self.advertised_ip = self.ip_override.strip() or get_primary_lan_ip()

        if self._try_start_zeroconf():
            return True
        return self._start_stdlib_responder()

    def stop(self) -> None:
        self._running = False
        if self._zc is not None:
            try:
                for info in self._zc_infos:
                    self._zc.unregister_service(info)
                self._zc.close()
            except Exception as exc:
                log.debug("zeroconf shutdown warning: %s", exc)
            self._zc = None
            self._zc_infos = []

        if self._sock is not None:
            try:
                self._send_announcements(ttl=0)
            except Exception:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self.backend_name = "inactive"
        log.info("mDNS advertisement stopped.")

    def _try_start_zeroconf(self) -> bool:
        try:
            from zeroconf import ServiceInfo, Zeroconf  # type: ignore
        except ImportError:
            return False

        try:
            zc = Zeroconf()
            ip_bytes = format_ip_bytes(self.advertised_ip)
            host_label = socket.gethostname().replace(" ", "-")
            server_name = f"{host_label}.local."

            airplay_txt = build_airplay_txt_records(self.device_id, self.public_key_hex)
            raop_txt = build_raop_txt_records(self.public_key_hex)
            mac_compact = self.device_id.replace(":", "").upper()

            airplay_info = ServiceInfo(
                type_="_airplay._tcp.local.",
                name=f"{self.receiver_name}._airplay._tcp.local.",
                addresses=[ip_bytes],
                port=self.rtsp_port,
                properties=airplay_txt,
                server=server_name,
            )
            raop_info = ServiceInfo(
                type_="_raop._tcp.local.",
                name=f"{mac_compact}@{self.receiver_name}._raop._tcp.local.",
                addresses=[ip_bytes],
                port=self.raop_port,
                properties=raop_txt,
                server=server_name,
            )
            zc.register_service(airplay_info, allow_name_change=True)
            zc.register_service(raop_info, allow_name_change=True)
            self._zc = zc
            self._zc_infos = [airplay_info, raop_info]
            self._running = True
            self.backend_name = "zeroconf"
            log.info(
                "Advertising AirPlay via zeroconf as '%s' on %s:%d",
                self.receiver_name,
                self.advertised_ip,
                self.rtsp_port,
            )
            return True
        except Exception as exc:
            self.last_error = str(exc)
            log.warning("zeroconf failed (%s); falling back to built-in mDNS.", exc)
            return False

    def _start_stdlib_responder(self) -> bool:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", MDNS_PORT))
            mreq = struct.pack(
                "4s4s",
                socket.inet_aton(MDNS_GROUP),
                socket.inet_aton(self.advertised_ip if self.advertised_ip != "127.0.0.1" else "0.0.0.0"),
            )
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
            sock.settimeout(0.5)
            self._sock = sock
            self._running = True
            self.backend_name = "builtin-mdns"
            self._send_announcements(ttl=120)
            self._thread = threading.Thread(
                target=self._listen_loop, name="imirror-mdns", daemon=True
            )
            self._thread.start()
            log.info(
                "Advertising AirPlay via built-in mDNS as '%s' on %s:%d",
                self.receiver_name,
                self.advertised_ip,
                self.rtsp_port,
            )
            return True
        except OSError as exc:
            self.last_error = f"mDNS bind failed on UDP {MDNS_PORT}: {exc}"
            log.warning(
                "Could not start built-in mDNS responder: %s. "
                "Install 'zeroconf' or ensure UDP 5353 is permitted.",
                exc,
            )
            return False

    def _build_response_packet(self, ttl: int = 120) -> bytes:
        mac_compact = self.device_id.replace(":", "").upper()
        host_label = (socket.gethostname().split(".")[0] or "imirror-pc").replace(" ", "-")
        host_fqdn = f"{host_label}.local"
        airplay_svc = "_airplay._tcp.local"
        raop_svc = "_raop._tcp.local"
        airplay_inst = f"{self.receiver_name}.{airplay_svc}"
        raop_inst = f"{mac_compact}@{self.receiver_name}.{raop_svc}"

        airplay_txt = _encode_txt(build_airplay_txt_records(self.device_id, self.public_key_hex))
        raop_txt = _encode_txt(build_raop_txt_records(self.public_key_hex))
        host_wire = _encode_dns_name(host_fqdn)
        ip_bytes = format_ip_bytes(self.advertised_ip)

        answers = [
            _build_rr(airplay_svc, TYPE_PTR, CLASS_IN, ttl, _encode_dns_name(airplay_inst)),
            _build_rr(raop_svc, TYPE_PTR, CLASS_IN, ttl, _encode_dns_name(raop_inst)),
            _build_rr(
                airplay_inst,
                TYPE_SRV,
                CLASS_IN_FLUSH,
                ttl,
                struct.pack("!HHH", 0, 0, self.rtsp_port) + host_wire,
            ),
            _build_rr(airplay_inst, TYPE_TXT, CLASS_IN_FLUSH, ttl, airplay_txt),
            _build_rr(
                raop_inst,
                TYPE_SRV,
                CLASS_IN_FLUSH,
                ttl,
                struct.pack("!HHH", 0, 0, self.raop_port) + host_wire,
            ),
            _build_rr(raop_inst, TYPE_TXT, CLASS_IN_FLUSH, ttl, raop_txt),
            _build_rr(host_fqdn, TYPE_A, CLASS_IN_FLUSH, ttl, ip_bytes),
        ]

        header = struct.pack("!HHHHHH", 0, 0x8400, 0, len(answers), 0, 0)
        return header + b"".join(answers)

    def _send_announcements(self, ttl: int = 120) -> None:
        if not self._sock:
            return
        pkt = self._build_response_packet(ttl=ttl)
        try:
            self._sock.sendto(pkt, (MDNS_GROUP, MDNS_PORT))
        except OSError as exc:
            log.debug("mDNS send failed: %s", exc)

    def _listen_loop(self) -> None:
        last_announce = time.monotonic()
        while self._running and self._sock:
            now = time.monotonic()
            if now - last_announce >= 45.0:
                self._send_announcements(ttl=120)
                last_announce = now
            try:
                data, _addr = self._sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if len(data) < 12:
                continue
            flags, qdcount = struct.unpack("!HH", data[2:6])
            if (flags & 0x8000) != 0 or qdcount == 0:
                continue
            offset = 12
            matched = False
            for _ in range(min(qdcount, 16)):
                qname, offset = _decode_dns_name(data, offset)
                if offset + 4 > len(data):
                    break
                qtype, _qclass = struct.unpack("!HH", data[offset : offset + 4])
                offset += 4
                ql = qname.lower()
                if (
                    "_airplay._tcp.local" in ql
                    or "_raop._tcp.local" in ql
                    or qtype == TYPE_ANY
                ):
                    matched = True
            if matched:
                self._send_announcements(ttl=120)
