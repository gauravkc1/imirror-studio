"""Colored pill status indicator badge."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel


_PALETTES = {
    "idle": ("#1e293b", "#94a3b8", "#334155"),
    "listening": ("#0c2a42", "#38bdf8", "#0369a1"),
    "connected": ("#063126", "#34d399", "#059669"),
    "warn": ("#332409", "#fbbf24", "#b45309"),
    "error": ("#3b121f", "#fda4af", "#be123c"),
}


class StatusBadge(QLabel):
    def __init__(self, text: str = "Stopped", state: str = "idle") -> None:
        super().__init__(text)
        self.set_state(text, state)

    def set_state(self, text: str, state: str = "idle") -> None:
        bg, fg, border = _PALETTES.get(state, _PALETTES["idle"])
        self.setText(f"●  {text}")
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {border};"
            "border-radius: 11px; padding: 3px 12px; font-size: 8.5pt; font-weight: 600;"
        )
