"""Build status integration (JSON status file watcher + manual state control).

Does NOT fabricate build results. Reads genuine status written by CI, build scripts,
or IDE tasks to %APPDATA%\\WAYDAV\\build_status.json (or a user-selected JSON file):
  {"status": "pass", "label": "WAYDAV", "detail": "0 errors"}
Valid statuses: "idle", "running", "pass", "fail".
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

VALID_BUILD_STATES = {"idle", "running", "pass", "fail"}


@dataclass
class BuildSnapshot:
    status: str = "idle"  # idle | running | pass | fail
    label: str = ""
    detail: str = ""
    source: str = "file"

    def short_text(self, prefix: str = "Build: ") -> str:
        st_map = {
            "idle": "IDLE",
            "running": "RUN",
            "pass": "PASS",
            "fail": "FAIL",
        }
        st = st_map.get(self.status, "IDLE")
        if self.label:
            return f"{prefix}{st} {self.label}"
        return f"{prefix}{st}"


class BuildStatusService:
    def __init__(self, file_path: str = "") -> None:
        self._file_path = file_path
        self._last_mtime = -1.0
        self._manual_override = False
        self._cached = BuildSnapshot()

    def configure(self, file_path: str) -> None:
        if file_path != self._file_path:
            self._file_path = (file_path or "").strip()
            self._last_mtime = -1.0
            self._manual_override = False

    def set_manual(self, status: str, label: str = "") -> BuildSnapshot:
        st = status.lower().strip()
        if st not in VALID_BUILD_STATES:
            st = "idle"
        self._manual_override = True
        self._cached = BuildSnapshot(status=st, label=label.strip(), detail="Manual", source="manual")
        return self._cached

    def clear_manual(self) -> None:
        self._manual_override = False
        self._last_mtime = -1.0

    def poll(self, force: bool = False) -> BuildSnapshot:
        if self._manual_override and not force:
            return self._cached
        if not self._file_path:
            return self._cached
        p = Path(self._file_path)
        if not p.exists():
            if not self._manual_override:
                self._cached = BuildSnapshot(status="idle", detail=f"Watching {p.name}", source="file")
            return self._cached
        try:
            mt = p.stat().st_mtime
            if not force and mt == self._last_mtime:
                return self._cached
            self._last_mtime = mt
            self._manual_override = False
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                raw = str(data.get("status", data.get("state", "idle"))).strip().lower()
                if raw in ("ok", "success", "passed", "green"):
                    raw = "pass"
                elif raw in ("error", "failed", "failure", "red"):
                    raw = "fail"
                elif raw in ("building", "active", "in_progress"):
                    raw = "running"
                elif raw not in VALID_BUILD_STATES:
                    raw = "idle"
                self._cached = BuildSnapshot(
                    status=raw,
                    label=str(data.get("label", data.get("project", ""))).strip(),
                    detail=str(data.get("detail", p.name)).strip(),
                    source="file",
                )
        except Exception as exc:
            self._cached = BuildSnapshot(status="idle", detail=f"JSON err: {exc.__class__.__name__}", source="file")
        return self._cached

    def get_snapshot(self) -> BuildSnapshot:
        return self._cached
