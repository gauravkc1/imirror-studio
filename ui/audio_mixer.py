"""6-channel + Master vertical Audio Mixer console (48 kHz Float32)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from audio.device_manager import AudioDeviceManager
from audio.mixer import CHANNEL_SPECS, ChannelMeterState, ChannelSpec
from ui.components.level_meter import LevelMeterWidget


class ChannelStripWidget(QFrame):
    volume_changed = Signal(str, float)
    mute_toggled = Signal(str, bool)
    sync_changed = Signal(str, float)
    capture_toggled = Signal(str, bool, str)

    def __init__(self, spec: ChannelSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("channelStrip")
        self.setMinimumWidth(148)
        self.setMaximumWidth(185)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 12)
        lay.setSpacing(8)

        title = QLabel(self.spec.label)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-weight: 700; font-size: 9.5pt; color: #f8fafc;")
        lay.addWidget(title)

        self.conn_label = QLabel("Unavailable" if not self.spec.protocol_supported else "Idle")
        self.conn_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.conn_label.setWordWrap(True)
        self.conn_label.setStyleSheet(
            "font-size: 7.5pt; color: #fbbf24;"
            if not self.spec.protocol_supported
            else "font-size: 7.5pt; color: #64748b;"
        )
        lay.addWidget(self.conn_label)

        self.device_combo = QComboBox()
        self.device_combo.setToolTip(self.spec.availability_note)
        self.device_combo.setEnabled(
            self.spec.source_kind in ("wasapi_input", "bluetooth")
        )
        lay.addWidget(self.device_combo)

        # Meter + Fader row
        mf_row = QHBoxLayout()
        mf_row.addStretch()
        self.meter = LevelMeterWidget()
        mf_row.addWidget(self.meter)

        self.slider = QSlider(Qt.Orientation.Vertical)
        self.slider.setRange(0, 150)
        self.slider.setValue(100)
        self.slider.setMinimumHeight(140)
        self.slider.setEnabled(self.spec.protocol_supported)
        self.slider.valueChanged.connect(self._on_slider)
        mf_row.addWidget(self.slider)
        mf_row.addStretch()
        lay.addLayout(mf_row)

        self.vol_label = QLabel("100%")
        self.vol_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.vol_label.setObjectName("mutedText")
        lay.addWidget(self.vol_label)

        # Sync offset (ms)
        sync_row = QHBoxLayout()
        slbl = QLabel("Sync:")
        slbl.setStyleSheet("font-size: 7.5pt; color: #64748b;")
        self.sync_spin = QDoubleSpinBox()
        self.sync_spin.setRange(0.0, 500.0)
        self.sync_spin.setSingleStep(5.0)
        self.sync_spin.setSuffix(" ms")
        self.sync_spin.setDecimals(0)
        self.sync_spin.setEnabled(self.spec.protocol_supported)
        self.sync_spin.valueChanged.connect(lambda v: self.sync_changed.emit(self.spec.key, v))
        sync_row.addWidget(slbl)
        sync_row.addWidget(self.sync_spin, 1)
        lay.addLayout(sync_row)

        # Capture start/stop button for WASAPI & Bluetooth inputs
        self.cap_btn = QPushButton(
            "Enable" if self.spec.source_kind in ("wasapi_input", "wasapi_loopback", "bluetooth") else "Protocol"
        )
        self.cap_btn.setCheckable(True)
        self.cap_btn.setEnabled(self.spec.source_kind in ("wasapi_input", "wasapi_loopback", "bluetooth"))
        self.cap_btn.toggled.connect(self._on_capture_toggle)
        lay.addWidget(self.cap_btn)

        # Mute button
        self.mute_btn = QPushButton("Mute")
        self.mute_btn.setObjectName("muteBtn")
        self.mute_btn.setCheckable(True)
        self.mute_btn.setEnabled(self.spec.protocol_supported)
        self.mute_btn.toggled.connect(self._on_mute)
        lay.addWidget(self.mute_btn)

    def _on_slider(self, value: int) -> None:
        self.vol_label.setText(f"{value}%")
        self.volume_changed.emit(self.spec.key, value / 100.0)

    def _on_mute(self, checked: bool) -> None:
        self.mute_btn.setText("Muted" if checked else "Mute")
        self.mute_toggled.emit(self.spec.key, checked)

    def _on_capture_toggle(self, checked: bool) -> None:
        self.cap_btn.setText("Disable" if checked else "Enable")
        self.capture_toggled.emit(self.spec.key, checked, self.device_combo.currentText())

    def populate_devices(self, names: list[str], selected: str = "") -> None:
        prev = selected or self.device_combo.currentText()
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        if not names:
            if self.spec.source_kind == "wasapi_loopback":
                self.device_combo.addItem("Default System Output (Loopback)")
            elif self.spec.source_kind == "airplay":
                self.device_combo.addItem("AirPlay Receiver Stream")
            elif not self.spec.protocol_supported:
                self.device_combo.addItem("Not exposed by AirPlay")
            else:
                self.device_combo.addItem("No device detected")
        else:
            self.device_combo.addItems(names)
            idx = self.device_combo.findText(prev)
            if idx >= 0:
                self.device_combo.setCurrentIndex(idx)
        self.device_combo.blockSignals(False)

    def apply_meter(self, st: ChannelMeterState) -> None:
        self.meter.set_levels(st.rms_db, st.peak_db)
        if st.suppressed_by_echo_guard:
            self.conn_label.setText("Echo Guard (Muted)")
            self.conn_label.setStyleSheet("font-size: 7.5pt; color: #fbbf24;")
        elif not self.spec.protocol_supported:
            self.conn_label.setText("Not exposed by iOS")
            self.conn_label.setStyleSheet("font-size: 7.5pt; color: #fbbf24;")
        elif st.active:
            self.conn_label.setText(st.status_text)
            self.conn_label.setStyleSheet("font-size: 7.5pt; color: #34d399;")
        else:
            self.conn_label.setText(st.status_text)
            self.conn_label.setStyleSheet("font-size: 7.5pt; color: #64748b;")


class AudioMixerPage(QWidget):
    channel_volume_changed = Signal(str, float)
    channel_mute_toggled = Signal(str, bool)
    channel_sync_changed = Signal(str, float)
    channel_capture_toggled = Signal(str, bool, str)
    master_volume_changed = Signal(float)
    master_mute_toggled = Signal(bool)
    limiter_toggled = Signal(bool)
    echo_guard_toggled = Signal(bool)
    monitor_toggled = Signal(bool, str)
    refresh_devices_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.strips: dict[str, ChannelStripWidget] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)

        top = QHBoxLayout()
        tb = QVBoxLayout()
        t = QLabel("Audio Mixer")
        t.setObjectName("pageTitle")
        sub = QLabel("48 kHz Float32 internal bus  •  Independent buffers  •  Soft limiter & echo guard")
        sub.setObjectName("mutedText")
        tb.addWidget(t)
        tb.addWidget(sub)
        top.addLayout(tb)
        top.addStretch()

        refresh_btn = QPushButton("Refresh Audio Devices")
        refresh_btn.clicked.connect(self.refresh_devices_clicked.emit)
        top.addWidget(refresh_btn)
        outer.addLayout(top)

        # Controls bar
        ctrl = QFrame()
        ctrl.setObjectName("card")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(14, 10, 14, 10)
        cl.setSpacing(16)

        self.echo_guard_chk = QCheckBox("Echo Guard (prevent duplicate iPhone + Bluetooth)")
        self.echo_guard_chk.setChecked(True)
        self.echo_guard_chk.toggled.connect(self.echo_guard_toggled.emit)
        cl.addWidget(self.echo_guard_chk)

        self.limiter_chk = QCheckBox("Soft Limiter (-1.0 dBFS)")
        self.limiter_chk.setChecked(True)
        self.limiter_chk.toggled.connect(self.limiter_toggled.emit)
        cl.addWidget(self.limiter_chk)

        cl.addStretch()

        self.monitor_chk = QCheckBox("Monitor Out:")
        self.monitor_chk.toggled.connect(
            lambda on: self.monitor_toggled.emit(on, self.monitor_combo.currentText())
        )
        cl.addWidget(self.monitor_chk)
        self.monitor_combo = QComboBox()
        self.monitor_combo.setMinimumWidth(190)
        cl.addWidget(self.monitor_combo)
        outer.addWidget(ctrl)

        # Scrollable strip row
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        strip_holder = QWidget()
        s_lay = QHBoxLayout(strip_holder)
        s_lay.setContentsMargins(0, 0, 0, 0)
        s_lay.setSpacing(10)

        for spec in CHANNEL_SPECS:
            strip = ChannelStripWidget(spec)
            strip.volume_changed.connect(self.channel_volume_changed.emit)
            strip.mute_toggled.connect(self.channel_mute_toggled.emit)
            strip.sync_changed.connect(self.channel_sync_changed.emit)
            strip.capture_toggled.connect(self.channel_capture_toggled.emit)
            self.strips[spec.key] = strip
            s_lay.addWidget(strip)

        # Master strip
        master = QFrame()
        master.setObjectName("channelStrip")
        master.setStyleSheet("QFrame#channelStrip { border: 1px solid #38bdf8; }")
        master.setMinimumWidth(150)
        ml = QVBoxLayout(master)
        ml.setContentsMargins(10, 12, 10, 12)
        ml.setSpacing(8)
        mtitle = QLabel("MASTER BUS")
        mtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mtitle.setStyleSheet("font-weight: 700; font-size: 9.5pt; color: #38bdf8;")
        ml.addWidget(mtitle)

        self.clip_label = QLabel("Clips: 0")
        self.clip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clip_label.setObjectName("mutedText")
        ml.addWidget(self.clip_label)

        mf = QHBoxLayout()
        mf.addStretch()
        self.master_meter = LevelMeterWidget()
        mf.addWidget(self.master_meter)
        self.master_slider = QSlider(Qt.Orientation.Vertical)
        self.master_slider.setRange(0, 150)
        self.master_slider.setValue(100)
        self.master_slider.setMinimumHeight(140)
        self.master_slider.valueChanged.connect(self._on_master_vol)
        mf.addWidget(self.master_slider)
        mf.addStretch()
        ml.addLayout(mf)

        self.master_vol_lbl = QLabel("100%")
        self.master_vol_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.master_vol_lbl.setObjectName("mutedText")
        ml.addWidget(self.master_vol_lbl)

        self.master_mute = QPushButton("Mute Master")
        self.master_mute.setObjectName("muteBtn")
        self.master_mute.setCheckable(True)
        self.master_mute.toggled.connect(self.master_mute_toggled.emit)
        ml.addWidget(self.master_mute)

        s_lay.addWidget(master)
        s_lay.addStretch()
        scroll.setWidget(strip_holder)
        outer.addWidget(scroll, 1)

        # Honest protocol note
        self.guard_note_label = QLabel(
            "Note: Standard iOS AirPlay Screen Mirroring does not expose the iPhone microphone "
            "or a separate teammate voice-chat track. Use a Windows USB mic and Bluetooth "
            "fallback as independent inputs when needed."
        )
        self.guard_note_label.setWordWrap(True)
        self.guard_note_label.setObjectName("mutedText")
        outer.addWidget(self.guard_note_label)

    def _on_master_vol(self, value: int) -> None:
        self.master_vol_lbl.setText(f"{value}%")
        self.master_volume_changed.emit(value / 100.0)

    def populate_devices(self, dm: AudioDeviceManager, saved_channels: dict) -> None:
        inputs = [d.name for d in dm.input_devices()]
        bt_inputs = [d.name for d in dm.bluetooth_input_devices()] or inputs
        outputs = [d.name for d in dm.output_devices()]

        for key, strip in self.strips.items():
            cfg = saved_channels.get(key)
            sel = cfg.device_name if cfg else ""
            if key == "windows_mic":
                strip.populate_devices(inputs, sel)
            elif key == "bluetooth_audio":
                strip.populate_devices(bt_inputs, sel)
            else:
                strip.populate_devices([], sel)

            if cfg:
                strip.slider.blockSignals(True)
                strip.slider.setValue(int(round(cfg.volume * 100)))
                strip.vol_label.setText(f"{int(round(cfg.volume * 100))}%")
                strip.slider.blockSignals(False)
                strip.mute_btn.blockSignals(True)
                strip.mute_btn.setChecked(cfg.muted)
                strip.mute_btn.setText("Muted" if cfg.muted else "Mute")
                strip.mute_btn.blockSignals(False)
                strip.sync_spin.blockSignals(True)
                strip.sync_spin.setValue(cfg.sync_offset_ms)
                strip.sync_spin.blockSignals(False)

        self.monitor_combo.clear()
        self.monitor_combo.addItems(outputs if outputs else ["No output device"])

    def update_meters(
        self,
        channel_states: dict[str, ChannelMeterState],
        master_rms_db: float,
        master_peak_db: float,
        clipping_events: int,
        guard_note: str,
    ) -> None:
        for key, st in channel_states.items():
            if key in self.strips:
                self.strips[key].apply_meter(st)
        self.master_meter.set_levels(master_rms_db, master_peak_db)
        self.clip_label.setText(f"Clips: {clipping_events}")
        if "active" in guard_note.lower():
            self.guard_note_label.setText(guard_note)
