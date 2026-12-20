"""Local network interface inspection and TCP/UDP port helpers."""

from __future__ import annotations

import socket
from dataclasses import dataclass


@dataclass(frozen=True)
class NetworkInterfaceInfo:
    name: str
    ip: str
    is_loopback: bool


def list_ipv4_interfaces() -> list[NetworkInterfaceInfo]:
    """Return discovered IPv4 addresses on the local Windows host."""
    interfaces: list[NetworkInterfaceInfo] = []
    seen: set[str] = set()

    primary = get_primary_lan_ip()
    if primary and primary not in seen:
        seen.add(primary)
        interfaces.append(
            NetworkInterfaceInfo(
                name="Primary LAN",
                ip=primary,
                is_loopback=primary.startswith("127."),
            )
        )

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, family=socket.AF_INET):
            ip = info[4][0]
            if ip in seen or ip.startswith("169.254."):
                continue
            seen.add(ip)
            interfaces.append(
                NetworkInterfaceInfo(
                    name=hostname,
                    ip=ip,
                    is_loopback=ip.startswith("127."),
                )
            )
    except OSError:
        pass

    if "127.0.0.1" not in seen:
        interfaces.append(
            NetworkInterfaceInfo(name="Loopback", ip="127.0.0.1", is_loopback=True)
        )

    return interfaces


def get_primary_lan_ip() -> str:
    """Determine the preferred outbound LAN IPv4 address without sending packets."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()

    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip:
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def is_tcp_port_available(host: str, port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def format_ip_bytes(ip: str) -> bytes:
    try:
        return socket.inet_aton(ip)
    except OSError:
        return socket.inet_aton("127.0.0.1")
