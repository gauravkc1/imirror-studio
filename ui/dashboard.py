"""Main Dashboard page — disconnected instructions & connected live preview."""

from __future__ import annotations

import socket

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from receiver.session_manager import ReceiverStatus
from ui.components.connection_graphic import ConnectionGraphicWidget
from video.renderer import VideoRendererWidget
from video.video_pipeline import VideoMetrics


class DashboardPage(QWidget):
    toggle_receiver_clicked = Signal()
    open_mirroring_clicked = Signal()
    rescan_usb_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # Page header
        top = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Dashboard")
        title.setObjectName("pageTitle")
        self.subtitle = QLabel("Ready to receive wireless iPhone Screen Mirroring on Windows")
        self.subtitle.setObjectName("mutedText")
        title_box.addWidget(title)
        title_box.addWidget(self.subtitle)
        top.addLayout(title_box)
        top.addStretch()

        self.start_btn = QPushButton("Start Receiver")
        self.start_btn.setObjectName("primaryBtn")
        self.start_btn.setMinimumHeight(36)
        self.start_btn.clicked.connect(self.toggle_receiver_clicked.emit)
        top.addWidget(self.start_btn)

        open_stage = QPushButton("Open Mirroring View")
        open_stage.setMinimumHeight(36)
        open_stage.clicked.connect(self.open_mirroring_clicked.emit)
        top.addWidget(open_stage)
        layout.addLayout(top)

        # Backend honesty banner
        self.banner = QFrame()
        self.banner.setObjectName("bannerInfo")
        b_lay = QHBoxLayout(self.banner)
        b_lay.setContentsMargins(14, 10, 14, 10)
        self.banner_label = QLabel(
            "Receiver engine status initializing…"
        )
        self.banner_label.setWordWrap(True)
        b_lay.addWidget(self.banner_label)
        layout.addWidget(self.banner)

        # Disconnected hero card
        self.hero_card = QFrame()
        self.hero_card.setObjectName("card")
        hero = QVBoxLayout(self.hero_card)
        hero.setContentsMargins(24, 22, 24, 22)
        hero.setSpacing(12)

        self.graphic = ConnectionGraphicWidget()
        hero.addWidget(self.graphic)

        self.pc_name_label = QLabel(f"Computer Name: {socket.gethostname()}")
        self.pc_name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pc_name_label.setStyleSheet("font-size: 12pt; font-weight: 600; color: #f8fafc;")
        hero.addWidget(self.pc_name_label)

        self.receiver_target_label = QLabel("AirPlay Target: —")
        self.receiver_target_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.receiver_target_label.setObjectName("monoCode")
        hero.addWidget(self.receiver_target_label, alignment=Qt.AlignmentFlag.AlignCenter)

        steps = QLabel(
            "1. Connect your iPhone and this Windows PC to the exact same Wi-Fi network.\n"
            "2. Open iPhone Control Center (swipe down from top-right corner).\n"
            "3. Tap Screen Mirroring and select the target name shown above.\n"
            "4. No iPhone app, profile, jailbreak, or developer mode is required."
        )
        steps.setAlignment(Qt.AlignmentFlag.AlignCenter)
        steps.setObjectName("mutedText")
        steps.setStyleSheet("font-size: 9.5pt; line-height: 1.5; color: #cbd5e1;")
        hero.addWidget(steps)
        layout.addWidget(self.hero_card)

        # Live video preview (shown when video frames arrive)
        self.preview_card = QFrame()
        self.preview_card.setObjectName("card")
        p_lay = QVBoxLayout(self.preview_card)
        p_lay.setContentsMargins(12, 12, 12, 12)
        self.video_preview = VideoRendererWidget()
        self.video_preview.setMinimumHeight(300)
        p_lay.addWidget(self.video_preview)
        self.preview_card.setVisible(False)
        layout.addWidget(self.preview_card)

        # Live Telemetry Grid
        grid = QGridLayout()
        grid.setSpacing(12)
        self._tile_vals: dict[str, QLabel] = {}
        tiles = [
            ("connection", "Connection Type", "Wireless (AirPlay)"),
            ("resolution", "Resolution", "—"),
            ("fps", "Frame Rate", "0.0 FPS"),
            ("latency", "Latency", "—"),
            ("drops", "Dropped Frames", "0"),
            ("audio", "Audio Engine", "48 kHz Float32"),
        ]
        for idx, (key, lbl, initial) in enumerate(tiles):
            tile = QFrame()
            tile.setObjectName("metricTile")
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(14, 12, 14, 12)
            l_name = QLabel(lbl)
            l_name.setObjectName("metricLabel")
            l_val = QLabel(initial)
            l_val.setObjectName("metricValue")
            tl.addWidget(l_name)
            tl.addWidget(l_val)
            self._tile_vals[key] = l_val
            grid.addWidget(tile, idx // 3, idx % 3)
        layout.addLayout(grid)

        # USB & Troubleshooting row
        bottom = QHBoxLayout()
        bottom.setSpacing(12)

        usb_card = QFrame()
        usb_card.setObjectName("card")
        ul = QVBoxLayout(usb_card)
        ul.setContentsMargins(16, 14, 16, 14)
        uh = QHBoxLayout()
        ut = QLabel("USB Connection Status")
        ut.setObjectName("sectionTitle")
        uh.addWidget(ut)
        uh.addStretch()
        rescan = QPushButton("Scan USB")
        rescan.clicked.connect(self.rescan_usb_clicked.emit)
        uh.addWidget(rescan)
        ul.addLayout(uh)
        self.usb_status_label = QLabel("Not scanned yet.")
        self.usb_status_label.setWordWrap(True)
        self.usb_status_label.setObjectName("mutedText")
        ul.addWidget(self.usb_status_label)
        bottom.addWidget(usb_card, 1)

        tr_card = QFrame()
        tr_card.setObjectName("card")
        trl = QVBoxLayout(tr_card)
        trl.setContentsMargins(16, 14, 16, 14)
        trt = QLabel("Troubleshooting")
        trt.setObjectName("sectionTitle")
        trl.addWidget(trt)
        tr_body = QLabel(
            "• Ensure Windows Firewall allows private-network UDP 5353 (mDNS) and TCP 7000 (RTSP).\n"
            "• Set your Windows Wi-Fi profile to Private, not Public.\n"
            "• Native FairPlay v3 decryption requires UxPlay (GPLv3) installed on Windows.\n"
            "• DRM apps (Netflix, Apple TV+) block AirPlay screen mirroring."
        )
        tr_body.setWordWrap(True)
        tr_body.setObjectName("mutedText")
        trl.addWidget(tr_body)
        bottom.addWidget(tr_card, 1)

        layout.addLayout(bottom)
        layout.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll)

    def update_state(
        self,
        rx: ReceiverStatus,
        vm: VideoMetrics,
        usb_summary: str,
        audio_active_count: int,
    ) -> None:
        self.receiver_target_label.setText(
            f"AirPlay Target: {rx.receiver_name}  •  {rx.advertised_ip or 'LAN'}"
        )
        running = rx.state in ("listening", "connecting", "connected")
        self.start_btn.setText("Stop Receiver" if running else "Start Receiver")
        self.start_btn.setObjectName("dangerBtn" if running else "primaryBtn")
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)

        self.graphic.set_active(vm.connected or rx.state == "connected")
        self.hero_card.setVisible(not vm.connected)
        self.preview_card.setVisible(vm.connected)

        if rx.active_backend == "uxplay":
            self.banner.setObjectName("bannerInfo")
            self.banner_label.setText(
                f"UxPlay (GPLv3) engine active — FairPlay v3 video decryption enabled. {rx.detail}"
            )
        elif rx.active_backend == "native_rtsp":
            self.banner.setObjectName("bannerWarn")
            self.banner_label.setText(
                "Discovery & RTSP listener active, but UxPlay (GPLv3) is not installed. "
                "Your iPhone may discover this PC, but encrypted H.264 mirroring (FairPlay v3) "
                "requires UxPlay for Windows (leapbtw/uxplay-windows)."
            )
        else:
            self.banner.setObjectName("bannerWarn" if rx.last_error else "bannerInfo")
            self.banner_label.setText(rx.last_error or rx.detail)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)

        self._tile_vals["connection"].setText(
            "AirPlay (" + rx.active_backend + ")" if rx.active_backend != "none" else "Disconnected"
        )
        self._tile_vals["resolution"].setText(
            f"{vm.width}x{vm.height} ({vm.orientation})" if vm.connected else rx.resolution
        )
        self._tile_vals["fps"].setText(f"{vm.fps:.1f} FPS" if vm.connected else f"{rx.fps} FPS" if rx.fps else "0.0 FPS")
        self._tile_vals["latency"].setText(f"{vm.latency_ms:.1f} ms" if vm.connected else "—")
        self._tile_vals["drops"].setText(str(vm.dropped_frames))
        self._tile_vals["audio"].setText(f"{audio_active_count} Live Ch • 48 kHz")
        self.usb_status_label.setText(usb_summary)
