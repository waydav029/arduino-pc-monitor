"""Configuration dataclasses and defaults for WAYDAV (11 approved features)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

ACTION_CUSTOM_TEXT = "custom_text"
ACTION_TEMP = "cpu_gpu_temp"
ACTION_UTIL = "cpu_gpu_util"
ACTION_RAM = "ram_usage"
ACTION_NET_SPEED = "net_speed"
ACTION_PING = "ping"
ACTION_ACTIVE_APP = "active_app"
ACTION_GIT = "git_status"
ACTION_BUILD = "build_status"
ACTION_POMODORO = "pomodoro"
ACTION_UPTIME = "uptime"
ACTION_CLOCK = "clock"

ALL_ACTIONS: List[str] = [
    ACTION_CUSTOM_TEXT,
    ACTION_TEMP,
    ACTION_UTIL,
    ACTION_RAM,
    ACTION_NET_SPEED,
    ACTION_PING,
    ACTION_ACTIVE_APP,
    ACTION_GIT,
    ACTION_BUILD,
    ACTION_POMODORO,
    ACTION_UPTIME,
    ACTION_CLOCK,
]

ACTION_LABELS: Dict[str, str] = {
    ACTION_CUSTOM_TEXT: "Custom Text",
    ACTION_TEMP: "CPU/GPU Temperature",
    ACTION_UTIL: "CPU/GPU Utilization",
    ACTION_RAM: "RAM Usage",
    ACTION_NET_SPEED: "Download/Upload Speed",
    ACTION_PING: "Ping",
    ACTION_ACTIVE_APP: "Active Application",
    ACTION_GIT: "Git Status",
    ACTION_BUILD: "Build Status",
    ACTION_POMODORO: "Pomodoro Timer",
    ACTION_UPTIME: "Windows Uptime",
    ACTION_CLOCK: "Digital Clock",
}

ALIGN_LEFT = 0
ALIGN_CENTER = 1
ALIGN_RIGHT = 2


@dataclass
class RowConfig:
    """Completely independent configuration + auto-rotation for one 16-char LCD row."""

    enabled: bool = True
    action: str = ACTION_CLOCK

    # Independent automatic rotation for this row
    rotate_enabled: bool = False
    rotate_interval_sec: int = 5
    rotate_actions: List[str] = field(
        default_factory=lambda: [ACTION_TEMP, ACTION_UTIL, ACTION_RAM, ACTION_NET_SPEED, ACTION_PING]
    )

    # Scrolling & alignment
    scroll_speed_ms: int = 350
    scroll_gap: int = 3
    align: int = ALIGN_LEFT

    # Custom text action
    custom_text: str = "WAYDAV READY"

    # Fallback text when a dynamic source is unavailable
    fallback_text: str = "UNAVAILABLE"

    # Digital clock settings
    clock_24h: bool = False
    clock_show_seconds: bool = True
    clock_show_ampm: bool = True

    # Active application display option
    active_app_include_title: bool = False

    # RAM format option: "compact" ("RAM 42% 6.7/16G") or "percent" ("RAM: 42%")
    ram_show_gb: bool = True

    # Build status prefix
    build_prefix: str = "Build: "

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any], default: "RowConfig | None" = None) -> "RowConfig":
        base = default.to_dict() if default else cls().to_dict()
        for k in list(base.keys()):
            if k in data:
                base[k] = data[k]
        # Migrate any removed legacy action cleanly to a valid approved action
        if base["action"] not in ALL_ACTIONS:
            base["action"] = (default.action if default else ACTION_CLOCK)
        # Filter rotation list to approved actions only
        rot = [a for a in (base.get("rotate_actions") or []) if a in ALL_ACTIONS]
        if not rot:
            rot = [base["action"]]
        base["rotate_actions"] = rot
        base["rotate_interval_sec"] = max(2, min(300, int(base["rotate_interval_sec"])))
        base["scroll_speed_ms"] = max(100, min(5000, int(base["scroll_speed_ms"])))
        base["scroll_gap"] = max(1, min(10, int(base["scroll_gap"])))
        base["align"] = max(0, min(2, int(base["align"])))
        return cls(**base)


@dataclass
class SystemSettings:
    ping_host: str = "1.1.1.1"
    ping_port: int = 443
    ping_interval_sec: int = 3
    sample_interval_sec: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SystemSettings":
        base = cls().to_dict()
        for k in list(base.keys()):
            if k in data:
                base[k] = data[k]
        base["ping_host"] = str(base["ping_host"]).strip() or "1.1.1.1"
        base["ping_port"] = max(1, min(65535, int(base["ping_port"])))
        base["ping_interval_sec"] = max(1, min(60, int(base["ping_interval_sec"])))
        base["sample_interval_sec"] = max(0.5, min(10.0, float(base["sample_interval_sec"])))
        return cls(**base)


@dataclass
class GitSettings:
    repo_path: str = ""
    poll_interval_sec: int = 5

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GitSettings":
        base = cls().to_dict()
        for k in list(base.keys()):
            if k in data:
                base[k] = data[k]
        base["repo_path"] = str(base["repo_path"]).strip()
        base["poll_interval_sec"] = max(2, min(120, int(base["poll_interval_sec"])))
        return cls(**base)


@dataclass
class BuildSettings:
    status_file_path: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BuildSettings":
        return cls(status_file_path=str(data.get("status_file_path", "")).strip())


@dataclass
class PomodoroSettings:
    work_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    sessions_before_long: int = 4

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PomodoroSettings":
        base = cls().to_dict()
        for k in list(base.keys()):
            if k in data:
                base[k] = data[k]
        base["work_minutes"] = max(1, min(180, int(base["work_minutes"])))
        base["short_break_minutes"] = max(1, min(60, int(base["short_break_minutes"])))
        base["long_break_minutes"] = max(1, min(90, int(base["long_break_minutes"])))
        base["sessions_before_long"] = max(2, min(10, int(base["sessions_before_long"])))
        return cls(**base)


def default_row1() -> RowConfig:
    return RowConfig(
        enabled=True,
        action=ACTION_TEMP,
        rotate_enabled=True,
        rotate_interval_sec=5,
        rotate_actions=[ACTION_TEMP, ACTION_UTIL, ACTION_RAM, ACTION_NET_SPEED, ACTION_PING],
        fallback_text="NO DATA",
        scroll_speed_ms=350,
        align=ALIGN_LEFT,
    )


def default_row2() -> RowConfig:
    return RowConfig(
        enabled=True,
        action=ACTION_CLOCK,
        rotate_enabled=False,
        rotate_interval_sec=5,
        rotate_actions=[ACTION_CLOCK, ACTION_UPTIME, ACTION_POMODORO],
        fallback_text="NO SIGNAL",
        clock_24h=False,
        clock_show_seconds=True,
        clock_show_ampm=True,
        scroll_speed_ms=350,
        align=ALIGN_LEFT,
    )


@dataclass
class AppConfig:
    com_port: str = "COM14"
    baud_rate: int = 9600
    auto_connect: bool = True
    backlight: bool = True
    theme: str = "dark"
    start_with_windows: bool = False
    minimize_to_tray: bool = True
    start_minimized: bool = False

    row1: RowConfig = field(default_factory=default_row1)
    row2: RowConfig = field(default_factory=default_row2)
    system: SystemSettings = field(default_factory=SystemSettings)
    git: GitSettings = field(default_factory=GitSettings)
    build: BuildSettings = field(default_factory=BuildSettings)
    pomodoro: PomodoroSettings = field(default_factory=PomodoroSettings)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "com_port": self.com_port,
            "baud_rate": self.baud_rate,
            "auto_connect": self.auto_connect,
            "backlight": self.backlight,
            "theme": self.theme,
            "start_with_windows": self.start_with_windows,
            "minimize_to_tray": self.minimize_to_tray,
            "start_minimized": self.start_minimized,
            "row1": self.row1.to_dict(),
            "row2": self.row2.to_dict(),
            "system": self.system.to_dict(),
            "git": self.git.to_dict(),
            "build": self.build.to_dict(),
            "pomodoro": self.pomodoro.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppConfig":
        return cls(
            com_port=str(data.get("com_port", "COM14")),
            baud_rate=int(data.get("baud_rate", 9600)),
            auto_connect=bool(data.get("auto_connect", True)),
            backlight=bool(data.get("backlight", True)),
            theme="light" if data.get("theme") == "light" else "dark",
            start_with_windows=bool(data.get("start_with_windows", False)),
            minimize_to_tray=bool(data.get("minimize_to_tray", True)),
            start_minimized=bool(data.get("start_minimized", False)),
            row1=RowConfig.from_dict(data.get("row1", {}), default_row1()),
            row2=RowConfig.from_dict(data.get("row2", {}), default_row2()),
            system=SystemSettings.from_dict(data.get("system", {})),
            git=GitSettings.from_dict(data.get("git", {})),
            build=BuildSettings.from_dict(data.get("build", {})),
            pomodoro=PomodoroSettings.from_dict(data.get("pomodoro", {})),
        )

    def get_row(self, index: int) -> RowConfig:
        return self.row1 if index == 0 else self.row2

    def set_row(self, index: int, cfg: RowConfig) -> None:
        if index == 0:
            self.row1 = cfg
        else:
            self.row2 = cfg
