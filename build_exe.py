"""Build standalone WAYDAV.exe with PyInstaller (no obsolete winrt deps)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build() -> int:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "WAYDAV",
        "--hidden-import",
        "serial.tools.list_ports",
        "--exclude-module",
        "winrt",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "pandas",
        "--exclude-module",
        "scipy",
        "--exclude-module",
        "qiskit",
        "--exclude-module",
        "sklearn",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "lxml",
        "--exclude-module",
        "openpyxl",
        str(ROOT / "main.py"),
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(build())
