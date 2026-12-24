"""Persistent JSON configuration storage stored outside the executable."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Tuple

from .settings import AppConfig


def get_app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    path = Path(base) / "WAYDAV"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_config_path() -> Path:
    return get_app_data_dir() / "config.json"


def get_default_build_status_path() -> Path:
    return get_app_data_dir() / "build_status.json"


def load_config(path: Path | None = None) -> AppConfig:
    target = path or get_config_path()
    if not target.exists():
        cfg = AppConfig()
        save_config(cfg, target)
        return cfg
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Root config must be a JSON object")
        return AppConfig.from_dict(raw)
    except Exception:
        try:
            backup = target.with_suffix(".corrupt.json")
            target.replace(backup)
        except OSError:
            pass
        return AppConfig()


def save_config(cfg: AppConfig, path: Path | None = None) -> None:
    target = path or get_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(cfg.to_dict(), indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix="waydav_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def export_config(cfg: AppConfig, dest: Path) -> None:
    dest.write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")


def import_config(src: Path) -> Tuple[AppConfig, str]:
    raw = json.loads(src.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Imported file does not contain a JSON configuration object.")
    return AppConfig.from_dict(raw), f"Imported configuration from {src.name}"
