"""Main Windows application shell: Header, Sidebar, Stacked Pages, Fullscreen."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__
from app.config import AppConfig
from ui.about import AboutPage
from ui.audio_mixer import AudioMixerPage
from ui.components.status_badge import StatusBadge
from ui.dashboard import DashboardPage
from ui.devices import DevicesPage
from ui.mirroring import MirroringPage
from ui.settings import SettingsPage
from ui.streaming import StreamingPage
from ui.theme import DARK_STYLESHEET


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.setWindowTitle(__app_name__)
        self.resize(1260, 800)
        self.setMinimumSize(980, 640)
        self.setStyleSheet(DARK_STYLESHEET)

        root = QWidget()
        root.setObjectName("rootWindow")
        self.setCentralWidget(root)
        main_lay = QVBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # Header
        self.header = QFrame()
        self.header.setObjectName("headerBar")
        self.header.setFixedHeight(54)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(18, 0, 14, 0)
        hl.setSpacing(12)

        logo = QLabel("◈")
        logo.setStyleSheet("color: #38bdf8; font-size: 16pt; font-weight: 700;")
        hl.addWidget(logo)
        title = QLabel(__app_name__)
        title.setObjectName("appTitle")
        hl.addWidget(title)
        hl.addSpacing(12)

        self.status_badge = StatusBadge("Stopped", "idle")
        hl.addWidget(self.status_badge)
        hl.addStretch()

        self.header_obs_badge = StatusBadge("OBS Off", "idle")
        hl.addWidget(self.header_obs_badge)

        settings_btn = QPushButton("Settings")
        settings_btn.clicked.connect(lambda: self.navigate_to("settings"))
        hl.addWidget(settings_btn)

        # Window controls (standard frame kept for native Windows Snap/Aero)
        main_lay.addWidget(self.header)

        # Body = Sidebar + Pages
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(205)
        sl = QVBoxLayout(self.sidebar)
        sl.setContentsMargins(10, 14, 10, 14)
        sl.setSpacing(4)

        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage()
        self.mirroring_page = MirroringPage()
        self.audio_mixer_page = AudioMixerPage()
        self.streaming_page = StreamingPage()
        self.devices_page = DevicesPage()
        self.settings_page = SettingsPage(config)
        self.about_page = AboutPage()

        self._page_map: dict[str, QWidget] = {
            "dashboard": self.dashboard_page,
            "mirroring": self.mirroring_page,
            "audio": self.audio_mixer_page,
            "streaming": self.streaming_page,
            "recording": self.streaming_page,  # Dedicated recording card on Streaming page
            "devices": self.devices_page,
            "settings": self.settings_page,
            "about": self.about_page,
        }
        added: set[int] = set()
        for widget in self._page_map.values():
            if id(widget) not in added:
                self.pages.addWidget(widget)
                added.add(id(widget))

        nav_items = [
            ("dashboard", "Dashboard"),
            ("mirroring", "Screen Mirroring"),
            ("audio", "Audio Mixer"),
            ("streaming", "Streaming"),
            ("recording", "Recording"),
            ("devices", "Devices"),
            ("settings", "Settings"),
            ("about", "About"),
        ]
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked, k=key: self.navigate_to(k))
            self._nav_group.addButton(btn)
            self._nav_buttons[key] = btn
            sl.addWidget(btn)
            if key == "recording":
                sl.addSpacing(8)
        sl.addStretch()

        footer_note = QLabel("Windows x64  •  No iOS App")
        footer_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_note.setStyleSheet("font-size: 8pt; color: #475569; padding: 6px;")
        sl.addWidget(footer_note)

        body_row.addWidget(self.sidebar)
        body_row.addWidget(self.pages, 1)
        main_lay.addLayout(body_row, 1)

        self.dashboard_page.open_mirroring_clicked.connect(lambda: self.navigate_to("mirroring"))
        self.mirroring_page.fullscreen_clicked.connect(self.toggle_fullscreen_mirror)
        self.navigate_to("dashboard")

    def navigate_to(self, key: str) -> None:
        widget = self._page_map.get(key)
        if widget is None:
            return
        self.pages.setCurrentWidget(widget)
        btn = self._nav_buttons.get(key)
        if btn:
            btn.setChecked(True)

    def toggle_fullscreen_mirror(self) -> None:
        if self.isFullScreen():
            self.header.setVisible(True)
            self.sidebar.setVisible(True)
            self.showNormal()
        else:
            self.navigate_to("mirroring")
            self.header.setVisible(False)
            self.sidebar.setVisible(False)
            self.showFullScreen()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.toggle_fullscreen_mirror()
            return
        super().keyPressEvent(event)
