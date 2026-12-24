"""Windows startup management & legacy start_clock.bat conflict detection."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_RUN_NAME = "WAYDAV"


def get_startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    script = Path(__file__).resolve().parents[2] / "main.py"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pythonw if pythonw.exists() else sys.executable)
    return f'"{exe}" "{script}" --minimized'


def is_startup_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_READ,
        ) as key:
            winreg.QueryValueEx(key, APP_RUN_NAME)
            return True
    except OSError:
        return False


def set_startup_enabled(enabled: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            winreg.SetValueEx(key, APP_RUN_NAME, 0, winreg.REG_SZ, get_startup_command())
        else:
            try:
                winreg.DeleteValue(key, APP_RUN_NAME)
            except FileNotFoundError:
                pass


def get_legacy_startup_shortcut() -> Path:
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "start_clock.bat.lnk"


def legacy_startup_exists() -> bool:
    return get_legacy_startup_shortcut().exists()


def disable_legacy_startup() -> bool:
    """Safely rename legacy start_clock.bat.lnk to .disabled so it cannot fight for COM14."""
    lnk = get_legacy_startup_shortcut()
    if not lnk.exists():
        return False
    backup = lnk.with_name("start_clock.bat.lnk.disabled")
    if backup.exists():
        backup.unlink()
    lnk.replace(backup)
    return True
