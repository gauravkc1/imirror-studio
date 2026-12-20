"""Clean vector illustration for iPhone -> Windows wireless mirroring."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget


class ConnectionGraphicWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 145)
        self.setMaximumHeight(165)
        self._active = False

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0

        accent = QColor("#34d399" if self._active else "#38bdf8")

        # iPhone outline (left)
        phone_rect = QRectF(cx - 126, cy - 52, 54, 104)
        p.setBrush(QColor("#0f172a"))
        p.setPen(QPen(accent, 2.2))
        p.drawRoundedRect(phone_rect, 11, 11)
        p.setBrush(QColor("#1e293b"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(cx - 109, cy - 46, 20, 5), 2.5, 2.5)
        p.setBrush(QColor("#13233b"))
        p.drawRoundedRect(QRectF(cx - 120, cy - 36, 42, 74), 5, 5)

        # Wireless arcs (center)
        for radius, alpha in [(22, 230), (36, 155), (50, 90)]:
            col = QColor(accent)
            col.setAlpha(alpha)
            p.setPen(QPen(col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            arc_rect = QRectF(cx - 60 - radius, cy - radius, radius * 2, radius * 2)
            p.drawArc(arc_rect, -35 * 16, 70 * 16)

        # Arrow line
        pen = QPen(accent, 1.8, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawLine(int(cx - 8), int(cy), int(cx + 22), int(cy))

        # Windows monitor (right)
        mon_rect = QRectF(cx + 26, cy - 46, 118, 76)
        p.setBrush(QColor("#0f172a"))
        p.setPen(QPen(QColor("#64748b"), 2.2))
        p.drawRoundedRect(mon_rect, 8, 8)
        p.setBrush(QColor("#13233b"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(cx + 33, cy - 39, 104, 62), 4, 4)
        # Monitor stand
        p.setBrush(QColor("#475569"))
        p.drawRect(QRectF(cx + 76, cy + 30, 18, 12))
        p.drawRoundedRect(QRectF(cx + 58, cy + 42, 54, 6), 3, 3)

        # Small inner screen mirror badge
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 60))
        p.setPen(QPen(accent, 1.2))
        p.drawRoundedRect(QRectF(cx + 70, cy - 28, 30, 40), 4, 4)
