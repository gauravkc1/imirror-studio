"""Central AirPlay session state machine and receiver orchestration."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable

from app.config import ReceiverConfig
from app.logger import get_logger
from networking.transport import get_primary_lan_ip
from receiver.airplay.rtsp_server import AirPlayRTSPServer, ClientConnectionEvent
from receiver.airplay.uxplay_backend import UxPlayBackend, UxPlayEvent
from receiver.authentication.pairing import AirPlayPairingManager
from receiver.discovery.mdns_service import AirPlayMDNSService

log = get_logger("receiver.session")


@dataclass
class ReceiverStatus:
    state: str = "stopped"  # stopped, listening, connecting, connected, error
    active_backend: str = "none"  # none, native_rtsp, uxplay
    mdns_active: bool = False
    mdns_backend: str = "inactive"
    advertised_ip: str = ""
    receiver_name: str = ""
    client_ip: str = ""
    resolution: str = "—"
    fps: int = 0
    fairplay_available: bool = False
    detail: str = "Receiver stopped"
    last_error: str = ""
    reconnect_attempts: int = 0


class AirPlaySessionManager:
    """Manages AirPlay discovery, protocol server, UxPlay engine, and status updates."""

    def __init__(
        self,
        config: ReceiverConfig,
        max_width: int = 1920,
        max_height: int = 1080,
        max_fps: int = 60,
        on_status: Callable[[ReceiverStatus], None] | None = None,
    ) -> None:
        self.config = config
        self.max_width = max_width
        self.max_height = max_height
        self.max_fps = max_fps
        self._on_status = on_status

        self.pairing = AirPlayPairingManager()
        self._lock = threading.Lock()
        self.status = ReceiverStatus(
            receiver_name=config.receiver_name,
            advertised_ip=config.preferred_interface_ip or get_primary_lan_ip(),
        )
        self._mdns: AirPlayMDNSService | None = None
        self._rtsp: AirPlayRTSPServer | None = None
        self._uxplay: UxPlayBackend | None = None
        self._watchdog_stop = threading.Event()
        self._watchdog_thread: threading.Thread | None = None

    def start(self) -> bool:
        self.stop()
        self._watchdog_stop.clear()
        backend_pref = self.config.backend

        # Check UxPlay availability
        ux = UxPlayBackend(
            receiver_name=self.config.receiver_name,
            explicit_path=self.config.uxplay_path,
            max_width=self.max_width,
            max_height=self.max_height,
            max_fps=self.max_fps,
            require_pin=self.config.require_pin,
            on_event=self._handle_uxplay_event,
        )

        use_uxplay = (backend_pref == "uxplay") or (backend_pref == "auto" and ux.available)

        if use_uxplay:
            ok = ux.start()
            if ok:
                self._uxplay = ux
                with self._lock:
                    self.status = ReceiverStatus(
                        state="listening",
                        active_backend="uxplay",
                        mdns_active=True,
                        mdns_backend="uxplay-managed",
                        advertised_ip=self.config.preferred_interface_ip or get_primary_lan_ip(),
                        receiver_name=self.config.receiver_name,
                        fairplay_available=True,
                        detail=(
                            f"UxPlay (GPLv3) active. Select '{self.config.receiver_name}' "
                            "in iPhone Control Center → Screen Mirroring."
                        ),
                    )
                self._emit_status()
                self._start_watchdog()
                return True
            else:
                if backend_pref == "uxplay":
                    with self._lock:
                        self.status.state = "error"
                        self.status.last_error = ux.last_error
                        self.status.detail = ux.last_error
                    self._emit_status()
                    return False
                log.warning("UxPlay launch failed (%s); falling back to native RTSP listener.", ux.last_error)

        # Native discovery + RTSP/HTTP protocol listener
        rtsp = AirPlayRTSPServer(
            receiver_name=self.config.receiver_name,
            device_id=self.config.device_id,
            port=self.config.rtsp_port,
            max_width=self.max_width,
            max_height=self.max_height,
            max_fps=self.max_fps,
            pairing=self.pairing,
            on_event=self._handle_rtsp_event,
        )
        rtsp_ok = rtsp.start()
        if not rtsp_ok:
            with self._lock:
                self.status = ReceiverStatus(
                    state="error",
                    active_backend="none",
                    receiver_name=self.config.receiver_name,
                    last_error=rtsp.last_error,
                    detail=rtsp.last_error,
                )
            self._emit_status()
            return False
        self._rtsp = rtsp

        mdns_ok = False
        mdns_backend = "disabled"
        mdns_ip = self.config.preferred_interface_ip or get_primary_lan_ip()
        mdns_err = ""
        if self.config.advertise_mdns:
            mdns = AirPlayMDNSService(
                receiver_name=self.config.receiver_name,
                device_id=self.config.device_id,
                rtsp_port=rtsp.port,
                raop_port=self.config.raop_port,
                public_key_hex=self.pairing.public_key_hex,
                ip_override=self.config.preferred_interface_ip,
            )
            mdns_ok = mdns.start()
            mdns_backend = mdns.backend_name if mdns_ok else "failed"
            mdns_ip = mdns.advertised_ip or mdns_ip
            mdns_err = mdns.last_error
            self._mdns = mdns

        detail = (
            f"Native mDNS ({mdns_backend}) + RTSP :{rtsp.port} listening. "
            "Install UxPlay (GPLv3) to enable FairPlay v3 video decryption."
            if mdns_ok
            else f"RTSP :{rtsp.port} listening, mDNS inactive ({mdns_err or 'disabled'})."
        )
        with self._lock:
            self.status = ReceiverStatus(
                state="listening",
                active_backend="native_rtsp",
                mdns_active=mdns_ok,
                mdns_backend=mdns_backend,
                advertised_ip=mdns_ip,
                receiver_name=self.config.receiver_name,
                fairplay_available=False,
                detail=detail,
                last_error=mdns_err,
            )
        self._emit_status()
        return True

    def stop(self) -> None:
        self._watchdog_stop.set()
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=1.5)
        self._watchdog_thread = None

        if self._uxplay:
            self._uxplay.stop()
            self._uxplay = None
        if self._mdns:
            self._mdns.stop()
            self._mdns = None
        if self._rtsp:
            self._rtsp.stop()
            self._rtsp = None

        with self._lock:
            self.status = ReceiverStatus(
                state="stopped",
                active_backend="none",
                receiver_name=self.config.receiver_name,
                advertised_ip=self.config.preferred_interface_ip or get_primary_lan_ip(),
                detail="Receiver stopped",
            )
        self._emit_status()

    def _start_watchdog(self) -> None:
        if not self.config.auto_reconnect:
            return
        self._watchdog_thread = threading.Thread(
            target=self._watchdog_loop, name="receiver-watchdog", daemon=True
        )
        self._watchdog_thread.start()

    def _watchdog_loop(self) -> None:
        while not self._watchdog_stop.wait(3.0):
            if self._uxplay and not self._uxplay.running and self.config.auto_reconnect:
                with self._lock:
                    self.status.reconnect_attempts += 1
                    attempts = self.status.reconnect_attempts
                log.warning("UxPlay stopped unexpectedly; reconnect attempt #%d", attempts)
                if attempts <= 5:
                    self._uxplay.start()
                else:
                    log.error("Max UxPlay auto-reconnect attempts reached.")
                    break

    def _handle_rtsp_event(self, ev: ClientConnectionEvent) -> None:
        with self._lock:
            if ev.event_type == "connected":
                self.status.state = "connecting"
                self.status.client_ip = ev.client_ip
                self.status.detail = f"iPhone connected from {ev.client_ip} (negotiating)"
            elif ev.event_type == "fp_setup_unsupported":
                self.status.state = "error"
                self.status.last_error = ev.detail
                self.status.detail = (
                    "iPhone requested FairPlay v3 (fp-setup). Install UxPlay to decrypt video."
                )
            elif ev.event_type in ("teardown", "disconnected"):
                if self.status.state != "error":
                    self.status.state = "listening"
                    self.status.client_ip = ""
                    self.status.detail = (
                        f"Native RTSP listening on {self.status.advertised_ip}:{self.config.rtsp_port}"
                    )
        self._emit_status()

    def _handle_uxplay_event(self, ev: UxPlayEvent) -> None:
        with self._lock:
            if ev.kind == "client_connected":
                self.status.state = "connected"
                self.status.detail = ev.message
                self.status.reconnect_attempts = 0
            elif ev.kind == "client_disconnected":
                self.status.state = "listening"
                self.status.client_ip = ""
                self.status.resolution = "—"
                self.status.fps = 0
                self.status.detail = (
                    f"Waiting for iPhone — select '{self.config.receiver_name}' in Screen Mirroring"
                )
            elif ev.kind == "resolution":
                self.status.resolution = f"{ev.width}x{ev.height}"
                if ev.fps:
                    self.status.fps = ev.fps
            elif ev.kind == "error":
                self.status.state = "error"
                self.status.last_error = ev.message
                self.status.detail = ev.message
        self._emit_status()

    def _emit_status(self) -> None:
        if self._on_status:
            try:
                self._on_status(self.snapshot())
            except Exception:
                pass

    def snapshot(self) -> ReceiverStatus:
        with self._lock:
            return ReceiverStatus(**self.status.__dict__)
