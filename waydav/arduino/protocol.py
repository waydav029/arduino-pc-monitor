"""WAYDAV framed serial protocol with XOR checksum verification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

MAX_TEXT_LEN = 128
LCD_COLS = 16


def sanitize_lcd_text(text: str, max_len: int = MAX_TEXT_LEN) -> str:
    """Keep printable ASCII compatible with HD44780 16x2 LCDs."""
    cleaned = []
    for ch in text:
        code = ord(ch)
        if 32 <= code <= 126:
            cleaned.append(ch)
        elif ch in ("\r", "\n", "\t"):
            cleaned.append(" ")
        else:
            # Transliterate a few common typographic symbols nicely
            repl = {
                "\u2014": "-",
                "\u2013": "-",
                "\u2018": "'",
                "\u2019": "'",
                "\u201c": '"',
                "\u201d": '"',
                "\u2026": "...",
                "\u00b7": ".",
                "\u2022": "*",
                "\u00d7": "x",
            }.get(ch)
            if repl:
                cleaned.append(repl)
            else:
                cleaned.append("?")
    return "".join(cleaned)[:max_len]


def compute_xor_checksum(payload: str) -> int:
    cs = 0
    for b in payload.encode("ascii", errors="replace"):
        cs ^= b
    return cs


def frame_command(payload: str) -> bytes:
    """Wrap command payload as '<payload>*<XX>\\n'."""
    cs = compute_xor_checksum(payload)
    return f"{payload}*{cs:02X}\n".encode("ascii", errors="replace")


def parse_frame(line: str) -> Optional[str]:
    """Verify and unwrap '<payload>*<XX>' received from Arduino."""
    line = line.strip()
    if not line:
        return None
    if len(line) >= 3 and line[-3] == "*":
        hex_part = line[-2:]
        try:
            expected = int(hex_part, 16)
        except ValueError:
            return None
        payload = line[:-3]
        if compute_xor_checksum(payload) != expected:
            return None
        return payload
    return line


def cmd_ping() -> bytes:
    return frame_command("PING")


def cmd_sync(dt: Optional[datetime] = None) -> bytes:
    now = dt or datetime.now()
    return frame_command(f"SYNC|{now.hour}|{now.minute}|{now.second}")


def cmd_row_text(row: int, text: str, align: int = 0) -> bytes:
    if row not in (0, 1):
        raise ValueError("Row must be 0 or 1")
    clean = sanitize_lcd_text(text, MAX_TEXT_LEN)
    a = max(0, min(2, int(align)))
    return frame_command(f"TXT|{row}|{a}|{clean}")


def cmd_row_scroll(row: int, text: str, speed_ms: int = 350, gap: int = 3) -> bytes:
    if row not in (0, 1):
        raise ValueError("Row must be 0 or 1")
    clean = sanitize_lcd_text(text, MAX_TEXT_LEN)
    spd = max(100, min(5000, int(speed_ms)))
    g = max(1, min(10, int(gap)))
    return frame_command(f"SCR|{row}|{spd}|{g}|{clean}")


def cmd_row_clock(
    row: int,
    is_24h: bool = False,
    show_seconds: bool = True,
    show_ampm: bool = True,
    align: int = 0,
) -> bytes:
    if row not in (0, 1):
        raise ValueError("Row must be 0 or 1")
    a = max(0, min(2, int(align)))
    return frame_command(
        f"CLK|{row}|{1 if is_24h else 0}|{1 if show_seconds else 0}|{1 if show_ampm else 0}|{a}"
    )


def cmd_row_off(row: int) -> bytes:
    if row not in (0, 1):
        raise ValueError("Row must be 0 or 1")
    return frame_command(f"OFF|{row}")


def cmd_backlight(on: bool) -> bytes:
    return frame_command(f"BL|{1 if on else 0}")


@dataclass
class PongInfo:
    firmware_version: str
    row0_mode: int
    row1_mode: int
    arduino_time: str
    synced: bool


def parse_pong(payload: str) -> Optional[PongInfo]:
    parts = payload.split("|")
    if len(parts) >= 6 and parts[0] == "PONG":
        try:
            return PongInfo(
                firmware_version=parts[1],
                row0_mode=int(parts[2]),
                row1_mode=int(parts[3]),
                arduino_time=parts[4],
                synced=(parts[5] == "1"),
            )
        except ValueError:
            return None
    return None
