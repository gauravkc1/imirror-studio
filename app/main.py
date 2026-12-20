"""Bootstrap entry point for iMirror Studio."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app import __app_name__
from app.application import IMirrorApplication


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    controller = IMirrorApplication(app)
    controller.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
