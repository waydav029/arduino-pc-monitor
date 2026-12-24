"""WAYDAV — Smart Arduino LCD Control Center entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from waydav.ui.main_window import MainWindow
from waydav.utils.single_instance import SingleInstanceGuard


def main() -> int:
    start_minimized = "--minimized" in sys.argv
    app = QApplication(sys.argv)
    app.setApplicationName("WAYDAV")
    app.setQuitOnLastWindowClosed(False)

    guard = SingleInstanceGuard(port=47280)
    if not guard.acquire():
        QMessageBox.information(
            None,
            "WAYDAV Already Running",
            "WAYDAV is already running (check your system tray).\n"
            "Only one instance can own the Arduino COM port.",
        )
        return 0

    try:
        win = MainWindow(start_minimized=start_minimized)
        if not start_minimized and not win.cfg.start_minimized:
            win.show()
        return app.exec()
    finally:
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
