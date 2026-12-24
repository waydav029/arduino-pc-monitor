"""Dedicated 'LCD Display Configuration' page (independent rows + auto-rotation)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config.settings import (
    ACTION_ACTIVE_APP,
    ACTION_BUILD,
    ACTION_CLOCK,
    ACTION_CUSTOM_TEXT,
    ACTION_LABELS,
    ACTION_RAM,
    ALIGN_CENTER,
    ALIGN_LEFT,
    ALIGN_RIGHT,
    ALL_ACTIONS,
    RowConfig,
    default_row1,
    default_row2,
)
from .lcd_preview import LcdPreviewWidget


class RowConfigCard(QFrame):
    """Completely independent configuration + auto-rotation card for one LCD row."""

    changed = Signal()
    test_requested = Signal(int)

    def __init__(self, row_index: int, parent=None) -> None:
        super().__init__(parent)
        self.row_index = row_index
        self._loading = False
        self.setObjectName("Card")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        title = QLabel(f"Row {row_index + 1} Configuration")
        title.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.chk_enabled = QCheckBox("Enabled")
        self.chk_enabled.setChecked(True)
        self.btn_test = QPushButton(f"Test Row {row_index + 1}")
        self.btn_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_test.clicked.connect(lambda: self.test_requested.emit(self.row_index))
        hdr.addWidget(title)
        hdr.addStretch(1)
        hdr.addWidget(self.chk_enabled)
        hdr.addWidget(self.btn_test)
        lay.addLayout(hdr)

        # Live single-row preview
        self.preview = LcdPreviewWidget(rows=1, compact=True)
        lay.addWidget(self.preview)

        # Primary / single action dropdown (all 11 approved features)
        lay.addWidget(self._field_label("DISPLAY ACTION"))
        self.cmb_action = QComboBox()
        for key in ALL_ACTIONS:
            self.cmb_action.addItem(ACTION_LABELS[key], key)
        lay.addWidget(self.cmb_action)

        # Action-specific options
        self.stack = QStackedWidget()

        # 0: Generic info page (Temp, Util, Net, Ping, Git, Pomodoro, Uptime)
        p_gen = QWidget()
        lg = QVBoxLayout(p_gen)
        lg.setContentsMargins(0, 0, 0, 0)
        self.lbl_gen_note = QLabel("Live metric updated automatically from the shared monitor.")
        self.lbl_gen_note.setObjectName("Muted")
        self.lbl_gen_note.setWordWrap(True)
        lg.addWidget(self.lbl_gen_note)
        self.stack.addWidget(p_gen)

        # 1: Clock
        p_clk = QWidget()
        lc = QVBoxLayout(p_clk)
        lc.setContentsMargins(0, 0, 0, 0)
        lc.setSpacing(6)
        self.chk_24h = QCheckBox("24-hour format")
        self.chk_seconds = QCheckBox("Show seconds")
        self.chk_ampm = QCheckBox("Show AM/PM (12-hour mode)")
        lc.addWidget(self.chk_24h)
        lc.addWidget(self.chk_seconds)
        lc.addWidget(self.chk_ampm)
        self.stack.addWidget(p_clk)

        # 2: RAM
        p_ram = QWidget()
        lr = QVBoxLayout(p_ram)
        lr.setContentsMargins(0, 0, 0, 0)
        self.chk_ram_gb = QCheckBox("Show used / total GB (e.g. RAM 42% 6.7/16G)")
        lr.addWidget(self.chk_ram_gb)
        self.stack.addWidget(p_ram)

        # 3: Active App
        p_app = QWidget()
        la = QVBoxLayout(p_app)
        la.setContentsMargins(0, 0, 0, 0)
        self.chk_app_title = QCheckBox("Include window title (auto-scrolls > 16 chars)")
        la.addWidget(self.chk_app_title)
        self.stack.addWidget(p_app)

        # 4: Build Status
        p_bld = QWidget()
        lb = QVBoxLayout(p_bld)
        lb.setContentsMargins(0, 0, 0, 0)
        lb.addWidget(self._field_label("BUILD PREFIX"))
        self.txt_build_prefix = QLineEdit()
        self.txt_build_prefix.setPlaceholderText("Build: ")
        lb.addWidget(self.txt_build_prefix)
        self.stack.addWidget(p_bld)

        # 5: Custom Text
        p_txt = QWidget()
        lt = QVBoxLayout(p_txt)
        lt.setContentsMargins(0, 0, 0, 0)
        lt.setSpacing(5)
        lt.addWidget(self._field_label("CUSTOM TEXT (AUTO-SCROLLS > 16 CHARS)"))
        self.txt_custom = QLineEdit()
        self.txt_custom.setMaxLength(128)
        self.txt_custom.setPlaceholderText("Type any text to display on this row...")
        self.lbl_custom_count = QLabel("0 / 128 chars · static")
        self.lbl_custom_count.setObjectName("Muted")
        lt.addWidget(self.txt_custom)
        lt.addWidget(self.lbl_custom_count)
        self.stack.addWidget(p_txt)

        lay.addWidget(self.stack)

        # Automatic Rotation block (independent per row!)
        rot_box = QFrame()
        rot_box.setObjectName("SubCard")
        rl = QVBoxLayout(rot_box)
        rl.setContentsMargins(12, 10, 12, 10)
        rl.setSpacing(8)
        rh = QHBoxLayout()
        self.chk_rotate = QCheckBox("Automatic rotation")
        self.chk_rotate.setStyleSheet("font-weight: 600;")
        self.spn_rot_sec = QSpinBox()
        self.spn_rot_sec.setRange(2, 300)
        self.spn_rot_sec.setSuffix(" s")
        rh.addWidget(self.chk_rotate)
        rh.addStretch(1)
        rh.addWidget(QLabel("Every:"))
        rh.addWidget(self.spn_rot_sec)
        rl.addLayout(rh)

        self.rot_grid_wrap = QWidget()
        rgrid = QGridLayout(self.rot_grid_wrap)
        rgrid.setContentsMargins(0, 2, 0, 0)
        rgrid.setHorizontalSpacing(10)
        rgrid.setVerticalSpacing(5)
        self._rot_checks: dict[str, QCheckBox] = {}
        for i, key in enumerate(ALL_ACTIONS):
            cb = QCheckBox(ACTION_LABELS[key])
            cb.toggled.connect(self._emit_changed)
            self._rot_checks[key] = cb
            rgrid.addWidget(cb, i // 2, i % 2)
        rl.addWidget(self.rot_grid_wrap)
        lay.addWidget(rot_box)

        # Fallback text
        lay.addWidget(self._field_label("FALLBACK TEXT (WHEN SENSOR / SOURCE UNAVAILABLE)"))
        self.txt_fallback = QLineEdit()
        self.txt_fallback.setMaxLength(128)
        lay.addWidget(self.txt_fallback)

        # Formatting & Scroll controls
        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(10)

        col_align = QVBoxLayout()
        col_align.addWidget(self._field_label("ALIGNMENT"))
        self.cmb_align = QComboBox()
        self.cmb_align.addItem("Left", ALIGN_LEFT)
        self.cmb_align.addItem("Center", ALIGN_CENTER)
        self.cmb_align.addItem("Right", ALIGN_RIGHT)
        col_align.addWidget(self.cmb_align)

        col_spd = QVBoxLayout()
        col_spd.addWidget(self._field_label("SCROLL SPEED"))
        self.spn_speed = QSpinBox()
        self.spn_speed.setRange(100, 5000)
        self.spn_speed.setSingleStep(50)
        self.spn_speed.setSuffix(" ms")
        col_spd.addWidget(self.spn_speed)

        col_gap = QVBoxLayout()
        col_gap.addWidget(self._field_label("SCROLL GAP"))
        self.spn_gap = QSpinBox()
        self.spn_gap.setRange(1, 10)
        self.spn_gap.setSuffix(" ch")
        col_gap.addWidget(self.spn_gap)

        fmt_row.addLayout(col_align, 1)
        fmt_row.addLayout(col_spd, 1)
        fmt_row.addLayout(col_gap, 1)
        lay.addLayout(fmt_row)
        lay.addStretch(1)

        # Wire signals
        self.cmb_action.currentIndexChanged.connect(self._on_action_changed)
        self.chk_rotate.toggled.connect(self._on_rotate_toggled)
        self.chk_24h.toggled.connect(lambda v: self.chk_ampm.setEnabled(not v))
        self.txt_custom.textChanged.connect(self._update_custom_count)

        for w in (
            self.chk_enabled,
            self.chk_rotate,
            self.chk_24h,
            self.chk_seconds,
            self.chk_ampm,
            self.chk_ram_gb,
            self.chk_app_title,
        ):
            w.toggled.connect(self._emit_changed)
        for w in (self.cmb_action, self.cmb_align):
            w.currentIndexChanged.connect(self._emit_changed)
        for w in (self.txt_custom, self.txt_fallback, self.txt_build_prefix):
            w.textChanged.connect(self._emit_changed)
        for w in (self.spn_rot_sec, self.spn_speed, self.spn_gap):
            w.valueChanged.connect(self._emit_changed)

    def _field_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setObjectName("CardLabel")
        return l

    def _update_custom_count(self, text: str) -> None:
        n = len(text)
        mode = "scrolling" if n > 16 else "static"
        self.lbl_custom_count.setText(f"{n} / 128 chars · {mode}")

    def _on_action_changed(self) -> None:
        key = self.cmb_action.currentData()
        idx_map = {
            ACTION_CLOCK: 1,
            ACTION_RAM: 2,
            ACTION_ACTIVE_APP: 3,
            ACTION_BUILD: 4,
            ACTION_CUSTOM_TEXT: 5,
        }
        self.stack.setCurrentIndex(idx_map.get(key, 0))

    def _on_rotate_toggled(self, enabled: bool) -> None:
        self.rot_grid_wrap.setEnabled(enabled)
        self.spn_rot_sec.setEnabled(enabled)

    def _emit_changed(self) -> None:
        if not self._loading:
            self.changed.emit()

    def load_config(self, cfg: RowConfig) -> None:
        self._loading = True
        try:
            self.chk_enabled.setChecked(cfg.enabled)
            idx = self.cmb_action.findData(cfg.action)
            self.cmb_action.setCurrentIndex(max(0, idx))
            self.chk_rotate.setChecked(cfg.rotate_enabled)
            self.spn_rot_sec.setValue(cfg.rotate_interval_sec)
            for key, cb in self._rot_checks.items():
                cb.setChecked(key in cfg.rotate_actions)
            self._on_rotate_toggled(cfg.rotate_enabled)
            self.txt_custom.setText(cfg.custom_text)
            self._update_custom_count(cfg.custom_text)
            self.txt_fallback.setText(cfg.fallback_text)
            self.txt_build_prefix.setText(cfg.build_prefix)
            self.chk_ram_gb.setChecked(cfg.ram_show_gb)
            self.chk_app_title.setChecked(cfg.active_app_include_title)
            self.chk_24h.setChecked(cfg.clock_24h)
            self.chk_seconds.setChecked(cfg.clock_show_seconds)
            self.chk_ampm.setChecked(cfg.clock_show_ampm)
            self.chk_ampm.setEnabled(not cfg.clock_24h)
            al_idx = self.cmb_align.findData(cfg.align)
            self.cmb_align.setCurrentIndex(max(0, al_idx))
            self.spn_speed.setValue(cfg.scroll_speed_ms)
            self.spn_gap.setValue(cfg.scroll_gap)
            self._on_action_changed()
        finally:
            self._loading = False

    def to_config(self) -> RowConfig:
        action = self.cmb_action.currentData()
        rot_list = [k for k in ALL_ACTIONS if self._rot_checks[k].isChecked()]
        if not rot_list:
            rot_list = [action]
        return RowConfig(
            enabled=self.chk_enabled.isChecked(),
            action=action,
            rotate_enabled=self.chk_rotate.isChecked(),
            rotate_interval_sec=self.spn_rot_sec.value(),
            rotate_actions=rot_list,
            custom_text=self.txt_custom.text(),
            fallback_text=self.txt_fallback.text(),
            scroll_speed_ms=self.spn_speed.value(),
            scroll_gap=self.spn_gap.value(),
            align=self.cmb_align.currentData(),
            clock_24h=self.chk_24h.isChecked(),
            clock_show_seconds=self.chk_seconds.isChecked(),
            clock_show_ampm=self.chk_ampm.isChecked(),
            ram_show_gb=self.chk_ram_gb.isChecked(),
            active_app_include_title=self.chk_app_title.isChecked(),
            build_prefix=self.txt_build_prefix.text(),
        )


class RowConfigurationPage(QWidget):
    """Dedicated 'LCD Display Configuration' section with Row 1 & Row 2 cards."""

    apply_requested = Signal(RowConfig, RowConfig)
    save_requested = Signal(RowConfig, RowConfig)
    live_changed = Signal(RowConfig, RowConfig)
    test_row_requested = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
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
        title = QLabel("LCD Display Configuration")
        title.setObjectName("PageTitle")
        sub = QLabel("Independently assign or auto-rotate any of the 12 features on Row 1 and Row 2.")
        sub.setObjectName("Muted")
        tc.addWidget(title)
        tc.addWidget(sub)
        hdr.addLayout(tc)
        hdr.addStretch(1)

        self.btn_defaults = QPushButton("Restore Defaults")
        self.btn_apply = QPushButton("Apply Configuration")
        self.btn_save = QPushButton("Save Configuration")
        self.btn_save.setObjectName("PrimaryBtn")
        for b in (self.btn_defaults, self.btn_apply, self.btn_save):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            hdr.addWidget(b)
        root.addLayout(hdr)

        prev_card = QFrame()
        prev_card.setObjectName("Card")
        pl = QVBoxLayout(prev_card)
        pl.setContentsMargins(16, 12, 16, 12)
        pl.setSpacing(8)
        ph = QHBoxLayout()
        pl_lbl = QLabel("COMBINED 16×2 LIVE PREVIEW")
        pl_lbl.setObjectName("CardLabel")
        self.lbl_saved_state = QLabel("")
        self.lbl_saved_state.setObjectName("Muted")
        ph.addWidget(pl_lbl)
        ph.addStretch(1)
        ph.addWidget(self.lbl_saved_state)
        pl.addLayout(ph)
        self.combined_preview = LcdPreviewWidget(rows=2, compact=True)
        pl.addWidget(self.combined_preview)
        root.addWidget(prev_card)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)
        self.row1_card = RowConfigCard(0)
        self.row2_card = RowConfigCard(1)
        cards_row.addWidget(self.row1_card, 1)
        cards_row.addWidget(self.row2_card, 1)
        root.addLayout(cards_row)
        root.addStretch(1)

        scroll.setWidget(body)
        outer.addWidget(scroll)

        self.row1_card.changed.connect(self._on_live_changed)
        self.row2_card.changed.connect(self._on_live_changed)
        self.row1_card.test_requested.connect(self.test_row_requested.emit)
        self.row2_card.test_requested.connect(self.test_row_requested.emit)
        self.btn_defaults.clicked.connect(self._restore_defaults)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_save.clicked.connect(self._save)

    def set_theme(self, theme: str) -> None:
        self.combined_preview.set_theme(theme)
        self.row1_card.preview.set_theme(theme)
        self.row2_card.preview.set_theme(theme)

    def load_rows(self, r1: RowConfig, r2: RowConfig) -> None:
        self.row1_card.load_config(r1)
        self.row2_card.load_config(r2)
        self.lbl_saved_state.setText("Loaded saved configuration")

    def update_preview(self, line0: str, line1: str, backlight: bool) -> None:
        self.combined_preview.set_lines(line0, line1)
        self.combined_preview.set_backlight(backlight)
        self.row1_card.preview.set_lines(line0)
        self.row1_card.preview.set_backlight(backlight)
        self.row2_card.preview.set_lines(line1)
        self.row2_card.preview.set_backlight(backlight)

    def _on_live_changed(self) -> None:
        self.lbl_saved_state.setText("Unsaved changes")
        self.live_changed.emit(self.row1_card.to_config(), self.row2_card.to_config())

    def _apply(self) -> None:
        self.apply_requested.emit(self.row1_card.to_config(), self.row2_card.to_config())
        self.lbl_saved_state.setText("Applied live")

    def _save(self) -> None:
        self.save_requested.emit(self.row1_card.to_config(), self.row2_card.to_config())
        self.lbl_saved_state.setText("Saved to disk")

    def _restore_defaults(self) -> None:
        r1 = default_row1()
        r2 = default_row2()
        self.row1_card.load_config(r1)
        self.row2_card.load_config(r2)
        self.live_changed.emit(r1, r2)
        self.lbl_saved_state.setText("Defaults restored — click Save to persist")
