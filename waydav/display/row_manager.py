"""Independent per-row display resolver with per-row automatic rotation."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from ..arduino.protocol import (
    LCD_COLS,
    cmd_row_clock,
    cmd_row_off,
    cmd_row_scroll,
    cmd_row_text,
    sanitize_lcd_text,
)
from ..config.settings import (
    ACTION_ACTIVE_APP,
    ACTION_BUILD,
    ACTION_CLOCK,
    ACTION_CUSTOM_TEXT,
    ACTION_GIT,
    ACTION_NET_SPEED,
    ACTION_PING,
    ACTION_POMODORO,
    ACTION_RAM,
    ACTION_TEMP,
    ACTION_UPTIME,
    ACTION_UTIL,
    RowConfig,
)
from ..integrations.build_status_service import BuildSnapshot
from ..integrations.clock_service import format_clock
from ..integrations.git_status_service import GitSnapshot
from ..integrations.pomodoro_service import PomodoroSnapshot
from ..integrations.system_monitor import SystemSnapshot, format_bytes_rate, format_uptime


@dataclass
class RowRenderSpec:
    """Resolved instruction for a single LCD row (both preview & Arduino)."""

    row: int
    mode: str  # "off", "clock", "text", "scroll"
    text: str
    active_action: str = ""
    align: int = 0
    scroll_speed_ms: int = 350
    scroll_gap: int = 3
    clock_24h: bool = False
    clock_show_seconds: bool = True
    clock_show_ampm: bool = True
    source_note: str = ""

    def to_serial_frame(self) -> bytes:
        if self.mode == "off":
            return cmd_row_off(self.row)
        if self.mode == "clock":
            return cmd_row_clock(
                self.row,
                is_24h=self.clock_24h,
                show_seconds=self.clock_show_seconds,
                show_ampm=self.clock_show_ampm,
                align=self.align,
            )
        if self.mode == "scroll" and len(self.text) > LCD_COLS:
            return cmd_row_scroll(
                self.row,
                self.text,
                speed_ms=self.scroll_speed_ms,
                gap=self.scroll_gap,
            )
        return cmd_row_text(self.row, self.text, align=self.align)


class RowManager:
    """Resolves a single LCD row completely independently, with auto-rotation."""

    def __init__(self, row_index: int) -> None:
        self.row_index = row_index
        self._rot_index = 0
        self._rot_last_ts = time.monotonic()
        self._last_rot_sig: Optional[tuple] = None

    def _active_action(self, cfg: RowConfig, now_mono: float) -> str:
        if not cfg.rotate_enabled or not cfg.rotate_actions:
            return cfg.action
        sig = tuple(cfg.rotate_actions)
        if sig != self._last_rot_sig:
            self._last_rot_sig = sig
            self._rot_index = 0
            self._rot_last_ts = now_mono
        if len(cfg.rotate_actions) == 1:
            return cfg.rotate_actions[0]
        if (now_mono - self._rot_last_ts) >= max(2, int(cfg.rotate_interval_sec)):
            self._rot_last_ts = now_mono
            self._rot_index = (self._rot_index + 1) % len(cfg.rotate_actions)
        return cfg.rotate_actions[self._rot_index % len(cfg.rotate_actions)]

    def step_rotation(self, cfg: RowConfig) -> str:
        """Manually advance to next item in this row's rotation list."""
        if not cfg.rotate_actions:
            return cfg.action
        self._rot_index = (self._rot_index + 1) % len(cfg.rotate_actions)
        self._rot_last_ts = time.monotonic()
        return cfg.rotate_actions[self._rot_index]

    def _text_spec(self, cfg: RowConfig, action: str, raw_text: str, note: str) -> RowRenderSpec:
        clean = sanitize_lcd_text(raw_text)
        mode = "scroll" if len(clean) > LCD_COLS else "text"
        return RowRenderSpec(
            row=self.row_index,
            mode=mode,
            text=clean,
            active_action=action,
            align=cfg.align,
            scroll_speed_ms=cfg.scroll_speed_ms,
            scroll_gap=cfg.scroll_gap,
            source_note=note,
        )

    def resolve(
        self,
        cfg: RowConfig,
        now: datetime,
        sys_snap: SystemSnapshot,
        git_snap: GitSnapshot,
        build_snap: BuildSnapshot,
        pomo_snap: PomodoroSnapshot,
        override_text: Optional[str] = None,
        now_mono: Optional[float] = None,
    ) -> RowRenderSpec:
        if override_text is not None:
            return self._text_spec(cfg, "test", override_text, "test")

        if not cfg.enabled:
            return RowRenderSpec(row=self.row_index, mode="off", text="", active_action="off", source_note="disabled")

        t_mono = time.monotonic() if now_mono is None else now_mono
        action = self._active_action(cfg, t_mono)
        note = f"rot:{action}" if cfg.rotate_enabled else action

        if action == ACTION_CUSTOM_TEXT:
            return self._text_spec(cfg, action, cfg.custom_text, note)

        if action == ACTION_CLOCK:
            formatted = format_clock(
                now,
                is_24h=cfg.clock_24h,
                show_seconds=cfg.clock_show_seconds,
                show_ampm=cfg.clock_show_ampm,
            )
            return RowRenderSpec(
                row=self.row_index,
                mode="clock",
                text=formatted,
                active_action=action,
                align=cfg.align,
                clock_24h=cfg.clock_24h,
                clock_show_seconds=cfg.clock_show_seconds,
                clock_show_ampm=cfg.clock_show_ampm,
                source_note=note,
            )

        if action == ACTION_TEMP:
            ct = f"{int(round(sys_snap.cpu_temp_c))}C" if sys_snap.cpu_temp_c is not None else "--"
            gt = f"{int(round(sys_snap.gpu_temp_c))}C" if sys_snap.gpu_temp_c is not None else "--"
            if ct == "--" and gt == "--":
                return self._text_spec(cfg, action, cfg.fallback_text or "TEMP N/A", note)
            return self._text_spec(cfg, action, f"CPU:{ct} GPU:{gt}", note)

        if action == ACTION_UTIL:
            cu = f"{int(round(sys_snap.cpu_util_pct))}%"
            gu = f"{int(round(sys_snap.gpu_util_pct))}%" if sys_snap.gpu_util_pct is not None else "--"
            return self._text_spec(cfg, action, f"CPU:{cu} GPU:{gu}", note)

        if action == ACTION_RAM:
            pct = int(round(sys_snap.ram_pct))
            if cfg.ram_show_gb and sys_snap.ram_total_gb > 0:
                text = f"RAM {pct}% {sys_snap.ram_used_gb:.1f}/{sys_snap.ram_total_gb:.0f}G"
            else:
                text = f"RAM: {pct}%"
            return self._text_spec(cfg, action, text, note)

        if action == ACTION_NET_SPEED:
            down = format_bytes_rate(sys_snap.down_bps)
            up = format_bytes_rate(sys_snap.up_bps)
            return self._text_spec(cfg, action, f"D:{down} U:{up}", note)

        if action == ACTION_PING:
            if sys_snap.ping_ms is not None:
                return self._text_spec(cfg, action, f"Ping: {sys_snap.ping_ms}ms", note)
            err = sys_snap.ping_error or cfg.fallback_text or "No ping"
            return self._text_spec(cfg, action, f"Ping: {err}", note)

        if action == ACTION_ACTIVE_APP:
            app = (sys_snap.active_app or "").strip()
            title = (sys_snap.active_title or "").strip()
            if not app and not title:
                return self._text_spec(cfg, action, cfg.fallback_text or "No Active App", note)
            if cfg.active_app_include_title and title:
                text = f"{app}: {title}" if app else title
            else:
                text = f"App: {app or title}"
            return self._text_spec(cfg, action, text, note)

        if action == ACTION_GIT:
            if not git_snap.available:
                return self._text_spec(cfg, action, git_snap.error or cfg.fallback_text or "No Git Repo", note)
            return self._text_spec(cfg, action, f"Git:{git_snap.short_text()}", note)

        if action == ACTION_BUILD:
            return self._text_spec(cfg, action, build_snap.short_text(cfg.build_prefix or "Build: "), note)

        if action == ACTION_POMODORO:
            return self._text_spec(cfg, action, pomo_snap.short_text(), note)

        if action == ACTION_UPTIME:
            return self._text_spec(cfg, action, f"Up: {format_uptime(sys_snap.uptime_sec)}", note)

        return self._text_spec(cfg, action, cfg.fallback_text, "fallback")
