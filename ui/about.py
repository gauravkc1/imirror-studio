"""About page showing honest feature matrix, architecture summary, and licenses."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__, __version__


FEATURE_STATUS_ROWS = [
    ("Windows interface", "Implemented", "PySide6 dark studio UI (tested via headless smoke & unit tests)"),
    ("AirPlay discovery", "Implemented", "mDNS advertiser (_airplay._tcp / _raop._tcp) via zeroconf or stdlib"),
    ("AirPlay connection", "Implemented", "RTSP/HTTP control server + UxPlay (GPLv3) FairPlay v3 bridge"),
    ("iPhone video reception", "Blocked", "Requires UxPlay (GPLv3) installed & physical iPhone test"),
    ("Video rendering", "Implemented", "Qt RGB renderer + FFmpeg HW decoder + Win32 window capturer"),
    ("WASAPI capture", "Implemented", "sounddevice WASAPI mic + native ctypes WASAPI loopback"),
    ("Audio mixing", "Implemented", "48 kHz Float32 6-ch mixer, ring buffer, sync delay, soft limiter"),
    ("Bluetooth fallback", "Implemented", "Selectable BT/input channel with echo-duplicate guard"),
    ("OBS video", "Implemented", "Local MJPEG Browser Source at http://127.0.0.1:8765/obs/"),
    ("OBS audio", "Implemented", "WebSocket PCM16 live audio stream to Browser Source"),
    ("USB mirroring", "Blocked", "Apple CoreMediaIO USB protocol requires driver switching; detector only"),
    ("Windows installer", "Implemented", "PyInstaller spec + Inno Setup .iss + build_windows.ps1"),
]


class AboutPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)

        t = QLabel(f"{__app_name__} v{__version__}")
        t.setObjectName("pageTitle")
        sub = QLabel(
            "Windows 10/11 (x64) iPhone Screen Mirroring & OBS/Streamlabs Streaming Studio. "
            "No iPhone app, profile, jailbreak, or developer mode required."
        )
        sub.setWordWrap(True)
        sub.setObjectName("mutedText")
        lay.addWidget(t)
        lay.addWidget(sub)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        st = QLabel("Honest Feature Status Matrix")
        st.setObjectName("sectionTitle")
        cl.addWidget(st)

        tbl = QTableWidget(len(FEATURE_STATUS_ROWS), 3)
        tbl.setHorizontalHeaderLabels(["Feature", "Status", "Engineering Notes"])
        tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for r, (feat, status, notes) in enumerate(FEATURE_STATUS_ROWS):
            tbl.setItem(r, 0, QTableWidgetItem(feat))
            tbl.setItem(r, 1, QTableWidgetItem(status))
            tbl.setItem(r, 2, QTableWidgetItem(notes))
        cl.addWidget(tbl)
        lay.addWidget(card, 1)

        lic = QFrame()
        lic.setObjectName("card")
        ll = QVBoxLayout(lic)
        ll.setContentsMargins(16, 14, 16, 14)
        lt = QLabel("External Dependencies & Licenses")
        lt.setObjectName("sectionTitle")
        ll.addWidget(lt)
        lb = QLabel(
            "• PySide6 (LGPLv3)  • NumPy (BSD-3)  • sounddevice (MIT)  • soxr (LGPLv2.1+)  • psutil (BSD-3)\n"
            "• Optional: zeroconf (LGPLv2.1)  • cryptography (Apache-2.0/BSD)  • pyvirtualcam (GPLv2)\n"
            "• External binaries (invoked as separate processes): FFmpeg (LGPL/GPL), UxPlay (GPLv3).\n"
            "See docs/LICENSES.md for full attribution and distribution compliance details."
        )
        lb.setWordWrap(True)
        lb.setObjectName("mutedText")
        ll.addWidget(lb)
        lay.addWidget(lic)
