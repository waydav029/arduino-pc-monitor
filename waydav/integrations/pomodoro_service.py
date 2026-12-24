"""Interactive Pomodoro timer service (zero polling overhead)."""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class PomodoroSnapshot:
    phase: str = "work"  # "work", "short_break", "long_break"
    running: bool = False
    remaining_sec: int = 25 * 60
    completed_sessions: int = 0

    def short_text(self) -> str:
        mins, secs = divmod(max(0, int(self.remaining_sec)), 60)
        if self.phase == "work":
            label = "Work"
        elif self.phase == "short_break":
            label = "Break"
        else:
            label = "Rest"
        state_mark = "" if self.running else " II"
        return f"{label} {mins:02d}:{secs:02d}{state_mark}"


class PomodoroService:
    def __init__(
        self,
        work_minutes: int = 25,
        short_break_minutes: int = 5,
        long_break_minutes: int = 15,
        sessions_before_long: int = 4,
    ) -> None:
        self._work_sec = max(60, int(work_minutes) * 60)
        self._short_sec = max(60, int(short_break_minutes) * 60)
        self._long_sec = max(60, int(long_break_minutes) * 60)
        self._every_n = max(2, int(sessions_before_long))

        self._phase = "work"
        self._running = False
        self._remaining = self._work_sec
        self._completed = 0
        self._last_tick = time.monotonic()

    def configure(
        self,
        work_minutes: int,
        short_break_minutes: int,
        long_break_minutes: int,
        sessions_before_long: int = 4,
    ) -> None:
        self._work_sec = max(60, int(work_minutes) * 60)
        self._short_sec = max(60, int(short_break_minutes) * 60)
        self._long_sec = max(60, int(long_break_minutes) * 60)
        self._every_n = max(2, int(sessions_before_long))
        if not self._running:
            self._remaining = self._duration_for(self._phase)

    def _duration_for(self, phase: str) -> int:
        if phase == "short_break":
            return self._short_sec
        if phase == "long_break":
            return self._long_sec
        return self._work_sec

    def start(self) -> None:
        if not self._running:
            self._running = True
            self._last_tick = time.monotonic()

    def pause(self) -> None:
        self.tick()
        self._running = False

    def toggle(self) -> None:
        if self._running:
            self.pause()
        else:
            self.start()

    def reset(self) -> None:
        self._running = False
        self._phase = "work"
        self._remaining = self._work_sec
        self._last_tick = time.monotonic()

    def skip_phase(self) -> None:
        self._advance_phase()
        self._last_tick = time.monotonic()

    def _advance_phase(self) -> None:
        if self._phase == "work":
            self._completed += 1
            if self._completed % self._every_n == 0:
                self._phase = "long_break"
            else:
                self._phase = "short_break"
        else:
            self._phase = "work"
        self._remaining = self._duration_for(self._phase)

    def tick(self, now: float | None = None) -> PomodoroSnapshot:
        t = time.monotonic() if now is None else now
        if self._running:
            elapsed = t - self._last_tick
            if elapsed >= 1.0:
                whole = int(elapsed)
                self._last_tick += whole
                self._remaining -= whole
                if self._remaining <= 0:
                    self._advance_phase()
        else:
            self._last_tick = t
        return self.get_snapshot()

    def get_snapshot(self) -> PomodoroSnapshot:
        return PomodoroSnapshot(
            phase=self._phase,
            running=self._running,
            remaining_sec=max(0, int(self._remaining)),
            completed_sessions=self._completed,
        )
