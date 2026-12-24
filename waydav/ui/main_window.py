"""Main application window coordinating UI, tray icon, services, and Arduino."""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..arduino.connection_manager import ArduinoConnectionManager
from ..config.persistence import (
    export_config,
    get_default_build_status_path,
    import_config,
    load_config,
    save_config,
)
from ..config.settings import AppConfig, RowConfig
from ..display.display_renderer import DisplayRenderer
from ..integrations.build_status_service import BuildStatusService
from ..integrations.git_status_service import GitStatusService
from ..integrations.pomodoro_service import PomodoroService
from ..integrations.system_monitor import SystemMonitorService
from ..utils.icons import app_tray_icon, lucide_icon
from ..utils.startup import set_startup_enabled
from .dashboard import DashboardPage
from .row_configuration import RowConfigurationPage
from .settings import SettingsPage
from .theme import build_stylesheet, get_palette


class MainWindow(QMainWindow):
    _serial_status_sig = Signal(bool, str)
    _serial_sync_sig = Signal(str)
    _serial_pong_sig = Signal(str, str)
    _serial_reconnect_sig = Signal()

    def __init__(self, start_minimized: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("WAYDAV — Smart Arduino LCD Control Center")
        self.resize(1120, 760)
        self.setMinimumSize(940, 640)
        self._quitting = False

        self.cfg: AppConfig = load_config()
        self._active_cfg: AppConfig = AppConfig.from_dict(self.cfg.to_dict())

        # Preserved single-owner Arduino connection & renderer
        self.serial_mgr = ArduinoConnectionManager(
            port=self.cfg.com_port,
            baud_rate=self.cfg.baud_rate,
            auto_connect=self.cfg.auto_connect,
            on_status=lambda ok, msg: self._serial_status_sig.emit(ok, msg),
            on_sync=lambda dt: self._serial_sync_sig.emit(dt.strftime("%I:%M:%S %p") if dt else ""),
            on_pong=lambda p: self._serial_pong_sig.emit(p.firmware_version, p.arduino_time),
            on_reconnected=lambda: self._serial_reconnect_sig.emit(),
        )
        self.renderer = DisplayRenderer(self.serial_mgr)

        # Shared services for the 11 approved features
        self.sys_mon = SystemMonitorService(
            ping_host=self.cfg.system.ping_host,
            ping_port=self.cfg.system.ping_port,
            ping_interval_sec=self.cfg.system.ping_interval_sec,
            sample_interval_sec=self.cfg.system.sample_interval_sec,
        )
        self.git_svc = GitStatusService(
            repo_path=self.cfg.git.repo_path,
            interval_sec=self.cfg.git.poll_interval_sec,
        )
        build_path = self.cfg.build.status_file_path or str(get_default_build_status_path())
        self.build_svc = BuildStatusService(file_path=build_path)
        self.pomo_svc = PomodoroService(
            work_minutes=self.cfg.pomodoro.work_minutes,
            short_break_minutes=self.cfg.pomodoro.short_break_minutes,
            long_break_minutes=self.cfg.pomodoro.long_break_minutes,
            sessions_before_long=self.cfg.pomodoro.sessions_before_long,
        )

        self._last_sync_str = ""
        self._fw_ver = ""
        self._arduino_time = ""
        self._last_build_poll = 0.0

        self._serial_status_sig.connect(self._on_serial_status)
        self._serial_sync_sig.connect(self._on_serial_sync)
        self._serial_pong_sig.connect(self._on_serial_pong)
        self._serial_reconnect_sig.connect(self._on_serial_reconnected)

        self._build_ui()
        self._build_tray()
        self._apply_theme(self.cfg.theme)

        self.config_page.load_rows(self.cfg.row1, self.cfg.row2)
        self.settings_page.load_config(self.cfg)

        self.sys_mon.start()
        self.git_svc.start()
        self.serial_mgr.start()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(500)
        self._poll_timer.timeout.connect(self._tick_state)
        self._poll_timer.start()

        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(90)
        self._scroll_timer.timeout.connect(self._tick_preview_scroll)
        self._scroll_timer.start()

        self._tick_state(force_send=False)

        if start_minimized or self.cfg.start_minimized:
            self.hide()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(14, 18, 14, 16)
        sl.setSpacing(6)

        brand = QLabel("WAYDAV")
        brand.setObjectName("BrandTitle")
        brand_sub = QLabel("ARDUINO LCD CONTROL")
        brand_sub.setObjectName("BrandSub")
        sl.addWidget(brand)
        sl.addWidget(brand_sub)
        sl.addSpacing(18)

        self.nav_dashboard = self._nav_button("Dashboard", "layout-dashboard", 0)
        self.nav_config = self._nav_button("LCD Configuration", "sliders", 1)
        self.nav_settings = self._nav_button("Settings", "settings", 2)
        for b in (self.nav_dashboard, self.nav_config, self.nav_settings):
            sl.addWidget(b)

        sl.addStretch(1)

        self.btn_theme_quick = QPushButton("Light mode")
        self.btn_theme_quick.setObjectName("GhostBtn")
        self.btn_theme_quick.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme_quick.clicked.connect(self._toggle_theme)
        sl.addWidget(self.btn_theme_quick)

        self.lbl_side_status = QLabel("●  Connecting...")
        self.lbl_side_status.setObjectName("Muted")
        self.lbl_side_status.setContentsMargins(8, 4, 8, 2)
        sl.addWidget(self.lbl_side_status)

        h.addWidget(sidebar)

        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage()
        self.config_page = RowConfigurationPage()
        self.settings_page = SettingsPage()
        self.pages.addWidget(self.dashboard_page)
        self.pages.addWidget(self.config_page)
        self.pages.addWidget(self.settings_page)
        h.addWidget(self.pages, 1)

        # Dashboard signals
        self.dashboard_page.sync_clock_requested.connect(self.serial_mgr.send_sync_now)
        self.dashboard_page.reconnect_requested.connect(self.serial_mgr.connect)
        self.dashboard_page.toggle_backlight_requested.connect(self._toggle_backlight)
        self.dashboard_page.open_config_requested.connect(lambda: self._switch_page(1))
        self.dashboard_page.rotate_next_requested.connect(self._on_rotate_next)
        self.dashboard_page.pomo_toggle_requested.connect(self._on_pomo_toggle)
        self.dashboard_page.pomo_reset_requested.connect(self._on_pomo_reset)
        self.dashboard_page.pomo_skip_requested.connect(self._on_pomo_skip)

        # Row config signals
        self.config_page.live_changed.connect(self._on_rows_live_changed)
        self.config_page.apply_requested.connect(self._on_rows_apply)
        self.config_page.save_requested.connect(self._on_rows_save)
        self.config_page.test_row_requested.connect(self._on_test_row)

        # Settings signals
        self.settings_page.settings_saved.connect(self._on_settings_saved)
        self.settings_page.theme_changed.connect(self._apply_theme)
        self.settings_page.build_manual_set.connect(self._on_build_manual)
        self.settings_page.export_requested.connect(self._on_export)
        self.settings_page.import_requested.connect(self._on_import)

        self._switch_page(0)

    def _nav_button(self, text: str, icon_name: str, page_idx: int) -> QPushButton:
        b = QPushButton(f"  {text}")
        b.setObjectName("NavBtn")
        b.setProperty("icon_name", icon_name)
        b.setIconSize(QSize(16, 16))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: self._switch_page(page_idx))
        return b

    def _switch_page(self, idx: int) -> None:
        self.pages.setCurrentIndex(idx)
        for i, b in enumerate((self.nav_dashboard, self.nav_config, self.nav_settings)):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_tray_icon(False), self)
        self.tray.setToolTip("WAYDAV — Arduino LCD Control Center")
        menu = QMenu()
        act_show = QAction("Open WAYDAV", self)
        act_show.triggered.connect(self._restore_from_tray)
        act_sync = QAction("Sync Clock Now", self)
        act_sync.triggered.connect(self.serial_mgr.send_sync_now)
        act_pomo = QAction("Start / Pause Pomodoro", self)
        act_pomo.triggered.connect(self._on_pomo_toggle)
        act_quit = QAction("Quit", self)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_show)
        menu.addAction(act_sync)
        menu.addAction(act_pomo)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self._restore_from_tray()
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )
        self.tray.show()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _apply_theme(self, theme: str) -> None:
        theme = "light" if theme == "light" else "dark"
        self.cfg.theme = theme
        self._active_cfg.theme = theme
        self.setStyleSheet(build_stylesheet(theme))
        p = get_palette(theme)
        for b in (self.nav_dashboard, self.nav_config, self.nav_settings):
            b.setIcon(lucide_icon(b.property("icon_name"), color=p.text_muted, size=16))
        self.btn_theme_quick.setIcon(lucide_icon("sun" if theme == "dark" else "moon", color=p.text_muted, size=15))
        self.btn_theme_quick.setText("  Light mode" if theme == "dark" else "  Dark mode")
        self.dashboard_page.set_theme(theme)
        self.config_page.set_theme(theme)
        save_config(self.cfg)

    def _toggle_theme(self) -> None:
        nxt = "light" if self.cfg.theme == "dark" else "dark"
        self._apply_theme(nxt)
        self.settings_page.load_config(self.cfg)

    def _toggle_backlight(self) -> None:
        new_val = not self._active_cfg.backlight
        self._active_cfg.backlight = new_val
        self.cfg.backlight = new_val
        self.serial_mgr.send_backlight(new_val, force=True)
        save_config(self.cfg)
        self.settings_page.load_config(self.cfg)
        l0, l1 = self.renderer.preview_lines()
        self.dashboard_page.update_preview(l0, l1, new_val)
        self.config_page.update_preview(l0, l1, new_val)

    def _on_serial_status(self, connected: bool, message: str) -> None:
        p = get_palette(self.cfg.theme)
        color = p.accent_ok if connected else p.accent_warn
        self.lbl_side_status.setText(f"{'●' if connected else '○'}  {self.cfg.com_port} · {'Live' if connected else 'Offline'}")
        self.lbl_side_status.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.tray.setIcon(app_tray_icon(connected))
        self.tray.setToolTip(f"WAYDAV — {message}")

    def _on_serial_sync(self, ts: str) -> None:
        self._last_sync_str = ts

    def _on_serial_pong(self, fw: str, atime: str) -> None:
        self._fw_ver = fw
        self._arduino_time = atime

    def _on_serial_reconnected(self) -> None:
        self.serial_mgr.send_backlight(self._active_cfg.backlight, force=True)
        self._tick_state(force_send=True)

    def _on_rows_live_changed(self, r1: RowConfig, r2: RowConfig) -> None:
        self._active_cfg.row1 = r1
        self._active_cfg.row2 = r2
        self._tick_state(force_send=False)

    def _on_rows_apply(self, r1: RowConfig, r2: RowConfig) -> None:
        self._active_cfg.row1 = r1
        self._active_cfg.row2 = r2
        self._tick_state(force_send=True)

    def _on_rows_save(self, r1: RowConfig, r2: RowConfig) -> None:
        self._active_cfg.row1 = r1
        self._active_cfg.row2 = r2
        self.cfg.row1 = r1
        self.cfg.row2 = r2
        save_config(self.cfg)
        self._tick_state(force_send=True)

    def _on_test_row(self, row: int) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.renderer.test_row(row, f"TEST ROW {row + 1} {stamp}"[:16], duration_sec=3.5)
        self._tick_state(force_send=True)

    def _on_rotate_next(self, row: int) -> None:
        self.renderer.step_row_rotation(row, self._active_cfg)
        self._tick_state(force_send=False)

    def _on_pomo_toggle(self) -> None:
        self.pomo_svc.toggle()
        self._tick_state(force_send=False)

    def _on_pomo_reset(self) -> None:
        self.pomo_svc.reset()
        self._tick_state(force_send=False)

    def _on_pomo_skip(self) -> None:
        self.pomo_svc.skip_phase()
        self._tick_state(force_send=False)

    def _on_build_manual(self, state: str) -> None:
        self.build_svc.set_manual(state)
        self._tick_state(force_send=False)

    def _on_settings_saved(self, new_cfg: AppConfig) -> None:
        new_cfg.row1 = self.cfg.row1
        new_cfg.row2 = self.cfg.row2
        self.cfg = new_cfg
        self._active_cfg = AppConfig.from_dict(new_cfg.to_dict())
        save_config(self.cfg)

        try:
            set_startup_enabled(self.cfg.start_with_windows)
        except Exception as exc:
            QMessageBox.warning(self, "Startup", f"Could not update Windows startup entry:\n{exc}")

        self.serial_mgr.configure(self.cfg.com_port, self.cfg.baud_rate, self.cfg.auto_connect)
        self.serial_mgr.send_backlight(self.cfg.backlight, force=True)
        self.sys_mon.configure(
            self.cfg.system.ping_host,
            self.cfg.system.ping_port,
            self.cfg.system.ping_interval_sec,
        )
        self.git_svc.configure(self.cfg.git.repo_path, self.cfg.git.poll_interval_sec)
        self.build_svc.configure(self.cfg.build.status_file_path or str(get_default_build_status_path()))
        self.pomo_svc.configure(
            self.cfg.pomodoro.work_minutes,
            self.cfg.pomodoro.short_break_minutes,
            self.cfg.pomodoro.long_break_minutes,
            self.cfg.pomodoro.sessions_before_long,
        )
        self._apply_theme(self.cfg.theme)
        self._tick_state(force_send=True)

    def _on_export(self, path: str) -> None:
        try:
            export_config(self.cfg, Path(path))
            QMessageBox.information(self, "Export Complete", f"Configuration exported to:\n{path}")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    def _on_import(self, path: str) -> None:
        try:
            imported, msg = import_config(Path(path))
            self.cfg = imported
            self._active_cfg = AppConfig.from_dict(imported.to_dict())
            save_config(self.cfg)
            self.config_page.load_rows(self.cfg.row1, self.cfg.row2)
            self.settings_page.load_config(self.cfg)
            self.serial_mgr.configure(self.cfg.com_port, self.cfg.baud_rate, self.cfg.auto_connect)
            self.sys_mon.configure(
                self.cfg.system.ping_host,
                self.cfg.system.ping_port,
                self.cfg.system.ping_interval_sec,
            )
            self.git_svc.configure(self.cfg.git.repo_path, self.cfg.git.poll_interval_sec)
            self.build_svc.configure(self.cfg.build.status_file_path or str(get_default_build_status_path()))
            self.pomo_svc.configure(
                self.cfg.pomodoro.work_minutes,
                self.cfg.pomodoro.short_break_minutes,
                self.cfg.pomodoro.long_break_minutes,
                self.cfg.pomodoro.sessions_before_long,
            )
            self._apply_theme(self.cfg.theme)
            self._tick_state(force_send=True)
            QMessageBox.information(self, "Import Complete", msg)
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))

    def _tick_state(self, force_send: bool = False) -> None:
        now_m = time.monotonic()
        if force_send or (now_m - self._last_build_poll) >= 2.0:
            self._last_build_poll = now_m
            build_snap = self.build_svc.poll(force=force_send)
        else:
            build_snap = self.build_svc.get_snapshot()

        sys_snap = self.sys_mon.get_snapshot()
        git_snap = self.git_svc.get_snapshot()
        pomo_snap = self.pomo_svc.tick(now_m)

        spec0, spec1 = self.renderer.update(
            cfg=self._active_cfg,
            sys_snap=sys_snap,
            git_snap=git_snap,
            build_snap=build_snap,
            pomo_snap=pomo_snap,
            force_send=force_send,
        )

        l0, l1 = self.renderer.preview_lines()
        self.dashboard_page.update_preview(l0, l1, self._active_cfg.backlight)
        self.config_page.update_preview(l0, l1, self._active_cfg.backlight)

        self.dashboard_page.update_state(
            cfg=self._active_cfg,
            connected=self.serial_mgr.is_connected,
            status_msg=self.serial_mgr.status_message,
            fw_ver=self._fw_ver,
            last_sync_str=self._last_sync_str,
            arduino_time=self._arduino_time,
            spec0=spec0,
            spec1=spec1,
            sys_snap=sys_snap,
            git_snap=git_snap,
            build_snap=build_snap,
            pomo_snap=pomo_snap,
        )

    def _tick_preview_scroll(self) -> None:
        c0, c1 = self.renderer.tick_scroll()
        if c0 or c1:
            l0, l1 = self.renderer.preview_lines()
            self.dashboard_page.update_preview(l0, l1, self._active_cfg.backlight)
            self.config_page.update_preview(l0, l1, self._active_cfg.backlight)

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._quitting and self.cfg.minimize_to_tray and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "WAYDAV",
                "Still running in the system tray. Arduino clock continues independently.",
                QSystemTrayIcon.MessageIcon.Information,
                2200,
            )
            return
        self._shutdown()
        event.accept()

    def _quit_app(self) -> None:
        self._quitting = True
        self._shutdown()
        QApplication.quit()

    def _shutdown(self) -> None:
        self._poll_timer.stop()
        self._scroll_timer.stop()
        self.sys_mon.stop()
        self.git_svc.stop()
        self.serial_mgr.stop()
        if self.tray:
            self.tray.hide()
