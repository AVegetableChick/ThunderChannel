"""Application directory and bundled resource path helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from thunderchannel import APP_NAME

ENV_DATA_DIR = "THUNDERCHANNEL_DATA_DIR"


def get_bundle_root() -> Path:
    """Return the root directory for bundled read-only resources."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


def get_default_config_path() -> Path:
    """Return path to the bundled default configuration YAML."""
    return get_bundle_root() / "configs" / "defaults.yaml"


def get_bundled_templates_config_path() -> Path:
    """Return path to the bundled template registry YAML."""
    return get_bundle_root() / "configs" / "templates.yaml"


def get_bundled_templates_dir() -> Path:
    """Return path to the bundled read-only template images directory."""
    return get_bundle_root() / "assets" / "templates"


def get_bundled_screens_config_path() -> Path:
    """Return path to the bundled screen detection rules YAML."""
    return get_bundle_root() / "configs" / "screens.yaml"


def get_user_data_dir() -> Path:
    """Return the writable per-user application data directory.

    Uses ``THUNDERCHANNEL_DATA_DIR`` when set (useful for tests/isolation).
    Otherwise uses ``%LOCALAPPDATA%/ThunderChannel`` on Windows and
    ``~/.local/share/ThunderChannel`` on other platforms.
    """
    override = os.environ.get(ENV_DATA_DIR)
    if override:
        return Path(override).expanduser().resolve()

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APP_NAME
        return Path.home() / "AppData" / "Local" / APP_NAME

    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        return Path(xdg_data_home) / APP_NAME
    return Path.home() / ".local" / "share" / APP_NAME


def get_config_file_path(data_dir: Path | None = None) -> Path:
    """Return path to the user's persisted configuration file."""
    base = data_dir if data_dir is not None else get_user_data_dir()
    return base / "config.yaml"


def get_logs_dir(data_dir: Path | None = None) -> Path:
    """Return path to the writable logs directory."""
    base = data_dir if data_dir is not None else get_user_data_dir()
    return base / "logs"


def get_error_captures_dir(data_dir: Path | None = None) -> Path:
    """Return path to the error screenshot capture directory."""
    base = data_dir if data_dir is not None else get_user_data_dir()
    return base / "error_captures"


def get_user_templates_dir(data_dir: Path | None = None) -> Path:
    """Return path to the user-captured templates directory."""
    base = data_dir if data_dir is not None else get_user_data_dir()
    return base / "templates"


def ensure_user_directories(data_dir: Path | None = None) -> Path:
    """Ensure writable user data subdirectories exist and return the root."""
    base = data_dir if data_dir is not None else get_user_data_dir()
    for path in (
        base,
        get_logs_dir(base),
        get_error_captures_dir(base),
        get_user_templates_dir(base),
    ):
        path.mkdir(parents=True, exist_ok=True)
    return base
