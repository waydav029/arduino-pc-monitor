# WAYDAV — Smart Arduino LCD Control Center

A lightweight Windows desktop application and companion Arduino Uno firmware for a 16×2 I2C LCD where **Row 1 and Row 2 are completely independently configurable**, each with optional **automatic rotation**.

## Features (12)

Both Row 1 and Row 2 support any of these 12 features individually or inside an independent auto-rotation cycle:

0. **Custom Text** — Any arbitrary text you type (up to 128 chars), static up to 16 chars and auto-scrolling beyond 16 chars, live editing & persistent.
1. **CPU/GPU Temperature** — GPU via `nvidia-smi`; CPU via Windows Thermal Zone counters when exposed (`CPU:64C GPU:50C`).
2. **CPU/GPU Utilization** — `psutil` + `nvidia-smi` (`CPU:28% GPU:12%`).
3. **RAM Usage** — Compact GB or percentage format (`RAM 42% 6.7/16G`).
4. **Download/Upload Speed** — Live delta throughput (`D:1.5M U:240K`).
5. **Ping** — Non-blocking TCP latency to configurable host/port (`Ping: 23ms`).
6. **Active Application** — Foreground Win32 app name (optional window title with auto-scroll).
7. **Git Status** — Branch + modified/untracked/ahead/behind counters for a configured repo (`Git:main *2 +1`).
8. **Build Status** — Watches `%APPDATA%\WAYDAV\build_status.json` (`{"status":"pass","label":"WAYDAV"}`) plus quick manual Idle/Running/Pass/Fail toggles.
9. **Pomodoro Timer** — Interactive Start/Pause, Skip Phase, and Reset controls with configurable focus/break durations (`Work 24:59`).
10. **Windows Uptime** — Elapsed time since boot (`Up: 03h 14m`).
11. **Digital Clock** — Synced once from Windows time and maintained locally on the Arduino (12h/24h, optional seconds & AM/PM).

Removed features (Custom Text, THE FINALS Statistics, AI Agent Status, Currently Playing Media, and the `winrt` dependency) have been fully removed from code, UI, settings, config, and packaging.

## Existing Infrastructure Preserved

- `clockarduino.ino` (unchanged — independent rows, local clock, XOR checksum, non-blocking scrolling, diff writes)
- `waydav/arduino/protocol.py` & `connection_manager.py` (single-owner serial port, auto-reconnect, one-time clock sync)
- `waydav/display/scrolling_engine.py` & `fallback_manager.py`
- `waydav/integrations/clock_service.py`
- `waydav/ui/theme.py` & `lcd_preview.py`
- `waydav/utils/icons.py`, `single_instance.py`, & `startup.py`
- `main.py`
- Backups stored in `backups/v1_pre_cleanup/` and `backups/*.orig`.

## Running & Building

- **Standalone EXE:** `dist\WAYDAV.exe` (config stored externally at `%APPDATA%\WAYDAV\config.json`).
- **From Source:**
  ```powershell
  pip install PySide6-Essentials pyserial psutil
  python main.py
  ```
- **Run Tests:**
  ```powershell
  python tests/test_waydav.py
  ```
- **Rebuild EXE:**
  ```powershell
  python build_exe.py
  ```

## Notes
- Serial port defaults to `COM14` (your connected USB-SERIAL CH340 Arduino Uno) and is fully configurable for `COM9` or any other port in **Settings**.
- Any legacy `finals_stats`, `ai_agent`, `media`, or `custom_text` entries in an old `config.json` automatically migrate to valid approved actions without crashing.
