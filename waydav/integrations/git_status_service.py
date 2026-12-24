"""Lightweight Git repository status integration."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class GitSnapshot:
    available: bool = False
    repo_path: str = ""
    branch: str = ""
    modified: int = 0
    untracked: int = 0
    ahead: int = 0
    behind: int = 0
    error: str = ""

    @property
    def is_clean(self) -> bool:
        return self.available and self.modified == 0 and self.untracked == 0

    def short_text(self) -> str:
        if not self.available:
            return self.error or "No git repo"
        br = (self.branch or "HEAD")[:8]
        if self.modified == 0 and self.untracked == 0 and self.ahead == 0 and self.behind == 0:
            return f"{br} clean"
        parts = [br]
        if self.modified:
            parts.append(f"*{self.modified}")
        if self.untracked:
            parts.append(f"+{self.untracked}")
        if self.ahead:
            parts.append(f"^{self.ahead}")
        if self.behind:
            parts.append(f"v{self.behind}")
        return " ".join(parts)


class GitStatusService:
    """Checks `git status --porcelain=v1 -b` lightly in a background thread."""

    def __init__(self, repo_path: str = "", interval_sec: float = 5.0) -> None:
        self._repo_path = repo_path
        self._interval = max(2.0, float(interval_sec))
        self._snap = GitSnapshot(repo_path=repo_path, error="No repo set" if not repo_path else "Checking...")
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._wake_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def configure(self, repo_path: str, interval_sec: float = 5.0) -> None:
        self._repo_path = (repo_path or "").strip()
        self._interval = max(2.0, float(interval_sec))
        self._wake_evt.set()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, name="WAYDAV-Git", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        self._wake_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def get_snapshot(self) -> GitSnapshot:
        with self._lock:
            return GitSnapshot(**self._snap.__dict__)

    def _poll_once(self) -> GitSnapshot:
        raw = self._repo_path
        if not raw:
            return GitSnapshot(available=False, error="No repo set")
        p = Path(raw)
        if not p.exists():
            return GitSnapshot(available=False, repo_path=raw, error="Path not found")
        try:
            out = subprocess.check_output(
                ["git", "-C", str(p), "status", "--porcelain=v1", "-b"],
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                creationflags=CREATE_NO_WINDOW,
            ).decode("utf-8", errors="ignore")
        except FileNotFoundError:
            return GitSnapshot(available=False, repo_path=raw, error="git missing")
        except subprocess.CalledProcessError:
            return GitSnapshot(available=False, repo_path=raw, error="Not a git repo")
        except Exception:
            return GitSnapshot(available=False, repo_path=raw, error="git error")

        branch = "HEAD"
        ahead = 0
        behind = 0
        modified = 0
        untracked = 0

        for i, line in enumerate(out.splitlines()):
            if i == 0 and line.startswith("## "):
                hdr = line[3:]
                # e.g. main...origin/main [ahead 1, behind 2]
                if " [" in hdr and hdr.endswith("]"):
                    bracket = hdr[hdr.rfind("[") + 1 : -1]
                    hdr = hdr[: hdr.rfind(" [")]
                    for tok in bracket.split(","):
                        tok = tok.strip()
                        if tok.startswith("ahead "):
                            ahead = int(tok.split()[1]) if tok.split()[1].isdigit() else 0
                        elif tok.startswith("behind "):
                            behind = int(tok.split()[1]) if tok.split()[1].isdigit() else 0
                branch = hdr.split("...")[0].strip() or "HEAD"
                if branch.startswith("No commits yet on "):
                    branch = branch.replace("No commits yet on ", "")
            elif line.startswith("??"):
                untracked += 1
            elif line.strip():
                modified += 1

        return GitSnapshot(
            available=True,
            repo_path=raw,
            branch=branch,
            modified=modified,
            untracked=untracked,
            ahead=ahead,
            behind=behind,
        )

    def _run(self) -> None:
        while not self._stop_evt.is_set():
            snap = self._poll_once()
            with self._lock:
                self._snap = snap
            self._wake_evt.wait(self._interval)
            self._wake_evt.clear()
