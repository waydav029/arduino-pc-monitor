"""Unit & integration tests for the modified WAYDAV application (11 approved features)."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from waydav.arduino.protocol import (  # noqa: E402
    cmd_ping,
    cmd_row_clock,
    cmd_row_scroll,
    cmd_row_text,
    cmd_sync,
    parse_frame,
    parse_pong,
)
from waydav.config.persistence import load_config, save_config  # noqa: E402
from waydav.config.settings import (  # noqa: E402
    ACTION_ACTIVE_APP,
    ACTION_BUILD,
    ACTION_CLOCK,
    ACTION_CUSTOM_TEXT,
    ACTION_GIT,
    ACTION_NET_SPEED,
    ACTION_PING,
    ACTION_POMODORO,
    ACTION_RAM,
    ACTION_TEMP,
    ACTION_UPTIME,
    ACTION_UTIL,
    ALL_ACTIONS,
    ALIGN_CENTER,
    AppConfig,
    RowConfig,
)
from waydav.display.row_manager import RowManager  # noqa: E402
from waydav.display.scrolling_engine import DualRowScrollingEngine  # noqa: E402
from waydav.integrations.build_status_service import BuildSnapshot, BuildStatusService  # noqa: E402
from waydav.integrations.git_status_service import GitSnapshot  # noqa: E402
from waydav.integrations.pomodoro_service import PomodoroService  # noqa: E402
from waydav.integrations.system_monitor import SystemSnapshot  # noqa: E402


class TestApprovedFeatureList(unittest.TestCase):
    def test_exact_eleven_features(self):
        self.assertEqual(len(ALL_ACTIONS), 12)
        expected = {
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
        }
        self.assertEqual(set(ALL_ACTIONS), expected)

    def test_legacy_removed_actions_migrate_safely(self):
        legacy = {
            "com_port": "COM9",
            "row1": {"action": "finals_stats", "rotate_actions": ["finals_stats", "ram_usage", "media"]},
            "row2": {"action": "ai_agent"},
            "finals": {"kills": 5},
            "agent": {"enabled": True},
            "media": {"enabled": True},
        }
        cfg = AppConfig.from_dict(legacy)
        self.assertEqual(cfg.com_port, "COM9")
        self.assertIn(cfg.row1.action, ALL_ACTIONS)
        self.assertIn(cfg.row2.action, ALL_ACTIONS)
        self.assertEqual(cfg.row1.rotate_actions, [ACTION_RAM])
        # Removed sections are not re-serialized
        d = cfg.to_dict()
        self.assertNotIn("finals", d)
        self.assertNotIn("agent", d)
        self.assertNotIn("media", d)


class TestProtocol(unittest.TestCase):
    def test_checksum_roundtrip(self):
        for frame in (
            cmd_ping(),
            cmd_sync(datetime(2026, 12, 25, 0, 23, 21)),
            cmd_row_text(0, "CPU:62C GPU:50C", ALIGN_CENTER),
            cmd_row_scroll(1, "Antigravity: Independent Two-Row LCD Control", 300, 3),
            cmd_row_clock(0, is_24h=False, show_seconds=True, show_ampm=True),
        ):
            line = frame.decode("ascii").strip()
            self.assertIsNotNone(parse_frame(line))
            bad = line[:-1] + ("0" if line[-1] != "0" else "1")
            self.assertIsNone(parse_frame(bad))

    def test_parse_pong(self):
        p = parse_pong("PONG|1.0|1|3|00:23:21|1")
        self.assertIsNotNone(p)
        assert p is not None
        self.assertTrue(p.synced)


class TestAllElevenRowRenderers(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 25, 22, 45, 32)
        self.r0 = RowManager(0)
        self.r1 = RowManager(1)
        self.sys = SystemSnapshot(
            cpu_temp_c=64.0,
            gpu_temp_c=50.0,
            cpu_util_pct=28.0,
            gpu_util_pct=12.0,
            ram_pct=42.0,
            ram_used_gb=6.7,
            ram_total_gb=16.0,
            down_bps=1.5 * 1024 * 1024,
            up_bps=240 * 1024,
            ping_ms=23,
            active_app="Code",
            active_title="main.py - clockarduino",
            uptime_sec=3 * 3600 + 14 * 60,
        )
        self.git = GitSnapshot(True, "C:/repo", "main", modified=2, untracked=1)
        self.bld = BuildSnapshot("pass", "WAYDAV", "OK")
        self.pomo = PomodoroService(25, 5, 15, 4).get_snapshot()

    def test_every_feature_renders_cleanly(self):
        cases = [
            (ACTION_TEMP, "CPU:64C GPU:50C"),
            (ACTION_UTIL, "CPU:28% GPU:12%"),
            (ACTION_RAM, "RAM 42% 6.7/16G"),
            (ACTION_NET_SPEED, "D:1.5M U:240K"),
            (ACTION_PING, "Ping: 23ms"),
            (ACTION_ACTIVE_APP, "App: Code"),
            (ACTION_GIT, "Git:main *2 +1"),
            (ACTION_BUILD, "Build: PASS WAYDAV"),
            (ACTION_POMODORO, "Work 25:00 II"),
            (ACTION_UPTIME, "Up: 03h 14m"),
            (ACTION_CLOCK, "10:45:32 PM"),
        ]
        s_custom = self.r0.resolve(
            RowConfig(action=ACTION_CUSTOM_TEXT, custom_text="HELLO WAYDAV!"),
            self.now,
            self.sys,
            self.git,
            self.bld,
            self.pomo,
        )
        self.assertEqual(s_custom.text, "HELLO WAYDAV!")
        self.assertEqual(s_custom.mode, "text")

        s_scroll = self.r0.resolve(
            RowConfig(action=ACTION_CUSTOM_TEXT, custom_text="ANY LONG CUSTOM TEXT MESSAGE"),
            self.now,
            self.sys,
            self.git,
            self.bld,
            self.pomo,
        )
        self.assertEqual(s_scroll.mode, "scroll")

        for action, expected in cases:
            s = self.r0.resolve(
                RowConfig(action=action),
                self.now,
                self.sys,
                self.git,
                self.bld,
                self.pomo,
            )
            self.assertEqual(s.text, expected, f"Mismatch for {action}")

    def test_independent_auto_rotation(self):
        cfg0 = RowConfig(
            action=ACTION_TEMP,
            rotate_enabled=True,
            rotate_interval_sec=5,
            rotate_actions=[ACTION_TEMP, ACTION_UTIL, ACTION_RAM],
        )
        cfg1 = RowConfig(
            action=ACTION_CLOCK,
            rotate_enabled=False,
        )
        t0 = 100.0
        s0_a = self.r0.resolve(cfg0, self.now, self.sys, self.git, self.bld, self.pomo, now_mono=t0)
        s1_a = self.r1.resolve(cfg1, self.now, self.sys, self.git, self.bld, self.pomo, now_mono=t0)
        self.assertEqual(s0_a.active_action, ACTION_TEMP)
        self.assertEqual(s1_a.active_action, ACTION_CLOCK)

        s0_b = self.r0.resolve(cfg0, self.now, self.sys, self.git, self.bld, self.pomo, now_mono=t0 + 5.1)
        s1_b = self.r1.resolve(cfg1, self.now, self.sys, self.git, self.bld, self.pomo, now_mono=t0 + 5.1)
        self.assertEqual(s0_b.active_action, ACTION_UTIL)
        self.assertEqual(s1_b.active_action, ACTION_CLOCK)

        s0_c = self.r0.resolve(cfg0, self.now, self.sys, self.git, self.bld, self.pomo, now_mono=t0 + 10.2)
        self.assertEqual(s0_c.active_action, ACTION_RAM)

    def test_scrolling_and_persistence(self):
        eng = DualRowScrollingEngine()
        eng.update_row(0, "Code: A Very Long Window Title Here", speed_ms=100, gap=2)
        eng.update_row(1, "10:45:32 PM", speed_ms=100, gap=2)
        t0 = time.monotonic()
        eng.rows[0].last_step = t0
        self.assertEqual(eng.tick(t0 + 0.15), (True, False))

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            cfg = AppConfig()
            cfg.row1.action = ACTION_GIT
            cfg.row1.rotate_enabled = True
            cfg.row1.rotate_actions = [ACTION_GIT, ACTION_BUILD]
            cfg.row2.action = ACTION_POMODORO
            cfg.system.ping_host = "8.8.8.8"
            save_config(cfg, p)
            loaded = load_config(p)
            self.assertEqual(loaded.row1.rotate_actions, [ACTION_GIT, ACTION_BUILD])
            self.assertEqual(loaded.row2.action, ACTION_POMODORO)
            self.assertEqual(loaded.system.ping_host, "8.8.8.8")


class TestProductivityServices(unittest.TestCase):
    def test_pomodoro_lifecycle(self):
        p = PomodoroService(work_minutes=1, short_break_minutes=1, long_break_minutes=2, sessions_before_long=2)
        p.start()
        t0 = time.monotonic()
        p._last_tick = t0
        s = p.tick(t0 + 60.5)
        self.assertEqual(s.phase, "short_break")
        self.assertEqual(s.completed_sessions, 1)
        p.skip_phase()
        self.assertEqual(p.get_snapshot().phase, "work")
        p.reset()
        self.assertFalse(p.get_snapshot().running)
        self.assertEqual(p.get_snapshot().remaining_sec, 60)

    def test_build_status_file_and_manual(self):
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "build.json"
            fp.write_text(json.dumps({"status": "fail", "label": "UI"}))
            svc = BuildStatusService(str(fp))
            s = svc.poll(force=True)
            self.assertEqual(s.status, "fail")
            self.assertEqual(s.short_text("Build: "), "Build: FAIL UI")
            svc.set_manual("pass", "CI")
            self.assertEqual(svc.get_snapshot().short_text("Build: "), "Build: PASS CI")


if __name__ == "__main__":
    unittest.main(verbosity=2)
