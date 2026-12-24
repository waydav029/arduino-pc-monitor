"""Realistic 16x2 (and single-row 16x1) HD44780 I2C LCD preview widget."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget


class LcdPreviewWidget(QWidget):
    """QPainter-rendered 16x2 (or 16x1) backlit I2C LCD preview."""

    def __init__(self, rows: int = 2, compact: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._rows = 1 if rows == 1 else 2
        self._compact = compact
        self._lines = [" " * 16 for _ in range(self._rows)]
        self._backlight = True
        self._theme = "dark"
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if self._rows == 1:
            self.setFixedHeight(58 if compact else 68)
        else:
            self.setFixedHeight(104 if compact else 128)

    def set_lines(self, row0: str, row1: str = "") -> None:
        l0 = (row0 or "")[:16].ljust(16)
        if self._rows == 1:
            new_lines = [l0]
        else:
            new_lines = [l0, (row1 or "")[:16].ljust(16)]
        if new_lines != self._lines:
            self._lines = new_lines
            self.update()

    def set_backlight(self, on: bool) -> None:
        if self._backlight != on:
            self._backlight = on
            self.update()

    def set_theme(self, theme: str) -> None:
        if self._theme != theme:
            self._theme = theme
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        w = float(self.width())
        h = float(self.height())

        # Outer dark bezel frame
        bezel_rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        bezel_fill = QColor("#111315") if self._theme == "dark" else QColor("#1b1f22")
        bezel_border = QColor("#2c3036") if self._theme == "dark" else QColor("#363b42")
        p.setBrush(bezel_fill)
        p.setPen(QPen(bezel_border, 1.2))
        p.drawRoundedRect(bezel_rect, 10.0, 10.0)

        # Inner backlit glass screen
        pad_x = 12.0 if self._compact else 16.0
        pad_y = 10.0 if self._compact else 14.0
        scr = QRectF(pad_x, pad_y, w - pad_x * 2.0, h - pad_y * 2.0)

        grad = QLinearGradient(scr.topLeft(), scr.bottomLeft())
        if self._backlight:
            grad.setColorAt(0.0, QColor("#2b4d37"))
            grad.setColorAt(0.5, QColor("#254330"))
            grad.setColorAt(1.0, QColor("#1f3a29"))
        else:
            grad.setColorAt(0.0, QColor("#1b211d"))
            grad.setColorAt(1.0, QColor("#151a17"))

        p.setBrush(grad)
        p.setPen(QPen(QColor("#0a0c0b"), 1.5))
        p.drawRoundedRect(scr, 5.0, 5.0)

        # Calculate 16-column grid
        inner_pad_x = 10.0
        inner_pad_y = 8.0
        grid_w = scr.width() - inner_pad_x * 2.0
        grid_h = scr.height() - inner_pad_y * 2.0
        gap_x = 2.0
        gap_y = 6.0 if self._rows == 2 else 0.0
        cell_w = (grid_w - gap_x * 15.0) / 16.0
        cell_h = (grid_h - gap_y * (self._rows - 1)) / self._rows

        # Pick crisp monospace font scaled to cell size
        px = max(12, min(int(cell_h * 0.72), int(cell_w * 1.15)))
        font = QFont("Cascadia Mono")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFamilies(["Cascadia Mono", "Consolas", "Courier New"])
        font.setPixelSize(px)
        font.setBold(True)
        p.setFont(font)

        cell_bg = QColor(0, 0, 0, 28) if self._backlight else QColor(0, 0, 0, 42)
        fg_color = QColor("#c6ffd5") if self._backlight else QColor("#4d6354")

        for r in range(self._rows):
            y = scr.top() + inner_pad_y + r * (cell_h + gap_y)
            line = self._lines[r]
            for c in range(16):
                x = scr.left() + inner_pad_x + c * (cell_w + gap_x)
                rect = QRectF(x, y, cell_w, cell_h)
                p.setBrush(cell_bg)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(rect, 2.0, 2.0)

                ch = line[c] if c < len(line) else " "
                if ch != " ":
                    p.setPen(fg_color)
                    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, ch)

        p.end()
