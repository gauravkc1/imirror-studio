"""Devices page — Apple USB devices, Windows Audio devices, and network interfaces."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from audio.device_manager import AudioDeviceInfo
from networking.transport import NetworkInterfaceInfo
from receiver.usb.device_detector import AppleUSBDevice


class DevicesPage(QWidget):
    rescan_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        top = QHBoxLayout()
        tb = QVBoxLayout()
        t = QLabel("Devices & Interfaces")
        t.setObjectName("pageTitle")
        sub = QLabel("Live enumeration of Windows USB (Apple VID_05AC), WASAPI Audio, and LAN IPv4 interfaces")
        sub.setObjectName("mutedText")
        tb.addWidget(t)
        tb.addWidget(sub)
        top.addLayout(tb)
        top.addStretch()
        btn = QPushButton("Rescan Devices")
        btn.setObjectName("primaryBtn")
        btn.clicked.connect(self.rescan_clicked.emit)
        top.addWidget(btn)
        lay.addLayout(top)

        # USB Card
        usb_card = QFrame()
        usb_card.setObjectName("card")
        ul = QVBoxLayout(usb_card)
        ul.setContentsMargins(16, 14, 16, 14)
        ut = QLabel("Apple USB Devices (VID_05AC)")
        ut.setObjectName("sectionTitle")
        ul.addWidget(ut)
        self.usb_note = QLabel("Press Rescan Devices to inspect USB.")
        self.usb_note.setWordWrap(True)
        self.usb_note.setObjectName("mutedText")
        ul.addWidget(self.usb_note)
        self.usb_table = _make_table(["Name", "VID:PID", "Class", "Status", "USB Mirroring"])
        self.usb_table.setMaximumHeight(160)
        ul.addWidget(self.usb_table)
        lay.addWidget(usb_card)

        # Audio Card
        au_card = QFrame()
        au_card.setObjectName("card")
        al = QVBoxLayout(au_card)
        al.setContentsMargins(16, 14, 16, 14)
        at = QLabel("Windows WASAPI Audio Devices")
        at.setObjectName("sectionTitle")
        al.addWidget(at)
        self.audio_table = _make_table(["Device Name", "Host API", "In/Out", "Rate", "Flags"])
        al.addWidget(self.audio_table, 1)
        lay.addWidget(au_card, 1)

        # Network Card
        net_card = QFrame()
        net_card.setObjectName("card")
        nl = QVBoxLayout(net_card)
        nl.setContentsMargins(16, 14, 16, 14)
        nt = QLabel("Local Network Interfaces")
        nt.setObjectName("sectionTitle")
        nl.addWidget(nt)
        self.net_table = _make_table(["Interface", "IPv4 Address", "Type"])
        self.net_table.setMaximumHeight(130)
        nl.addWidget(self.net_table)
        lay.addWidget(net_card)

    def update_devices(
        self,
        usb_devices: list[AppleUSBDevice],
        usb_note: str,
        audio_devices: list[AudioDeviceInfo],
        net_ifaces: list[NetworkInterfaceInfo],
    ) -> None:
        self.usb_note.setText(usb_note)
        self.usb_table.setRowCount(len(usb_devices))
        for r, d in enumerate(usb_devices):
            self.usb_table.setItem(r, 0, QTableWidgetItem(d.name))
            self.usb_table.setItem(r, 1, QTableWidgetItem(f"{d.vid}:{d.pid}"))
            self.usb_table.setItem(r, 2, QTableWidgetItem(d.device_class))
            self.usb_table.setItem(r, 3, QTableWidgetItem(d.status))
            self.usb_table.setItem(
                r,
                4,
                QTableWidgetItem("Tether Only (No Video)" if d.is_network_tether else "Not Supported"),
            )

        self.audio_table.setRowCount(len(audio_devices))
        for r, a in enumerate(audio_devices):
            flags = []
            if a.is_loopback_capable:
                flags.append("Loopback")
            if a.is_bluetooth:
                flags.append("Bluetooth")
            self.audio_table.setItem(r, 0, QTableWidgetItem(a.name))
            self.audio_table.setItem(r, 1, QTableWidgetItem(a.hostapi))
            self.audio_table.setItem(r, 2, QTableWidgetItem(f"{a.max_input_channels}/{a.max_output_channels}"))
            self.audio_table.setItem(r, 3, QTableWidgetItem(f"{a.default_samplerate} Hz"))
            self.audio_table.setItem(r, 4, QTableWidgetItem(", ".join(flags) or "Standard"))

        self.net_table.setRowCount(len(net_ifaces))
        for r, n in enumerate(net_ifaces):
            self.net_table.setItem(r, 0, QTableWidgetItem(n.name))
            self.net_table.setItem(r, 1, QTableWidgetItem(n.ip))
            self.net_table.setItem(r, 2, QTableWidgetItem("Loopback" if n.is_loopback else "LAN"))


def _make_table(headers: list[str]) -> QTableWidget:
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    tbl.verticalHeader().setVisible(False)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    return tbl
