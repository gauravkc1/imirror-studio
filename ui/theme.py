"""Modern dark studio stylesheet inspired by OBS Studio and Elgato Wave Link."""

DARK_STYLESHEET = """
QMainWindow, QWidget#rootWindow {
    background-color: #0b0f17;
    color: #e2e8f0;
    font-family: "Segoe UI", system-ui, sans-serif;
    font-size: 10pt;
}

QWidget {
    color: #e2e8f0;
    font-family: "Segoe UI", system-ui, sans-serif;
}

QFrame#headerBar {
    background-color: #101622;
    border-bottom: 1px solid #1e293b;
}

QFrame#sidebar {
    background-color: #0f1521;
    border-right: 1px solid #1e293b;
}

QFrame#card {
    background-color: #131b2b;
    border: 1px solid #1f2b40;
    border-radius: 10px;
}

QFrame#channelStrip {
    background-color: #131b2b;
    border: 1px solid #1f2b40;
    border-radius: 10px;
}

QFrame#metricTile {
    background-color: #0f172a;
    border: 1px solid #1e293b;
    border-radius: 8px;
}

QFrame#bannerWarn {
    background-color: #261f10;
    border: 1px solid #6b4e16;
    border-radius: 8px;
}

QFrame#bannerInfo {
    background-color: #0d2033;
    border: 1px solid #1e4b75;
    border-radius: 8px;
}

QLabel#appTitle {
    font-size: 13pt;
    font-weight: 700;
    color: #f8fafc;
    letter-spacing: 0.3px;
}

QLabel#pageTitle {
    font-size: 15pt;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#sectionTitle {
    font-size: 10.5pt;
    font-weight: 600;
    color: #cbd5e1;
}

QLabel#mutedText {
    color: #94a3b8;
    font-size: 9pt;
}

QLabel#metricValue {
    font-size: 13pt;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#metricLabel {
    font-size: 8.5pt;
    color: #64748b;
}

QLabel#monoCode {
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 9.5pt;
    color: #38bdf8;
    background-color: #090e1a;
    border: 1px solid #1e293b;
    border-radius: 6px;
    padding: 6px 10px;
}

QPushButton#navBtn {
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 8px;
    color: #94a3b8;
    background-color: transparent;
    font-size: 9.5pt;
    font-weight: 500;
}

QPushButton#navBtn:hover {
    background-color: #172133;
    color: #e2e8f0;
}

QPushButton#navBtn:checked {
    background-color: #172a42;
    color: #38bdf8;
    font-weight: 600;
    border-left: 3px solid #38bdf8;
}

QPushButton {
    background-color: #1e293b;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #273549;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #172030;
}

QPushButton:disabled {
    color: #475569;
    background-color: #111827;
    border-color: #1e293b;
}

QPushButton#primaryBtn {
    background-color: #0284c7;
    color: #f8fafc;
    border: 1px solid #38bdf8;
    font-weight: 600;
}

QPushButton#primaryBtn:hover {
    background-color: #0369a1;
}

QPushButton#dangerBtn {
    background-color: #4c1d2c;
    color: #fda4af;
    border: 1px solid #9f1239;
    font-weight: 600;
}

QPushButton#dangerBtn:hover {
    background-color: #6b2238;
}

QPushButton#muteBtn {
    padding: 5px 10px;
    font-size: 8.5pt;
    font-weight: 600;
}

QPushButton#muteBtn:checked {
    background-color: #7f1d1d;
    border-color: #f43f5e;
    color: #fecdd3;
}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    background-color: #0b1220;
    color: #e2e8f0;
    border: 1px solid #263449;
    border-radius: 6px;
    padding: 5px 8px;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #38bdf8;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #0f172a;
    color: #e2e8f0;
    selection-background-color: #0284c7;
    border: 1px solid #334155;
}

QSlider::groove:vertical {
    width: 6px;
    background: #1e293b;
    border-radius: 3px;
}

QSlider::sub-page:vertical {
    background: #1e293b;
    border-radius: 3px;
}

QSlider::add-page:vertical {
    background: #0ea5e9;
    border-radius: 3px;
}

QSlider::handle:vertical {
    background: #f8fafc;
    border: 2px solid #38bdf8;
    height: 14px;
    margin: 0 -5px;
    border-radius: 7px;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #1e293b;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #0ea5e9;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #f8fafc;
    border: 2px solid #38bdf8;
    width: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #475569;
    background: #0b1220;
}

QCheckBox::indicator:checked {
    background: #0284c7;
    border-color: #38bdf8;
}

QTableWidget {
    background-color: #0f1521;
    border: 1px solid #1f2b40;
    border-radius: 8px;
    gridline-color: #1e293b;
}

QHeaderView::section {
    background-color: #162033;
    color: #94a3b8;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #1f2b40;
    font-weight: 600;
    font-size: 9pt;
}

QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: #0b0f17;
    width: 8px;
}

QScrollBar::handle:vertical {
    background: #243045;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QTabWidget::pane {
    border: 1px solid #1f2b40;
    border-radius: 8px;
    background-color: #131b2b;
    padding: 10px;
}

QTabBar::tab {
    background-color: #0f1521;
    color: #94a3b8;
    padding: 8px 16px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
}

QTabBar::tab:selected {
    background-color: #131b2b;
    color: #38bdf8;
    font-weight: 600;
}
"""
