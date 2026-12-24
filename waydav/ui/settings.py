"""Settings page: hardware, telemetry/ping, git, build status, pomodoro, startup, theme."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..arduino.connection_manager import list_serial_ports
from ..config.persistence import get_config_path, get_default_build_status_path
from ..config.settings import AppConfig
from ..utils.startup import disable_legacy_startup, legacy_startup_exists


class SettingsPage(QWidget):
    settings_saved = Signal(AppConfig)
    theme_changed = Signal(str)
    build_manual_set = Signal(str)
    export_requested = Signal(str)
    import_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cfg = AppConfig()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(24, 20, 24, 24)
        root.setSpacing(16)

        hdr = QHBoxLayout()
        tc = QVBoxLayout()
        tc.setSpacing(2)
        t = QLabel("Settings")
        t.setObjectName("PageTitle")
        sub = QLabel("Hardware connection, telemetry probes, productivity tools, startup, and theme")
        sub.setObjectName("Muted")
        tc.addWidget(t)
        tc.addWidget(sub)
        hdr.addLayout(tc)
        hdr.addStretch(1)
        self.btn_save = QPushButton("Save Settings")
        self.btn_save.setObjectName("PrimaryBtn")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.clicked.connect(self._emit_save)
        hdr.addWidget(self.btn_save)
        root.addLayout(hdr)

        # Legacy startup banner
        self.legacy_banner = QFrame()
        self.legacy_banner.setObjectName("SubCard")
        lb = QHBoxLayout(self.legacy_banner)
        lb.setContentsMargins(14, 10, 14, 10)
        lbl_leg = QLabel("Legacy start_clock.bat startup shortcut detected — disable it so it cannot conflict with WAYDAV on the COM port.")
        lbl_leg.setWordWrap(True)
        btn_disable_leg = QPushButton("Disable Legacy Script")
        btn_disable_leg.clicked.connect(self._disable_legacy)
        lb.addWidget(lbl_leg, 1)
        lb.addWidget(btn_disable_leg)
        self.legacy_banner.setVisible(legacy_startup_exists())
        root.addWidget(self.legacy_banner)

        # 1. Arduino Hardware
        hw = self._card("ARDUINO HARDWARE")
        hl = hw.layout()
        port_row = QHBoxLayout()
        self.cmb_port = QComboBox()
        self.cmb_port.setEditable(True)
        btn_ref_ports = QPushButton("Refresh Ports")
        btn_ref_ports.clicked.connect(self.refresh_ports)
        self.cmb_baud = QComboBox()
        for b in (9600, 19200, 38400, 57600, 115200):
            self.cmb_baud.addItem(f"{b} baud", b)
        port_row.addWidget(QLabel("COM Port:"))
        port_row.addWidget(self.cmb_port, 2)
        port_row.addWidget(btn_ref_ports)
        port_row.addWidget(QLabel("Baud:"))
        port_row.addWidget(self.cmb_baud, 1)
        hl.addLayout(port_row)
        self.chk_auto_conn = QCheckBox("Connect automatically to Arduino")
        self.chk_backlight = QCheckBox("LCD backlight enabled")
        hl.addWidget(self.chk_auto_conn)
        hl.addWidget(self.chk_backlight)
        root.addWidget(hw)

        # 2. Ping & Telemetry
        sysc = self._card("SYSTEM TELEMETRY & PING")
        sl = sysc.layout()
        pr = QHBoxLayout()
        self.txt_ping_host = QLineEdit()
        self.txt_ping_host.setPlaceholderText("1.1.1.1")
        self.spn_ping_port = QSpinBox()
        self.spn_ping_port.setRange(1, 65535)
        self.spn_ping_int = QSpinBox()
        self.spn_ping_int.setRange(1, 60)
        self.spn_ping_int.setSuffix(" s")
        pr.addWidget(QLabel("Ping Host:"))
        pr.addWidget(self.txt_ping_host, 2)
        pr.addWidget(QLabel("Port:"))
        pr.addWidget(self.spn_ping_port)
        pr.addWidget(QLabel("Every:"))
        pr.addWidget(self.spn_ping_int)
        sl.addLayout(pr)
        note_sys = QLabel(
            "CPU/GPU utilization, RAM, network speed, uptime, and active window update via psutil/Win32. "
            "GPU uses nvidia-smi; CPU temperature uses Windows Thermal Zone counters when exposed."
        )
        note_sys.setObjectName("Muted")
        note_sys.setWordWrap(True)
        sl.addWidget(note_sys)
        root.addWidget(sysc)

        # 3. Git Status
        gitc = self._card("GIT STATUS")
        gl = gitc.layout()
        gr = QHBoxLayout()
        self.txt_git_repo = QLineEdit()
        self.txt_git_repo.setPlaceholderText("Select local Git repository folder...")
        btn_browse_git = QPushButton("Browse")
        btn_browse_git.clicked.connect(self._browse_git_repo)
        self.spn_git_int = QSpinBox()
        self.spn_git_int.setRange(2, 120)
        self.spn_git_int.setSuffix(" s")
        gr.addWidget(QLabel("Repo:"))
        gr.addWidget(self.txt_git_repo, 1)
        gr.addWidget(btn_browse_git)
        gr.addWidget(QLabel("Poll:"))
        gr.addWidget(self.spn_git_int)
        gl.addLayout(gr)
        root.addWidget(gitc)

        # 4. Build Status
        bldc = self._card("BUILD STATUS")
        bl = bldc.layout()
        br = QHBoxLayout()
        self.txt_build_file = QLineEdit()
        self.txt_build_file.setPlaceholderText(str(get_default_build_status_path()))
        btn_browse_bld = QPushButton("Browse")
        btn_browse_bld.clicked.connect(self._browse_build_file)
        br.addWidget(QLabel("JSON File:"))
        br.addWidget(self.txt_build_file, 1)
        br.addWidget(btn_browse_bld)
        bl.addLayout(br)
        mr = QHBoxLayout()
        mr.addWidget(QLabel("Quick manual state:"))
        for st_key, st_lbl in (("idle", "Idle"), ("running", "Running"), ("pass", "Pass"), ("fail", "Fail")):
            b = QPushButton(st_lbl)
            b.clicked.connect(lambda _checked=False, k=st_key: self.build_manual_set.emit(k))
            mr.addWidget(b)
        mr.addStretch(1)
        bl.addLayout(mr)
        root.addWidget(bldc)

        # 5. Pomodoro Timer
        pomc = self._card("POMODORO TIMER")
        pol = pomc.layout()
        pmr = QHBoxLayout()
        self.spn_work = QSpinBox(); self.spn_work.setRange(1, 180); self.spn_work.setSuffix(" min")
        self.spn_short = QSpinBox(); self.spn_short.setRange(1, 60); self.spn_short.setSuffix(" min")
        self.spn_long = QSpinBox(); self.spn_long.setRange(1, 90); self.spn_long.setSuffix(" min")
        self.spn_sessions = QSpinBox(); self.spn_sessions.setRange(2, 10)
        pmr.addWidget(QLabel("Work:")); pmr.addWidget(self.spn_work)
        pmr.addWidget(QLabel("Short break:")); pmr.addWidget(self.spn_short)
        pmr.addWidget(QLabel("Long break:")); pmr.addWidget(self.spn_long)
        pmr.addWidget(QLabel("Long every:")); pmr.addWidget(self.spn_sessions)
        pol.addLayout(pmr)
        root.addWidget(pomc)

        # 6. Application & Windows Startup
        ap = self._card("APPLICATION & WINDOWS STARTUP")
        pl = ap.layout()
        tr = QHBoxLayout()
        tr.addWidget(QLabel("Theme:"))
        self.cmb_theme = QComboBox()
        self.cmb_theme.addItem("Dark", "dark")
        self.cmb_theme.addItem("Light", "light")
        self.cmb_theme.currentIndexChanged.connect(lambda: self.theme_changed.emit(self.cmb_theme.currentData()))
        tr.addWidget(self.cmb_theme)
        tr.addStretch(1)
        btn_exp = QPushButton("Export Config")
        btn_imp = QPushButton("Import Config")
        btn_exp.clicked.connect(self._export)
        btn_imp.clicked.connect(self._import)
        tr.addWidget(btn_exp)
        tr.addWidget(btn_imp)
        pl.addLayout(tr)
        self.chk_startup = QCheckBox("Start WAYDAV automatically with Windows")
        self.chk_tray = QCheckBox("Minimize to system tray when closing window")
        self.chk_start_min = QCheckBox("Start minimized to tray")
        pl.addWidget(self.chk_startup)
        pl.addWidget(self.chk_tray)
        pl.addWidget(self.chk_start_min)
        cfg_note = QLabel(f"Config stored outside executable at: {get_config_path()}")
        cfg_note.setObjectName("Muted")
        cfg_note.setWordWrap(True)
        pl.addWidget(cfg_note)
        root.addWidget(ap)

        root.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll)

    def _card(self, title: str) -> QFrame:
        f = QFrame()
        f.setObjectName("Card")
        l = QVBoxLayout(f)
        l.setContentsMargins(18, 14, 18, 16)
        l.setSpacing(10)
        lbl = QLabel(title)
        lbl.setObjectName("CardLabel")
        l.addWidget(lbl)
        return f

    def refresh_ports(self) -> None:
        current = self.cmb_port.currentText().strip()
        self.cmb_port.clear()
        for dev, desc in list_serial_ports():
            self.cmb_port.addItem(dev, dev)
            self.cmb_port.setItemData(self.cmb_port.count() - 1, desc, Qt.ItemDataRole.ToolTipRole)
        if current:
            self.cmb_port.setCurrentText(current)

    def _disable_legacy(self) -> None:
        disable_legacy_startup()
        self.legacy_banner.setVisible(legacy_startup_exists())

    def _browse_git_repo(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Git Repository")
        if folder:
            self.txt_git_repo.setText(folder)

    def _browse_build_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Build Status JSON", "", "JSON (*.json);;All (*.*)")
        if path:
            self.txt_build_file.setText(path)

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export WAYDAV Config", str(Path.home() / "waydav_config.json"), "JSON (*.json)")
        if path:
            self.export_requested.emit(path)

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import WAYDAV Config", "", "JSON (*.json)")
        if path:
            self.import_requested.emit(path)

    def load_config(self, cfg: AppConfig) -> None:
        self._cfg = cfg
        self.refresh_ports()
        self.cmb_port.setCurrentText(cfg.com_port)
        bi = self.cmb_baud.findData(cfg.baud_rate)
        self.cmb_baud.setCurrentIndex(max(0, bi))
        self.chk_auto_conn.setChecked(cfg.auto_connect)
        self.chk_backlight.setChecked(cfg.backlight)

        self.txt_ping_host.setText(cfg.system.ping_host)
        self.spn_ping_port.setValue(cfg.system.ping_port)
        self.spn_ping_int.setValue(cfg.system.ping_interval_sec)

        self.txt_git_repo.setText(cfg.git.repo_path)
        self.spn_git_int.setValue(cfg.git.poll_interval_sec)

        self.txt_build_file.setText(cfg.build.status_file_path)

        self.spn_work.setValue(cfg.pomodoro.work_minutes)
        self.spn_short.setValue(cfg.pomodoro.short_break_minutes)
        self.spn_long.setValue(cfg.pomodoro.long_break_minutes)
        self.spn_sessions.setValue(cfg.pomodoro.sessions_before_long)

        self.cmb_theme.blockSignals(True)
        ti = self.cmb_theme.findData(cfg.theme)
        self.cmb_theme.setCurrentIndex(max(0, ti))
        self.cmb_theme.blockSignals(False)
        self.chk_startup.setChecked(cfg.start_with_windows)
        self.chk_tray.setChecked(cfg.minimize_to_tray)
        self.chk_start_min.setChecked(cfg.start_minimized)
        self.legacy_banner.setVisible(legacy_startup_exists())

    def _emit_save(self) -> None:
        cfg = AppConfig.from_dict(self._cfg.to_dict())
        cfg.com_port = self.cmb_port.currentText().strip() or "COM14"
        cfg.baud_rate = int(self.cmb_baud.currentData() or 9600)
        cfg.auto_connect = self.chk_auto_conn.isChecked()
        cfg.backlight = self.chk_backlight.isChecked()

        cfg.system.ping_host = self.txt_ping_host.text().strip() or "1.1.1.1"
        cfg.system.ping_port = self.spn_ping_port.value()
        cfg.system.ping_interval_sec = self.spn_ping_int.value()

        cfg.git.repo_path = self.txt_git_repo.text().strip()
        cfg.git.poll_interval_sec = self.spn_git_int.value()

        cfg.build.status_file_path = self.txt_build_file.text().strip()

        cfg.pomodoro.work_minutes = self.spn_work.value()
        cfg.pomodoro.short_break_minutes = self.spn_short.value()
        cfg.pomodoro.long_break_minutes = self.spn_long.value()
        cfg.pomodoro.sessions_before_long = self.spn_sessions.value()

        cfg.theme = self.cmb_theme.currentData()
        cfg.start_with_windows = self.chk_startup.isChecked()
        cfg.minimize_to_tray = self.chk_tray.isChecked()
        cfg.start_minimized = self.chk_start_min.isChecked()

        self._cfg = cfg
        self.settings_saved.emit(cfg)
