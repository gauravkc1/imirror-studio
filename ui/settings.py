"""Settings page with persistent config controls, dependency diagnostics, and live logs."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import AppConfig
from app.diagnostics import CheckResult
from app.logger import LogEntry, get_log_file_path


class SettingsPage(QWidget):
    save_clicked = Signal(AppConfig)
    run_diagnostics_clicked = Signal()

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._config = config
        self._build_ui()
        self.load_from_config(config)

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        t = QLabel("Settings & Diagnostics")
        t.setObjectName("pageTitle")
        top.addWidget(t)
        top.addStretch()
        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("primaryBtn")
        self.save_btn.clicked.connect(self._emit_save)
        top.addWidget(self.save_btn)
        lay.addLayout(top)

        tabs = QTabWidget()

        # Tab 1: Connection
        t_conn = QWidget()
        f1 = QFormLayout(t_conn)
        self.rx_name_edit = QLineEdit()
        self.backend_combo = QComboBox()
        self.backend_combo.addItems(["auto", "uxplay", "native"])
        self.uxplay_edit = QLineEdit()
        ux_row = QHBoxLayout()
        ux_row.addWidget(self.uxplay_edit, 1)
        ux_browse = QPushButton("Browse…")
        ux_browse.clicked.connect(lambda: self._browse_exe(self.uxplay_edit, "Select uxplay.exe"))
        ux_row.addWidget(ux_browse)
        self.rtsp_port_spin = QSpinBox()
        self.rtsp_port_spin.setRange(1024, 65535)
        self.mdns_chk = QCheckBox("Advertise AirPlay via mDNS (_airplay._tcp)")
        self.auto_start_chk = QCheckBox("Start receiver automatically on launch")
        self.auto_reconn_chk = QCheckBox("Auto-reconnect when session drops")
        self.pin_chk = QCheckBox("Require PIN code (UxPlay backend)")
        self.startup_chk = QCheckBox("Launch iMirror Studio on Windows startup (preference)")
        f1.addRow("Receiver Name:", self.rx_name_edit)
        f1.addRow("Receiver Backend:", self.backend_combo)
        f1.addRow("UxPlay Executable:", ux_row)
        f1.addRow("AirPlay RTSP Port:", self.rtsp_port_spin)
        f1.addRow("", self.mdns_chk)
        f1.addRow("", self.auto_start_chk)
        f1.addRow("", self.auto_reconn_chk)
        f1.addRow("", self.pin_chk)
        f1.addRow("", self.startup_chk)
        tabs.addTab(t_conn, "Connection")

        # Tab 2: Video & Audio
        t_av = QWidget()
        f2 = QFormLayout(t_av)
        self.res_combo = QComboBox()
        self.res_combo.addItems(["1920x1080", "1280x720", "2560x1440", "3840x2160"])
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(15, 120)
        self.hw_combo = QComboBox()
        self.hw_combo.addItems(["auto", "d3d11va", "cuda", "qsv", "amf", "none"])
        self.ffmpeg_edit = QLineEdit()
        ff_row = QHBoxLayout()
        ff_row.addWidget(self.ffmpeg_edit, 1)
        ff_browse = QPushButton("Browse…")
        ff_browse.clicked.connect(lambda: self._browse_exe(self.ffmpeg_edit, "Select ffmpeg.exe"))
        ff_row.addWidget(ff_browse)
        self.sr_combo = QComboBox()
        self.sr_combo.addItems(["48000", "44100"])
        self.buf_spin = QSpinBox()
        self.buf_spin.setRange(128, 4096)
        self.buf_spin.setSingleStep(128)
        self.obs_port_spin = QSpinBox()
        self.obs_port_spin.setRange(1024, 65535)
        self.obs_auto_chk = QCheckBox("Auto-start local OBS Browser Source server (127.0.0.1)")
        f2.addRow("Max Video Resolution:", self.res_combo)
        f2.addRow("Target FPS:", self.fps_spin)
        f2.addRow("Hardware Acceleration:", self.hw_combo)
        f2.addRow("FFmpeg Executable:", ff_row)
        f2.addRow("Audio Sample Rate (Hz):", self.sr_combo)
        f2.addRow("Audio Buffer Size (frames):", self.buf_spin)
        f2.addRow("OBS HTTP Port:", self.obs_port_spin)
        f2.addRow("", self.obs_auto_chk)
        tabs.addTab(t_av, "Video, Audio & OBS")

        # Tab 3: Diagnostics
        t_diag = QWidget()
        dl = QVBoxLayout(t_diag)
        dh = QHBoxLayout()
        dh.addWidget(QLabel("System & Dependency Checks"))
        dh.addStretch()
        recheck = QPushButton("Run Diagnostics")
        recheck.clicked.connect(self.run_diagnostics_clicked.emit)
        dh.addWidget(recheck)
        dl.addLayout(dh)
        self.diag_table = QTableWidget(0, 4)
        self.diag_table.setHorizontalHeaderLabels(["Component", "Status", "Detail", "Recommendation"])
        self.diag_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.diag_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.diag_table.verticalHeader().setVisible(False)
        dl.addWidget(self.diag_table)
        tabs.addTab(t_diag, "Diagnostics")

        # Tab 4: Logs
        t_logs = QWidget()
        ll = QVBoxLayout(t_logs)
        lh = QHBoxLayout()
        self.log_path_lbl = QLabel(f"Log file: {get_log_file_path() or '—'}")
        self.log_path_lbl.setObjectName("mutedText")
        lh.addWidget(self.log_path_lbl, 1)
        clr = QPushButton("Clear View")
        clr.clicked.connect(lambda: self.log_view.clear())
        lh.addWidget(clr)
        ll.addLayout(lh)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1000)
        self.log_view.setStyleSheet('font-family: "Cascadia Code", "Consolas", monospace; font-size: 8.5pt;')
        ll.addWidget(self.log_view)
        tabs.addTab(t_logs, "Logs")

        lay.addWidget(tabs, 1)

    def _browse_exe(self, target: QLineEdit, title: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, title, target.text(), "Executables (*.exe);;All Files (*.*)")
        if path:
            target.setText(path)

    def load_from_config(self, cfg: AppConfig) -> None:
        self._config = cfg
        self.rx_name_edit.setText(cfg.receiver.receiver_name)
        self.backend_combo.setCurrentText(cfg.receiver.backend)
        self.uxplay_edit.setText(cfg.receiver.uxplay_path)
        self.rtsp_port_spin.setValue(cfg.receiver.rtsp_port)
        self.mdns_chk.setChecked(cfg.receiver.advertise_mdns)
        self.auto_start_chk.setChecked(cfg.receiver.auto_start_discovery)
        self.auto_reconn_chk.setChecked(cfg.receiver.auto_reconnect)
        self.pin_chk.setChecked(cfg.receiver.require_pin)
        self.startup_chk.setChecked(cfg.general.launch_on_startup)

        res_str = f"{cfg.video.max_width}x{cfg.video.max_height}"
        if self.res_combo.findText(res_str) < 0:
            self.res_combo.addItem(res_str)
        self.res_combo.setCurrentText(res_str)
        self.fps_spin.setValue(cfg.video.target_fps)
        self.hw_combo.setCurrentText(cfg.video.hw_accel)
        self.ffmpeg_edit.setText(cfg.video.ffmpeg_path)
        self.sr_combo.setCurrentText(str(cfg.audio.sample_rate))
        self.buf_spin.setValue(cfg.audio.buffer_size)
        self.obs_port_spin.setValue(cfg.streaming.obs_port)
        self.obs_auto_chk.setChecked(cfg.streaming.auto_start_obs_server)

    def _emit_save(self) -> None:
        cfg = self._config
        cfg.receiver.receiver_name = self.rx_name_edit.text().strip() or cfg.receiver.receiver_name
        cfg.receiver.backend = self.backend_combo.currentText()
        cfg.receiver.uxplay_path = self.uxplay_edit.text().strip()
        cfg.receiver.rtsp_port = self.rtsp_port_spin.value()
        cfg.receiver.advertise_mdns = self.mdns_chk.isChecked()
        cfg.receiver.auto_start_discovery = self.auto_start_chk.isChecked()
        cfg.receiver.auto_reconnect = self.auto_reconn_chk.isChecked()
        cfg.receiver.require_pin = self.pin_chk.isChecked()
        cfg.general.launch_on_startup = self.startup_chk.isChecked()

        w_s, h_s = self.res_combo.currentText().split("x")
        cfg.video.max_width = int(w_s)
        cfg.video.max_height = int(h_s)
        cfg.video.target_fps = self.fps_spin.value()
        cfg.video.hw_accel = self.hw_combo.currentText()
        cfg.video.ffmpeg_path = self.ffmpeg_edit.text().strip()

        cfg.audio.sample_rate = int(self.sr_combo.currentText())
        cfg.audio.buffer_size = self.buf_spin.value()
        cfg.streaming.obs_port = self.obs_port_spin.value()
        cfg.streaming.auto_start_obs_server = self.obs_auto_chk.isChecked()
        cfg.validate()
        self.save_clicked.emit(cfg)

    def set_diagnostics(self, results: list[CheckResult]) -> None:
        self.diag_table.setRowCount(len(results))
        for r, item in enumerate(results):
            self.diag_table.setItem(r, 0, QTableWidgetItem(item.name))
            self.diag_table.setItem(r, 1, QTableWidgetItem(item.status.upper()))
            self.diag_table.setItem(r, 2, QTableWidgetItem(item.detail))
            self.diag_table.setItem(r, 3, QTableWidgetItem(item.hint))

    def append_log_entry(self, entry: LogEntry) -> None:
        self.log_view.appendPlainText(
            f"{entry.timestamp} [{entry.level:<7}] {entry.logger_name}: {entry.message}"
        )
