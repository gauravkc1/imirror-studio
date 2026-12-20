"""Smooth vertical dBFS audio level meter widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget


class LevelMeterWidget(QWidget):
    """Vertical RMS + peak-hold audio level meter (-60 dBFS to 0 dBFS)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(18)
        self.setMinimumHeight(140)
        self._rms_db = -60.0
        self._peak_db = -60.0

    def set_levels(self, rms_db: float, peak_db: float) -> None:
        # Fast attack, gentle release
        self._rms_db = rms_db if rms_db > self._rms_db else (self._rms_db * 0.72 + rms_db * 0.28)
        self._peak_db = peak_db if peak_db > self._peak_db else max(peak_db, self._peak_db - 1.2)
        self.update()

    def _norm(self, db: float) -> float:
        return max(0.0, min(1.0, (db + 60.0) / 60.0))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0a0f1c"))
        p.drawRoundedRect(2, 0, w - 4, h, 4, 4)

        rms_frac = self._norm(self._rms_db)
        bar_h = int(round(rms_frac * (h - 4)))
        if bar_h > 0:
            grad = QLinearGradient(0, h, 0, 0)
            grad.setColorAt(0.0, QColor("#10b981"))
            grad.setColorAt(0.65, QColor("#22c55e"))
            grad.setColorAt(0.84, QColor("#f59e0b"))
            grad.setColorAt(1.0, QColor("#f43f5e"))
            p.setBrush(grad)
            p.drawRoundedRect(3, h - 2 - bar_h, w - 6, bar_h, 3, 3)

        peak_frac = self._norm(self._peak_db)
        if peak_frac > 0.02:
            py = int(round((1.0 - peak_frac) * (h - 4))) + 2
            peak_color = "#f43f5e" if self._peak_db > -3.0 else ("#f59e0b" if self._peak_db > -12.0 else "#e2e8f0")
            p.setBrush(QColor(peak_color))
            p.drawRect(3, max(2, py - 1), w - 6, 2)
