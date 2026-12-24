"""Shared low-overhead Windows system telemetry & network monitor.

Covers approved features:
  - CPU/GPU Temperature
  - CPU/GPU Utilization
  - RAM Usage
  - Download/Upload Speed
  - Ping
  - Active Application
  - Windows Uptime
"""

from __future__ import annotations

import ctypes
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional

import psutil

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class SystemSnapshot:
    cpu_temp_c: Optional[float] = None
    gpu_temp_c: Optional[float] = None
    cpu_util_pct: float = 0.0
    gpu_util_pct: Optional[float] = None
    gpu_name: str = ""
    ram_pct: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    down_bps: float = 0.0
    up_bps: float = 0.0
    ping_ms: Optional[int] = None
    ping_error: str = ""
    active_app: str = ""
    active_title: str = ""
    uptime_sec: float = 0.0
    temp_note: str = ""


def format_bytes_rate(bps: float) -> str:
    if bps < 1024:
        return f"{int(bps)}B"
    kb = bps / 1024.0
    if kb < 1024:
        return f"{kb:.0f}K" if kb >= 10 else f"{kb:.1f}K"
    mb = kb / 1024.0
    if mb < 1024:
        return f"{mb:.1f}M" if mb < 100 else f"{mb:.0f}M"
    gb = mb / 1024.0
    return f"{gb:.1f}G"


def format_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}h {mins:02d}m"
    return f"{hours:02d}h {mins:02d}m"


def _read_active_window() -> tuple[str, str]:
    if sys.platform != "win32":
        return ("", "")
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ("", "")
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        title = buf.value.strip()
        app = ""
        if pid.value:
            try:
                raw_name = psutil.Process(pid.value).name()
                app = raw_name[:-4] if raw_name.lower().endswith(".exe") else raw_name
            except Exception:
                app = ""
        return (app, title)
    except Exception:
        return ("", "")


def _read_nvidia_gpu() -> tuple[Optional[float], Optional[float], str]:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=temperature.gpu,utilization.gpu,name",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            creationflags=CREATE_NO_WINDOW,
        ).decode("ascii", errors="ignore").strip()
        if not out:
            return (None, None, "")
        first = out.splitlines()[0]
        parts = [p.strip() for p in first.split(",")]
        temp = float(parts[0]) if len(parts) >= 1 and parts[0] else None
        util = float(parts[1]) if len(parts) >= 2 and parts[1] else None
        name = parts[2] if len(parts) >= 3 else "GPU"
        return (temp, util, name)
    except Exception:
        return (None, None, "")


def _read_windows_cpu_temp() -> Optional[float]:
    if sys.platform != "win32":
        return None
    try:
        cmd = (
            "(Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation "
            "-ErrorAction SilentlyContinue | Select-Object -ExpandProperty HighPrecisionTemperature "
            "| Measure-Object -Maximum).Maximum"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            stderr=subprocess.DEVNULL,
            timeout=3.0,
            creationflags=CREATE_NO_WINDOW,
        ).decode("ascii", errors="ignore").strip()
        if out:
            val = float(out)
            if val > 2000:
                celsius = (val / 10.0) - 273.15
                if 0.0 < celsius < 130.0:
                    return round(celsius, 1)
    except Exception:
        pass
    return None


def _measure_tcp_ping(host: str, port: int = 443, timeout: float = 1.0) -> tuple[Optional[int], str]:
    target = (host or "").strip()
    if not target:
        return (None, "No host")
    t0 = time.perf_counter()
    try:
        sock = socket.create_connection((target, port), timeout=timeout)
        sock.close()
        return (max(1, int(round((time.perf_counter() - t0) * 1000.0))), "")
    except OSError:
        return (None, "Timeout")


class SystemMonitorService:
    """Single background thread collecting CPU/GPU, RAM, Net, Ping, Active App, Uptime."""

    def __init__(
        self,
        ping_host: str = "1.1.1.1",
        ping_port: int = 443,
        ping_interval_sec: float = 3.0,
        sample_interval_sec: float = 1.0,
    ) -> None:
        self._ping_host = ping_host
        self._ping_port = ping_port
        self._ping_interval = max(1.0, float(ping_interval_sec))
        self._sample_interval = max(0.5, float(sample_interval_sec))

        self._snap = SystemSnapshot()
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._last_net = psutil.net_io_counters()
        self._last_net_ts = time.monotonic()
        self._boot_time = psutil.boot_time()

        # Slow probe timers
        self._last_gpu_ts = 0.0
        self._last_cpu_temp_ts = 0.0
        self._last_ping_ts = 0.0

    def configure(self, ping_host: str, ping_port: int = 443, ping_interval_sec: float = 3.0) -> None:
        self._ping_host = (ping_host or "1.1.1.1").strip()
        self._ping_port = max(1, min(65535, int(ping_port)))
        self._ping_interval = max(1.0, float(ping_interval_sec))
        self._last_ping_ts = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        psutil.cpu_percent(interval=None)
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, name="WAYDAV-SysMon", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def get_snapshot(self) -> SystemSnapshot:
        with self._lock:
            return SystemSnapshot(**self._snap.__dict__)

    def _run(self) -> None:
        # Initial fast sample
        while not self._stop_evt.is_set():
            now_m = time.monotonic()
            try:
                cpu_util = float(psutil.cpu_percent(interval=None))
                vm = psutil.virtual_memory()
                net = psutil.net_io_counters()
                dt = max(0.05, now_m - self._last_net_ts)
                down_bps = max(0.0, (net.bytes_recv - self._last_net.bytes_recv) / dt)
                up_bps = max(0.0, (net.bytes_sent - self._last_net.bytes_sent) / dt)
                self._last_net = net
                self._last_net_ts = now_m

                active_app, active_title = _read_active_window()
                uptime_sec = max(0.0, time.time() - self._boot_time)

                with self._lock:
                    gpu_temp = self._snap.gpu_temp_c
                    gpu_util = self._snap.gpu_util_pct
                    gpu_name = self._snap.gpu_name
                    cpu_temp = self._snap.cpu_temp_c
                    ping_ms = self._snap.ping_ms
                    ping_err = self._snap.ping_error

                # Publish fast metrics immediately so UI/LCD never waits for slow probes
                with self._lock:
                    self._snap = SystemSnapshot(
                        cpu_temp_c=cpu_temp,
                        gpu_temp_c=gpu_temp,
                        cpu_util_pct=cpu_util,
                        gpu_util_pct=gpu_util,
                        gpu_name=gpu_name,
                        ram_pct=float(vm.percent),
                        ram_used_gb=vm.used / (1024.0 ** 3),
                        ram_total_gb=vm.total / (1024.0 ** 3),
                        down_bps=down_bps,
                        up_bps=up_bps,
                        ping_ms=ping_ms,
                        ping_error=ping_err,
                        active_app=active_app,
                        active_title=active_title,
                        uptime_sec=uptime_sec,
                    )

                # GPU probe every 3s
                if (now_m - self._last_gpu_ts) >= 3.0:
                    self._last_gpu_ts = now_m
                    gt, gu, gn = _read_nvidia_gpu()
                    if gt is not None or gu is not None:
                        gpu_temp, gpu_util, gpu_name = gt, gu, gn

                # CPU thermal zone probe every 4s
                if (now_m - self._last_cpu_temp_ts) >= 4.0:
                    self._last_cpu_temp_ts = now_m
                    ct = _read_windows_cpu_temp()
                    if ct is not None:
                        cpu_temp = ct

                # TCP ping probe at configured interval
                if (now_m - self._last_ping_ts) >= self._ping_interval:
                    self._last_ping_ts = now_m
                    ping_ms, ping_err = _measure_tcp_ping(self._ping_host, self._ping_port, timeout=1.0)

                with self._lock:
                    self._snap.cpu_temp_c = cpu_temp
                    self._snap.gpu_temp_c = gpu_temp
                    self._snap.gpu_util_pct = gpu_util
                    self._snap.gpu_name = gpu_name
                    self._snap.ping_ms = ping_ms
                    self._snap.ping_error = ping_err
            except Exception:
                pass

            self._stop_evt.wait(self._sample_interval)
