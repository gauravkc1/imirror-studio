"""Streaming (OBS Studio & Streamlabs) and Recording configuration page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from streaming.audio_output import AudioOutputInfo
from streaming.virtual_camera import VirtualCameraStatus


class StreamingPage(QWidget):
    toggle_obs_server_clicked = Signal()
    toggle_vcam_clicked = Signal()
    recording_dir_changed = Signal(str)
    obs_quality_changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        t = QLabel("Streaming & OBS Integration")
        t.setObjectName("pageTitle")
        sub = QLabel("Local-only capture server on 127.0.0.1 for OBS Studio & Streamlabs Desktop")
        sub.setObjectName("mutedText")
        lay.addWidget(t)
        lay.addWidget(sub)

        # Browser Source card
        bs_card = QFrame()
        bs_card.setObjectName("card")
        bl = QVBoxLayout(bs_card)
        bl.setContentsMargins(18, 16, 18, 16)
        bl.setSpacing(10)

        bh = QHBoxLayout()
        bt = QLabel("OBS / Streamlabs Browser Source")
        bt.setObjectName("sectionTitle")
        bh.addWidget(bt)
        bh.addStretch()
        self.obs_btn = QPushButton("Start OBS Server")
        self.obs_btn.setObjectName("primaryBtn")
        self.obs_btn.clicked.connect(self.toggle_obs_server_clicked.emit)
        bh.addWidget(self.obs_btn)
        bl.addLayout(bh)

        url_row = QHBoxLayout()
        self.url_label = QLabel("http://127.0.0.1:8765/obs/")
        self.url_label.setObjectName("monoCode")
        self.url_label.setTextInteractionFlags(
            self.url_label.textInteractionFlags()
        )
        url_row.addWidget(self.url_label, 1)
        copy_btn = QPushButton("Copy URL")
        copy_btn.clicked.connect(self._copy_url)
        url_row.addWidget(copy_btn)
        bl.addLayout(url_row)

        self.server_stats_lbl = QLabel("Server status: Stopped")
        self.server_stats_lbl.setObjectName("mutedText")
        bl.addWidget(self.server_stats_lbl)

        q_row = QHBoxLayout()
        q_row.addWidget(QLabel("MJPEG Quality:"))
        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(30, 98)
        self.quality_spin.setValue(82)
        self.quality_spin.valueChanged.connect(self.obs_quality_changed.emit)
        q_row.addWidget(self.quality_spin)
        q_row.addStretch()
        bl.addLayout(q_row)

        guide = QLabel(
            "Setup in OBS Studio / Streamlabs Desktop:\n"
            "1. Click + under Sources → choose Browser (or Browser Source).\n"
            "2. Paste the URL above (append ?audio=0 if capturing audio separately, or ?transparent=1 to hide waiting card).\n"
            "3. Set Width: 1080, Height: 1920 (portrait) or 1920 x 1080 (landscape), FPS: 60.\n"
            "4. Check 'Control audio via OBS' so the WebSocket 48 kHz audio mix appears as an OBS mixer fader.\n"
            "5. Click OK. Live video and mixed audio update automatically once connected."
        )
        guide.setWordWrap(True)
        guide.setObjectName("mutedText")
        bl.addWidget(guide)
        lay.addWidget(bs_card)

        # Virtual Camera & Audio Output row
        row2 = QHBoxLayout()
        row2.setSpacing(12)

        vc_card = QFrame()
        vc_card.setObjectName("card")
        vl = QVBoxLayout(vc_card)
        vl.setContentsMargins(16, 14, 16, 14)
        vh = QHBoxLayout()
        vt = QLabel("Virtual Camera")
        vt.setObjectName("sectionTitle")
        vh.addWidget(vt)
        vh.addStretch()
        self.vcam_btn = QPushButton("Start Virtual Cam")
        self.vcam_btn.clicked.connect(self.toggle_vcam_clicked.emit)
        vh.addWidget(self.vcam_btn)
        vl.addLayout(vh)
        self.vcam_lbl = QLabel("Checking pyvirtualcam…")
        self.vcam_lbl.setWordWrap(True)
        self.vcam_lbl.setObjectName("mutedText")
        vl.addWidget(self.vcam_lbl)
        row2.addWidget(vc_card, 1)

        ao_card = QFrame()
        ao_card.setObjectName("card")
        al = QVBoxLayout(ao_card)
        al.setContentsMargins(16, 14, 16, 14)
        at = QLabel("Audio Output Delivery")
        at.setObjectName("sectionTitle")
        al.addWidget(at)
        self.audio_out_lbl = QLabel("Inspecting audio delivery path…")
        self.audio_out_lbl.setWordWrap(True)
        self.audio_out_lbl.setObjectName("mutedText")
        al.addWidget(self.audio_out_lbl)
        row2.addWidget(ao_card, 1)
        lay.addLayout(row2)

        # Recording config card
        rec_card = QFrame()
        rec_card.setObjectName("card")
        rl = QVBoxLayout(rec_card)
        rl.setContentsMargins(16, 14, 16, 14)
        rt = QLabel("Recording Configuration (via OBS / Future Direct Recorder)")
        rt.setObjectName("sectionTitle")
        rl.addWidget(rt)
        rr = QHBoxLayout()
        rr.addWidget(QLabel("Output Folder:"))
        self.rec_dir_edit = QLineEdit()
        rr.addWidget(self.rec_dir_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_dir)
        rr.addWidget(browse)
        rr.addWidget(QLabel("Container:"))
        self.container_combo = QComboBox()
        self.container_combo.addItems(["mkv", "mp4"])
        rr.addWidget(self.container_combo)
        rl.addLayout(rr)
        rec_note = QLabel(
            "Direct in-app FFmpeg MP4/MKV recording is planned for Phase 6. "
            "Use OBS Studio / Streamlabs recording with the Browser Source above today."
        )
        rec_note.setObjectName("mutedText")
        rl.addWidget(rec_note)
        lay.addWidget(rec_card)

        lay.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll)

    def _copy_url(self) -> None:
        QGuiApplication.clipboard().setText(self.url_label.text())

    def _browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Recording Folder", self.rec_dir_edit.text())
        if chosen:
            self.rec_dir_edit.setText(chosen)
            self.recording_dir_changed.emit(chosen)

    def update_state(
        self,
        running: bool,
        url: str,
        video_clients: int,
        audio_clients: int,
        ws_port: int,
        vcam: VirtualCameraStatus,
        audio_out: AudioOutputInfo,
    ) -> None:
        self.url_label.setText(url)
        self.obs_btn.setText("Stop OBS Server" if running else "Start OBS Server")
        self.obs_btn.setObjectName("dangerBtn" if running else "primaryBtn")
        self.obs_btn.style().unpolish(self.obs_btn)
        self.obs_btn.style().polish(self.obs_btn)
        if running:
            self.server_stats_lbl.setText(
                f"RUNNING  •  Video clients: {video_clients}  •  "
                f"Audio WS clients: {audio_clients} (ws://127.0.0.1:{ws_port}/audio)"
            )
        else:
            self.server_stats_lbl.setText("Server status: Stopped")

        self.vcam_btn.setEnabled(vcam.available)
        self.vcam_btn.setText("Stop Virtual Cam" if vcam.active else "Start Virtual Cam")
        self.vcam_lbl.setText(vcam.detail)
        self.audio_out_lbl.setText(audio_out.note)
