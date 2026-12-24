"""Single-owner threaded Arduino serial connection manager."""

from __future__ import annotations

import queue
import threading
import time
from datetime import datetime
from typing import Callable, List, Optional, Tuple

import serial
import serial.tools.list_ports

from .protocol import (
    PongInfo,
    cmd_backlight,
    cmd_ping,
    cmd_sync,
    parse_frame,
    parse_pong,
)


def list_serial_ports() -> List[Tuple[str, str]]:
    """Return list of (device, friendly_label), prioritizing USB CH340 / Arduino ports."""
    ports = list(serial.tools.list_ports.comports())

    def sort_key(p):
        desc = (p.description or "").lower()
        hwid = (p.hwid or "").lower()
        is_usb = "usb" in desc or "ch340" in desc or "arduino" in desc or "1a86:7523" in hwid or "2341:" in hwid
        return (0 if is_usb else 1, p.device)

    ports.sort(key=sort_key)
    return [(p.device, p.description or p.device) for p in ports]


def detect_arduino_port(preferred: str = "COM14") -> str:
    ports = list_serial_ports()
    devices = [p[0] for p in ports]
    if preferred in devices:
        return preferred
    for dev, desc in ports:
        low = desc.lower()
        if "ch340" in low or "arduino" in low or "usb-serial" in low:
            return dev
    return preferred


class ArduinoConnectionManager:
    """Owns the COM port exclusively on a dedicated background thread.

    - Auto-reconnects on disconnect without blocking the UI.
    - Waits ~2.1s for Arduino Uno auto-reset after opening serial.
    - Performs ONE clock sync right after connecting (never resets clock on normal updates).
    - Deduplicates identical commands per slot (row0, row1, backlight).
    - Emits callbacks safely for status changes, clock sync, and pong telemetry.
    """

    def __init__(
        self,
        port: str = "COM14",
        baud_rate: int = 9600,
        auto_connect: bool = True,
        on_status: Optional[Callable[[bool, str], None]] = None,
        on_sync: Optional[Callable[[Optional[datetime]], None]] = None,
        on_pong: Optional[Callable[[PongInfo], None]] = None,
        on_reconnected: Optional[Callable[[], None]] = None,
    ) -> None:
        self._port = port
        self._baud = baud_rate
        self._auto_connect = auto_connect

        self._on_status = on_status
        self._on_sync = on_sync
        self._on_pong = on_pong
        self._on_reconnected = on_reconnected

        self._ser: Optional[serial.Serial] = None
        self._connected = False
        self._status_msg = "Disconnected"
        self._last_sync: Optional[datetime] = None
        self._firmware_version = ""
        self._arduino_time = ""

        self._tx_queue: "queue.Queue[bytes]" = queue.Queue()
        self._stop_evt = threading.Event()
        self._want_connect = threading.Event()
        self._force_reconnect = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Last sent frame per logical channel to avoid redundant serial traffic
        self._last_sent: dict[str, bytes] = {}
        self._last_ping_ts = 0.0

        if auto_connect:
            self._want_connect.set()

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def port(self) -> str:
        return self._port

    @property
    def baud_rate(self) -> int:
        return self._baud

    @property
    def status_message(self) -> str:
        return self._status_msg

    @property
    def last_sync(self) -> Optional[datetime]:
        return self._last_sync

    @property
    def firmware_version(self) -> str:
        return self._firmware_version

    @property
    def arduino_time(self) -> str:
        return self._arduino_time

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run_loop, name="WAYDAV-Serial", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        self._want_connect.clear()
        self._close_serial()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def configure(self, port: str, baud_rate: int, auto_connect: bool) -> None:
        changed = (port != self._port) or (baud_rate != self._baud)
        self._port = port
        self._baud = baud_rate
        self._auto_connect = auto_connect
        if auto_connect:
            self._want_connect.set()
        else:
            self._want_connect.clear()
            if self._connected:
                self._close_serial()
                self._set_status(False, "Disconnected")
        if changed and self._want_connect.is_set():
            self._force_reconnect.set()

    def connect(self) -> None:
        self._want_connect.set()
        self._force_reconnect.set()

    def disconnect(self) -> None:
        self._want_connect.clear()
        self._close_serial()
        self._set_status(False, "Disconnected")

    def invalidate_cache(self) -> None:
        with self._lock:
            self._last_sent.clear()

    def send_channel(self, channel: str, frame: bytes, force: bool = False) -> bool:
        """Queue a command frame only if it differs from the last frame sent on `channel`."""
        with self._lock:
            if not force and self._last_sent.get(channel) == frame:
                return False
            self._last_sent[channel] = frame
        self._tx_queue.put(frame)
        return True

    def send_sync_now(self) -> None:
        now = datetime.now()
        self._tx_queue.put(cmd_sync(now))
        self._last_sync = now
        if self._on_sync:
            self._on_sync(now)

    def send_backlight(self, on: bool, force: bool = False) -> None:
        self.send_channel("backlight", cmd_backlight(on), force=force)

    def send_ping(self) -> None:
        self._tx_queue.put(cmd_ping())

    def _set_status(self, connected: bool, message: str) -> None:
        self._connected = connected
        self._status_msg = message
        if self._on_status:
            self._on_status(connected, message)

    def _close_serial(self) -> None:
        ser = self._ser
        self._ser = None
        if ser is not None:
            try:
                if ser.is_open:
                    ser.close()
            except Exception:
                pass

    def _drain_queue(self) -> None:
        while not self._tx_queue.empty():
            try:
                self._tx_queue.get_nowait()
            except queue.Empty:
                break

    def _open_and_handshake(self) -> bool:
        self._set_status(False, f"Connecting to {self._port}...")
        try:
            ser = serial.Serial(
                port=self._port,
                baudrate=self._baud,
                timeout=0.15,
                write_timeout=1.5,
            )
        except (serial.SerialException, OSError) as exc:
            self._set_status(False, f"Waiting for {self._port} ({exc.__class__.__name__})")
            return False

        self._ser = ser
        # Arduino Uno resets on DTR assert; wait cleanly without blocking the UI.
        deadline = time.monotonic() + 3.8
        while time.monotonic() < deadline:
            if self._stop_evt.is_set() or not self._want_connect.is_set() or self._force_reconnect.is_set():
                self._close_serial()
                return False
            try:
                line = ser.readline().decode("ascii", errors="ignore").strip()
                if line and "READY|WAYDAV" in line:
                    break
            except Exception:
                break

        try:
            ser.reset_input_buffer()
        except Exception:
            pass

        self.invalidate_cache()
        self._drain_queue()

        # Sync clock ONCE immediately after connecting
        now = datetime.now()
        try:
            ser.write(cmd_sync(now))
            ser.flush()
            self._last_sync = now
            if self._on_sync:
                self._on_sync(now)
            ser.write(cmd_ping())
            ser.flush()
        except (serial.SerialException, OSError) as exc:
            self._close_serial()
            self._set_status(False, f"Sync failed: {exc}")
            return False

        self._set_status(True, f"Connected ({self._port})")
        if self._on_reconnected:
            self._on_reconnected()
        return True

    def _run_loop(self) -> None:
        retry_delay = 2.0
        while not self._stop_evt.is_set():
            if self._force_reconnect.is_set():
                self._force_reconnect.clear()
                self._close_serial()

            if not self._want_connect.is_set():
                time.sleep(0.25)
                continue

            if self._ser is None or not self._ser.is_open:
                ok = self._open_and_handshake()
                if not ok:
                    if self._stop_evt.wait(retry_delay):
                        break
                    continue
                self._last_ping_ts = time.monotonic()

            ser = self._ser
            try:
                # 1. Flush queued outbound commands (paced gently so Uno RX buffer never overflows)
                sent_any = False
                while not self._tx_queue.empty():
                    frame = self._tx_queue.get_nowait()
                    ser.write(frame)
                    ser.flush()
                    sent_any = True
                    # Brief pace only when sending multiple frames back-to-back
                    if not self._tx_queue.empty():
                        time.sleep(0.03)

                # 2. Check incoming responses
                if ser.in_waiting:
                    raw = ser.readline().decode("ascii", errors="ignore").strip()
                    payload = parse_frame(raw)
                    if payload:
                        pong = parse_pong(payload)
                        if pong:
                            self._firmware_version = pong.firmware_version
                            self._arduino_time = pong.arduino_time
                            if self._on_pong:
                                self._on_pong(pong)
                elif not sent_any:
                    time.sleep(0.05)

                # 3. Light heartbeat every 30s to detect silent USB pull & read Arduino clock
                now_m = time.monotonic()
                if now_m - self._last_ping_ts >= 30.0:
                    self._last_ping_ts = now_m
                    ser.write(cmd_ping())
                    ser.flush()

            except (serial.SerialException, OSError):
                self._close_serial()
                self.invalidate_cache()
                self._set_status(False, f"Disconnected ({self._port}) — reconnecting...")
                if self._stop_evt.wait(retry_delay):
                    break
