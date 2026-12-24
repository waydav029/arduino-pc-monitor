"""Per-row fallback management (failed status brief display, idle/stop fallbacks)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class RowFallbackState:
    """Tracks transient status overrides (such as brief 'Agent: Failed' before fallback)."""

    transient_text: Optional[str] = None
    transient_until: float = 0.0

    def trigger_transient(self, text: str, duration_seconds: float) -> None:
        self.transient_text = text
        self.transient_until = time.monotonic() + max(1.0, float(duration_seconds))

    def clear_transient(self) -> None:
        self.transient_text = None
        self.transient_until = 0.0

    def active_transient(self, now: float | None = None) -> Optional[str]:
        if self.transient_text is None:
            return None
        t = time.monotonic() if now is None else now
        if t < self.transient_until:
            return self.transient_text
        self.transient_text = None
        self.transient_until = 0.0
        return None
