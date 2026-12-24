"""Coordinates shared telemetry once and renders both LCD rows independently."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Optional, Tuple

from ..arduino.connection_manager import ArduinoConnectionManager
from ..config.settings import AppConfig
from ..integrations.build_status_service import BuildSnapshot
from ..integrations.git_status_service import GitSnapshot
from ..integrations.pomodoro_service import PomodoroSnapshot
from ..integrations.system_monitor import SystemSnapshot
from .row_manager import RowManager, RowRenderSpec
from .scrolling_engine import DualRowScrollingEngine


class DisplayRenderer:
    """Single pipeline: shared snapshots -> Row 0 & Row 1 managers -> preview + Arduino."""

    def __init__(self, serial_mgr: ArduinoConnectionManager) -> None:
        self._serial = serial_mgr
        self._rows = [RowManager(0), RowManager(1)]
        self._scroller = DualRowScrollingEngine()
        self._last_specs: list[Optional[RowRenderSpec]] = [None, None]
        self._overrides: list[Optional[tuple[str, float]]] = [None, None]

    def test_row(self, row: int, text: str, duration_sec: float = 4.0) -> None:
        self._overrides[row] = (text, time.monotonic() + duration_sec)

    def step_row_rotation(self, row: int, cfg: AppConfig) -> str:
        return self._rows[row].step_rotation(cfg.get_row(row))

    def clear_override(self, row: int) -> None:
        self._overrides[row] = None

    def last_spec(self, row: int) -> Optional[RowRenderSpec]:
        return self._last_specs[row]

    def preview_lines(self) -> Tuple[str, str]:
        return (self._scroller.get_window(0), self._scroller.get_window(1))

    def tick_scroll(self) -> Tuple[bool, bool]:
        return self._scroller.tick()

    def update(
        self,
        cfg: AppConfig,
        sys_snap: SystemSnapshot,
        git_snap: GitSnapshot,
        build_snap: BuildSnapshot,
        pomo_snap: PomodoroSnapshot,
        force_send: bool = False,
    ) -> Tuple[RowRenderSpec, RowRenderSpec]:
        now = datetime.now()
        now_m = time.monotonic()
        specs: list[RowRenderSpec] = []

        for idx in (0, 1):
            row_cfg = cfg.get_row(idx)
            ov_text: Optional[str] = None
            ov = self._overrides[idx]
            if ov is not None:
                if now_m < ov[1]:
                    ov_text = ov[0]
                else:
                    self._overrides[idx] = None

            spec = self._rows[idx].resolve(
                cfg=row_cfg,
                now=now,
                sys_snap=sys_snap,
                git_snap=git_snap,
                build_snap=build_snap,
                pomo_snap=pomo_snap,
                override_text=ov_text,
                now_mono=now_m,
            )
            specs.append(spec)
            self._last_specs[idx] = spec

            self._scroller.update_row(
                idx,
                spec.text,
                speed_ms=spec.scroll_speed_ms,
                gap=spec.scroll_gap,
                align=spec.align,
            )

            frame = spec.to_serial_frame()
            self._serial.send_channel(f"row{idx}", frame, force=force_send)

        return (specs[0], specs[1])
