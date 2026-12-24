"""Dashboard overview page (preserved design, 11 approved features)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..config.settings import ACTION_LABELS, AppConfig
from ..display.row_manager import RowRenderSpec
from ..integrations.build_status_service import BuildSnapshot
from ..integrations.git_status_service import GitSnapshot
from ..integrations.pomodoro_service import PomodoroSnapshot
from ..integrations.system_monitor import SystemSnapshot, format_bytes_rate, format_uptime
from .lcd_preview import LcdPreviewWidget
from .theme import get_palette


class _StatCard(QFrame):
    def __init__(self, label: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(5)
        self.lbl_title = QLabel(label.upper())
        self.lbl_title.setObjectName("CardLabel")
        self.lbl_value = QLabel("—")
        self.lbl_value.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setObjectName("Muted")
        self.lbl_sub.setWordWrap(True)
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_value)
        lay.addWidget(self.lbl_sub)
        lay.addStretch(1)

    def set_data(self, value: str, sub: str = "", value_style: str = "") -> None:
        self.lbl_value.setText(value)
        self.lbl_sub.setText(sub)
        if value_style:
            self.lbl_value.setStyleSheet(value_style)
        else:
            self.lbl_value.setStyleSheet("font-size: 15px; font-weight: 600;")


class DashboardPage(QWidget):
    sync_clock_requested = Signal()
    reconnect_requested = Signal()
    toggle_backlight_requested = Signal()
    open_config_requested = Signal()
    rotate_next_requested = Signal(int)
    pomo_toggle_requested = Signal()
    pomo_reset_requested = Signal()
    pomo_skip_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(24, 20, 24, 24)
        root.setSpacing(16)

        # Header row
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t = QLabel("Dashboard")
        t.setObjectName("PageTitle")
        sub = QLabel("Live Arduino 16×2 LCD overview, system telemetry, and productivity tools")
        sub.setObjectName("Muted")
        title_col.addWidget(t)
        title_col.addWidget(sub)
        hdr.addLayout(title_col)
        hdr.addStretch(1)

        self.btn_backlight = QPushButton("Backlight: On")
        self.btn_backlight.clicked.connect(self.toggle_backlight_requested.emit)
        self.btn_sync = QPushButton("Sync Clock")
        self.btn_sync.clicked.connect(self.sync_clock_requested.emit)
        self.btn_reconnect = QPushButton("Reconnect")
        self.btn_reconnect.clicked.connect(self.reconnect_requested.emit)
        self.btn_configure = QPushButton("Configure Rows")
        self.btn_configure.setObjectName("PrimaryBtn")
        self.btn_configure.clicked.connect(self.open_config_requested.emit)
        for b in (self.btn_backlight, self.btn_sync, self.btn_reconnect, self.btn_configure):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            hdr.addWidget(b)
        root.addLayout(hdr)

        # Live LCD Card
        lcd_card = QFrame()
        lcd_card.setObjectName("Card")
        lcd_lay = QVBoxLayout(lcd_card)
        lcd_lay.setContentsMargins(18, 16, 18, 16)
        lcd_lay.setSpacing(12)

        lcd_hdr = QHBoxLayout()
        lt = QLabel("LIVE 16×2 LCD PREVIEW")
        lt.setObjectName("CardLabel")
        self.lbl_conn_badge = QLabel("Disconnected")
        self.lbl_conn_badge.setObjectName("Badge")
        lcd_hdr.addWidget(lt)
        lcd_hdr.addStretch(1)
        lcd_hdr.addWidget(self.lbl_conn_badge)
        lcd_lay.addLayout(lcd_hdr)

        self.lcd_preview = LcdPreviewWidget(rows=2, compact=False)
        lcd_lay.addWidget(self.lcd_preview)

        row_meta = QHBoxLayout()
        self.lbl_row0_meta = QLabel("Row 1: —")
        self.lbl_row0_meta.setObjectName("Muted")
        self.btn_next_r0 = QPushButton("Next R1")
        self.btn_next_r0.setObjectName("GhostBtn")
        self.btn_next_r0.clicked.connect(lambda: self.rotate_next_requested.emit(0))
        self.lbl_row1_meta = QLabel("Row 2: —")
        self.lbl_row1_meta.setObjectName("Muted")
        self.btn_next_r1 = QPushButton("Next R2")
        self.btn_next_r1.setObjectName("GhostBtn")
        self.btn_next_r1.clicked.connect(lambda: self.rotate_next_requested.emit(1))
        row_meta.addWidget(self.lbl_row0_meta)
        row_meta.addWidget(self.btn_next_r0)
        row_meta.addStretch(1)
        row_meta.addWidget(self.lbl_row1_meta)
        row_meta.addWidget(self.btn_next_r1)
        lcd_lay.addLayout(row_meta)
        root.addWidget(lcd_card)

        # Status grid
        grid = QGridLayout()
        grid.setSpacing(12)

        self.card_conn = _StatCard("Arduino Connection")
        self.card_clock = _StatCard("Clock Sync & Uptime")
        self.card_temp = _StatCard("CPU / GPU Temperature")
        self.card_util = _StatCard("CPU / GPU Utilization")
        self.card_ram = _StatCard("RAM Usage")
        self.card_net = _StatCard("Network & Ping")
        self.card_app = _StatCard("Active Application")
        self.card_git = _StatCard("Git Status")
        self.card_build = _StatCard("Build Status")

        grid.addWidget(self.card_conn, 0, 0)
        grid.addWidget(self.card_clock, 0, 1)
        grid.addWidget(self.card_app, 0, 2)
        grid.addWidget(self.card_temp, 1, 0)
        grid.addWidget(self.card_util, 1, 1)
        grid.addWidget(self.card_ram, 1, 2)
        grid.addWidget(self.card_net, 2, 0)
        grid.addWidget(self.card_git, 2, 1)
        grid.addWidget(self.card_build, 2, 2)
        root.addLayout(grid)

        # Interactive Pomodoro card
        pomo_card = QFrame()
        pomo_card.setObjectName("Card")
        pl = QHBoxLayout(pomo_card)
        pl.setContentsMargins(18, 14, 18, 14)
        pl.setSpacing(14)
        ptc = QVBoxLayout()
        ptc.setSpacing(3)
        pt_lbl = QLabel("POMODORO TIMER")
        pt_lbl.setObjectName("CardLabel")
        self.lbl_pomo_value = QLabel("Work 25:00 II")
        self.lbl_pomo_value.setStyleSheet(
            "font-family: 'Cascadia Mono','Consolas',monospace; font-size: 18px; font-weight: 600;"
        )
        self.lbl_pomo_sub = QLabel("0 sessions completed")
        self.lbl_pomo_sub.setObjectName("Muted")
        ptc.addWidget(pt_lbl)
        ptc.addWidget(self.lbl_pomo_value)
        ptc.addWidget(self.lbl_pomo_sub)
        pl.addLayout(ptc)
        pl.addStretch(1)

        self.btn_pomo_toggle = QPushButton("Start")
        self.btn_pomo_toggle.setObjectName("PrimaryBtn")
        self.btn_pomo_toggle.clicked.connect(self.pomo_toggle_requested.emit)
        self.btn_pomo_skip = QPushButton("Skip Phase")
        self.btn_pomo_skip.clicked.connect(self.pomo_skip_requested.emit)
        self.btn_pomo_reset = QPushButton("Reset")
        self.btn_pomo_reset.clicked.connect(self.pomo_reset_requested.emit)
        for b in (self.btn_pomo_toggle, self.btn_pomo_skip, self.btn_pomo_reset):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            pl.addWidget(b)
        root.addWidget(pomo_card)

        root.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.lcd_preview.set_theme(theme)

    def update_preview(self, line0: str, line1: str, backlight: bool) -> None:
        self.lcd_preview.set_lines(line0, line1)
        self.lcd_preview.set_backlight(backlight)
        self.btn_backlight.setText("Backlight: On" if backlight else "Backlight: Off")

    def update_state(
        self,
        cfg: AppConfig,
        connected: bool,
        status_msg: str,
        fw_ver: str,
        last_sync_str: str,
        arduino_time: str,
        spec0: RowRenderSpec,
        spec1: RowRenderSpec,
        sys_snap: SystemSnapshot,
        git_snap: GitSnapshot,
        build_snap: BuildSnapshot,
        pomo_snap: PomodoroSnapshot,
    ) -> None:
        p = get_palette(self._theme)
        dot_color = p.accent_ok if connected else p.accent_warn
        self.lbl_conn_badge.setText(f"{'●  Connected' if connected else '○  Offline'}  ·  {cfg.com_port}")
        self.lbl_conn_badge.setStyleSheet(
            f"background-color: {p.card_alt}; border: 1px solid {p.border}; "
            f"border-radius: 999px; padding: 3px 10px; font-size: 11px; "
            f"font-weight: 500; color: {dot_color};"
        )

        self.card_conn.set_data(
            "Connected" if connected else "Disconnected",
            f"{cfg.com_port} · {cfg.baud_rate} baud" + (f" · FW v{fw_ver}" if fw_ver else f" · {status_msg}"),
            f"font-size: 15px; font-weight: 600; color: {dot_color};",
        )

        self.card_clock.set_data(
            last_sync_str or "Not synced yet",
            f"Up: {format_uptime(sys_snap.uptime_sec)}" + (f" · Arduino {arduino_time}" if arduino_time else ""),
        )

        r0_label = ACTION_LABELS.get(spec0.active_action, spec0.active_action)
        r1_label = ACTION_LABELS.get(spec1.active_action, spec1.active_action)
        r0_tag = " (Auto-rotate)" if cfg.row1.rotate_enabled else ""
        r1_tag = " (Auto-rotate)" if cfg.row2.rotate_enabled else ""
        self.lbl_row0_meta.setText(f"Row 1  ·  {r0_label}{r0_tag}")
        self.lbl_row1_meta.setText(f"Row 2  ·  {r1_label}{r1_tag}")
        self.btn_next_r0.setVisible(cfg.row1.rotate_enabled and len(cfg.row1.rotate_actions) > 1)
        self.btn_next_r1.setVisible(cfg.row2.rotate_enabled and len(cfg.row2.rotate_actions) > 1)

        ct = f"{sys_snap.cpu_temp_c:.0f}°C" if sys_snap.cpu_temp_c is not None else "—"
        gt = f"{sys_snap.gpu_temp_c:.0f}°C" if sys_snap.gpu_temp_c is not None else "—"
        self.card_temp.set_data(
            f"CPU {ct}  ·  GPU {gt}",
            sys_snap.gpu_name or "Thermal sensors",
            "font-family: 'Cascadia Mono','Consolas',monospace; font-size: 14px; font-weight: 600;",
        )

        gu = f"{sys_snap.gpu_util_pct:.0f}%" if sys_snap.gpu_util_pct is not None else "—"
        self.card_util.set_data(
            f"CPU {sys_snap.cpu_util_pct:.0f}%  ·  GPU {gu}",
            "Real-time load",
            "font-family: 'Cascadia Mono','Consolas',monospace; font-size: 14px; font-weight: 600;",
        )

        self.card_ram.set_data(
            f"{sys_snap.ram_pct:.0f}%",
            f"{sys_snap.ram_used_gb:.1f} / {sys_snap.ram_total_gb:.1f} GB used",
            "font-family: 'Cascadia Mono','Consolas',monospace; font-size: 14px; font-weight: 600;",
        )

        ping_str = f"{sys_snap.ping_ms} ms" if sys_snap.ping_ms is not None else (sys_snap.ping_error or "—")
        self.card_net.set_data(
            f"↓ {format_bytes_rate(sys_snap.down_bps)}/s  ↑ {format_bytes_rate(sys_snap.up_bps)}/s",
            f"Ping ({cfg.system.ping_host}): {ping_str}",
            "font-family: 'Cascadia Mono','Consolas',monospace; font-size: 13px; font-weight: 600;",
        )

        self.card_app.set_data(
            sys_snap.active_app or "—",
            (sys_snap.active_title[:60] if sys_snap.active_title else "Foreground window"),
        )

        if git_snap.available:
            g_col = p.accent_ok if git_snap.is_clean else p.accent_warn
            self.card_git.set_data(
                git_snap.short_text(),
                git_snap.repo_path,
                f"font-family: 'Cascadia Mono','Consolas',monospace; font-size: 14px; font-weight: 600; color: {g_col};",
            )
        else:
            self.card_git.set_data("Not configured", git_snap.error or "Set repo path in Settings")

        b_col = {
            "pass": p.accent_ok,
            "fail": p.accent_err,
            "running": p.accent_warn,
        }.get(build_snap.status, p.text)
        self.card_build.set_data(
            build_snap.short_text(""),
            build_snap.detail or "Configure JSON file in Settings",
            f"font-family: 'Cascadia Mono','Consolas',monospace; font-size: 14px; font-weight: 600; color: {b_col};",
        )

        self.lbl_pomo_value.setText(pomo_snap.short_text())
        self.btn_pomo_toggle.setText("Pause" if pomo_snap.running else "Start")
        phase_name = pomo_snap.phase.replace("_", " ").title()
        self.lbl_pomo_sub.setText(f"{phase_name} · {pomo_snap.completed_sessions} session(s) completed")
