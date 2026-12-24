"""Single-instance lock so two WAYDAV windows never compete for the COM port."""

from __future__ import annotations

import socket
from typing import Optional


class SingleInstanceGuard:
    """Lightweight localhost socket bind guard (auto-released by OS on crash/exit)."""

    def __init__(self, port: int = 47280) -> None:
        self._port = port
        self._sock: Optional[socket.socket] = None

    def acquire(self) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
            sock.bind(("127.0.0.1", self._port))
            sock.listen(1)
            self._sock = sock
            return True
        except OSError:
            sock.close()
            return False

    def release(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
