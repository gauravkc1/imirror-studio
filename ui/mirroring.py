"""Dedicated Screen Mirroring stage with scaling, capture toggle, and fullscreen."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from receiver.session_manager import ReceiverStatus
from video.renderer import VideoRendererWidget
from video.video_pipeline import VideoMetrics


class MirroringPage(QWidget):
    scaling_changed = Signal(str)
    toggle_receiver_clicked = Signal()
    toggle_capture_clicked = Signal(bool)
    fullscreen_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Toolbar
        bar = QFrame()
        bar.setObjectName("card")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(12)

        title = QLabel("Screen Mirroring")
        title.setObjectName("sectionTitle")
        bl.addWidget(title)

        bl.addStretch()

        bl.addWidget(QLabel("Scaling:"))
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(["fit", "fill", "stretch", "native"])
        self.scale_combo.currentTextChanged.connect(self.scaling_changed.emit)
        bl.addWidget(self.scale_combo)

        self.capture_chk = QCheckBox("Capture UxPlay Window")
        self.capture_chk.setChecked(True)
        self.capture_chk.toggled.connect(self.toggle_capture_clicked.emit)
        bl.addWidget(self.capture_chk)

        self.fs_btn = QPushButton("Full Screen")
        self.fs_btn.clicked.connect(self.fullscreen_clicked.emit)
        bl.addWidget(self.fs_btn)

        self.rx_btn = QPushButton("Start Receiver")
        self.rx_btn.setObjectName("primaryBtn")
        self.rx_btn.clicked.connect(self.toggle_receiver_clicked.emit)
        bl.addWidget(self.rx_btn)

        layout.addWidget(bar)

        # Renderer canvas
        self.renderer = VideoRendererWidget()
        self.renderer.fullscreen_requested.connect(self.fullscreen_clicked.emit)
        layout.addWidget(self.renderer, 1)

        # Bottom telemetry bar
        foot = QFrame()
        foot.setObjectName("metricTile")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 14, 8)
        self.info_label = QLabel("Disconnected  •  No active video stream")
        self.info_label.setObjectName("mutedText")
        fl.addWidget(self.info_label)
        fl.addStretch()
        self.hw_label = QLabel("HW Accel: auto")
        self.hw_label.setObjectName("mutedText")
        fl.addWidget(self.hw_label)
        layout.addWidget(foot)

    def update_state(self, rx: ReceiverStatus, vm: VideoMetrics) -> None:
        running = rx.state in ("listening", "connecting", "connected")
        self.rx_btn.setText("Stop Receiver" if running else "Start Receiver")
        if vm.connected:
            self.info_label.setText(
                f"LIVE  •  {vm.width}x{vm.height} {vm.orientation}  •  "
                f"{vm.fps:.1f} FPS  •  Latency {vm.latency_ms:.1f} ms  •  Drops {vm.dropped_frames}"
            )
            self.hw_label.setText(f"Source: {vm.source}  •  HW: {vm.hw_accel}")
        else:
            self.info_label.setText(f"{rx.state.upper()}  •  {rx.detail}")
            self.hw_label.setText(f"Backend: {rx.active_backend}")
