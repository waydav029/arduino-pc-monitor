"""Shared Windows local clock formatting service (runs once for both rows)."""

from __future__ import annotations

from datetime import datetime


def format_clock(
    dt: datetime | None = None,
    is_24h: bool = False,
    show_seconds: bool = True,
    show_ampm: bool = True,
) -> str:
    now = dt or datetime.now()
    hour = now.hour
    period = ""
    if not is_24h:
        period = "PM" if hour >= 12 else "AM"
        hour = hour % 12
        if hour == 0:
            hour = 12

    if show_seconds:
        base = f"{hour:02d}:{now.minute:02d}:{now.second:02d}"
    else:
        base = f"{hour:02d}:{now.minute:02d}"

    if not is_24h and show_ampm:
        return f"{base} {period}"
    return base
