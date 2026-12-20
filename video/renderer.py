"""Low-latency PySide6 video renderer widget for mirrored iPhone frames."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget


class VideoRendererWidget(QWidget):
    """Renders real RGB frames with aspect-ratio preservation & scaling controls."""

    fullscreen_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(320, 200)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        self._qimage: QImage | None = None
        self._frame_ref: np.ndarray | None = None  # keep numpy buffer alive
        self._scaling_mode: str = "fit"  # fit, fill, stretch, native
        self._placeholder_title: str = "No Active Video Stream"
        self._placeholder_subtitle: str = (
            "Waiting for a live iPhone AirPlay mirroring connection.\n"
            "No simulated or prerecorded video is displayed."
        )

    def set_scaling_mode(self, mode: str) -> None:
        if mode in ("fit", "fill", "stretch", "native"):
            self._scaling_mode = mode
            self.update()

    def set_placeholder(self, title: str, subtitle: str) -> None:
        self._placeholder_title = title
        self._placeholder_subtitle = subtitle
        if self._qimage is None:
            self.update()

    def update_frame(self, frame_rgb: np.ndarray | None) -> None:
        if frame_rgb is None:
            self._qimage = None
            self._frame_ref = None
            self.update()
            return
        h, w, ch = frame_rgb.shape
        if ch != 3:
            return
        # Ensure contiguous buffer owned safely during paint
        contiguous = np.ascontiguousarray(frame_rgb)
        self._frame_ref = contiguous
        self._qimage = QImage(
            contiguous.data, w, h, w * 3, QImage.Format.Format_RGB888
        )
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.fullscreen_requested.emit()
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0b0f17"))

        if self._qimage is None or self._qimage.isNull():
            self._paint_placeholder(painter)
            return

        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        tw, th = self.width(), self.height()
        iw, ih = self._qimage.width(), self._qimage.height()
        if iw <= 0 or ih <= 0:
            return

        target_rect = self._compute_target_rect(tw, th, iw, ih)
        painter.drawImage(target_rect, self._qimage)

    def _compute_target_rect(self, tw: int, th: int, iw: int, ih: int) -> QRect:
        if self._scaling_mode == "stretch":
            return QRect(0, 0, tw, th)
        if self._scaling_mode == "native":
            x = (tw - iw) // 2
            y = (th - ih) // 2
            return QRect(x, y, iw, ih)
        src_aspect = iw / ih
        dst_aspect = tw / th if th > 0 else 1.0
        if self._scaling_mode == "fill":
            if src_aspect > dst_aspect:
                nh = th
                nw = int(th * src_aspect)
            else:
                nw = tw
                nh = int(tw / src_aspect)
            return QRect((tw - nw) // 2, (th - nh) // 2, nw, nh)
        # default: fit
        if src_aspect > dst_aspect:
            nw = tw
            nh = int(tw / src_aspect)
        else:
            nh = th
            nw = int(th * src_aspect)
        return QRect((tw - nw) // 2, (th - nh) // 2, nw, nh)

    def _paint_placeholder(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = self.width() // 2, self.height() // 2

        # Subtle dashed frame silhouette
        pen = painter.pen()
        pen.setColor(QColor("#1e293b"))
        pen.setWidth(2)
        painter.setPen(pen)
        box_w, box_h = min(460, self.width() - 40), min(220, self.height() - 40)
        if box_w > 120 and box_h > 80:
            painter.drawRoundedRect(cx - box_w // 2, cy - box_h // 2, box_w, box_h, 14, 14)

        title_font = QFont("Segoe UI", 13, QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor("#cbd5e1"))
        painter.drawText(
            QRect(20, cy - 36, self.width() - 40, 32),
            Qt.AlignmentFlag.AlignCenter,
            self._placeholder_title,
        )

        sub_font = QFont("Segoe UI", 9)
        painter.setFont(sub_font)
        painter.setPen(QColor("#64748b"))
        painter.drawText(
            QRect(40, cy, self.width() - 80, 60),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self._placeholder_subtitle,
        )
