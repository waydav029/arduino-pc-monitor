"""Per-row independent scrolling engine matching the Arduino firmware math."""

from __future__ import annotations

import time
from dataclasses import dataclass

from ..arduino.protocol import LCD_COLS, sanitize_lcd_text
from ..config.settings import ALIGN_CENTER, ALIGN_RIGHT


def align_text(text: str, align: int = 0, width: int = LCD_COLS) -> str:
    clean = sanitize_lcd_text(text, width)
    if len(clean) >= width:
        return clean[:width]
    pad = width - len(clean)
    if align == ALIGN_CENTER:
        left = pad // 2
        return (" " * left) + clean + (" " * (pad - left))
    if align == ALIGN_RIGHT:
        return (" " * pad) + clean
    return clean + (" " * pad)


@dataclass
class RowScrollState:
    text: str = ""
    speed_ms: int = 350
    gap: int = 3
    align: int = 0
    pos: int = 0
    last_step: float = 0.0

    def configure(self, text: str, speed_ms: int, gap: int, align: int) -> None:
        clean = sanitize_lcd_text(text)
        spd = max(100, min(5000, int(speed_ms)))
        g = max(1, min(10, int(gap)))
        if clean != self.text:
            self.text = clean
            self.pos = 0
            self.last_step = time.monotonic()
        self.speed_ms = spd
        self.gap = g
        self.align = align

    def is_scrolling(self) -> bool:
        return len(self.text) > LCD_COLS

    def advance(self, now: float | None = None) -> bool:
        """Advance scroll position if interval elapsed. Returns True if window changed."""
        if not self.is_scrolling():
            return False
        t = time.monotonic() if now is None else now
        interval = self.speed_ms / 1000.0
        if (t - self.last_step) >= interval:
            self.last_step = t
            cycle = len(self.text) + self.gap
            self.pos = (self.pos + 1) % cycle
            return True
        return False

    def window(self) -> str:
        """Return exact 16-char visible slice."""
        if not self.is_scrolling():
            return align_text(self.text, self.align, LCD_COLS)
        cycle = len(self.text) + self.gap
        chars = []
        for i in range(LCD_COLS):
            idx = (self.pos + i) % cycle
            chars.append(self.text[idx] if idx < len(self.text) else " ")
        return "".join(chars)


class DualRowScrollingEngine:
    """Maintains two completely independent scroll states (Row 0 and Row 1)."""

    def __init__(self) -> None:
        self.rows = [RowScrollState(), RowScrollState()]

    def update_row(self, row: int, text: str, speed_ms: int, gap: int, align: int = 0) -> None:
        self.rows[row].configure(text, speed_ms, gap, align)

    def tick(self, now: float | None = None) -> tuple[bool, bool]:
        t = time.monotonic() if now is None else now
        return (self.rows[0].advance(t), self.rows[1].advance(t))

    def get_window(self, row: int) -> str:
        return self.rows[row].window()
