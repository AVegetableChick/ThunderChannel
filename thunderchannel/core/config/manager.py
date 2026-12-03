"""YAML configuration loader, validator, recovery, and atomic writer."""

from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from thunderchannel.core.config.models import AppConfig
from thunderchannel.core.logger import get_logger
from thunderchannel.core.paths import (
    ensure_user_directories,
    get_config_file_path,
    get_default_config_path,
)

_logger = get_logger("config")


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``."""
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _read_yaml_mapping(path: Path) -> dict[str, Any]:
    """Read a YAML file and ensure the top-level value is a mapping."""
    raw_text = path.read_text(encoding="utf-8")
    if not raw_text.strip():
        return {}
    data = yaml.safe_load(raw_text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping at root of {path}, got {type(data).__name__}")
    return data


def _atomic_write_yaml(target: Path, payload: dict[str, Any]) -> None:
    """Write ``payload`` as YAML atomically using a temp file and os.replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    rendered = yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(rendered)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


class ConfigManager:
    """Manage loading, validating, persisting, and importing AppConfig."""

    def __init__(
        self,
        config_path: Path | None = None,
        defaults_path: Path | None = None,
    ) -> None:
        if config_path is None:
            ensure_user_directories()
            self.config_path = get_config_file_path()
        else:
            self.config_path = Path(config_path)
            self.config_path.parent.mkdir(parents=True, exist_ok=True)

        self.defaults_path = (
            Path(defaults_path) if defaults_path is not None else get_default_config_path()
        )
        self.last_recovery_warning: str | None = None
        self._config: AppConfig = AppConfig()

    @property
    def config(self) -> AppConfig:
        """Return the currently loaded configuration instance."""
        return self._config

    def _load_defaults_dict(self) -> dict[str, Any]:
        if self.defaults_path.exists():
            try:
                return _read_yaml_mapping(self.defaults_path)
            except (OSError, yaml.YAMLError, ValueError) as exc:
                _logger.warning("Failed to read defaults %s: %s", self.defaults_path, exc)
        return {}

    def _backup_corrupt_file(self) -> Path | None:
        if not self.config_path.exists():
            return None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_path = self.config_path.with_name(f"{self.config_path.name}.corrupt.{stamp}.bak")
        shutil.copy2(self.config_path, backup_path)
        return backup_path

    def load(self) -> AppConfig:
        """Load user config merged with defaults; recover safely if corrupted."""
        self.last_recovery_warning = None
        defaults_data = self._load_defaults_dict()

        if not self.config_path.exists():
            self._config = AppConfig.model_validate(defaults_data)
            self.save(self._config)
            return self._config

        try:
            user_data = _read_yaml_mapping(self.config_path)
            merged = _deep_merge(defaults_data, user_data)
            self._config = AppConfig.model_validate(merged)
            return self._config
        except (OSError, yaml.YAMLError, ValueError, ValidationError) as exc:
            backup_path = self._backup_corrupt_file()
            message = (
                f"Configuration file {self.config_path} was invalid ({exc}). "
                f"Restored defaults"
                + (f" and backed up corrupt file to {backup_path}." if backup_path else ".")
            )
            self.last_recovery_warning = message
            _logger.warning("%s", message)
            self._config = AppConfig.model_validate(defaults_data)
            self.save(self._config)
            return self._config

    def save(self, config: AppConfig | None = None) -> Path:
        """Persist the given (or current) configuration atomically."""
        if config is not None:
            self._config = config
        payload = self._config.model_dump(mode="json")
        _atomic_write_yaml(self.config_path, payload)
        return self.config_path

    def export_config(self, destination: Path) -> Path:
        """Export the current configuration to ``destination`` atomically."""
        dest = Path(destination)
        payload = self._config.model_dump(mode="json")
        _atomic_write_yaml(dest, payload)
        return dest

    def import_config(self, source: Path) -> AppConfig:
        """Validate and apply a configuration file imported from ``source``."""
        src = Path(source)
        if not src.exists():
            raise FileNotFoundError(f"Config import source not found: {src}")
        defaults_data = self._load_defaults_dict()
        imported_data = _read_yaml_mapping(src)
        merged = _deep_merge(defaults_data, imported_data)
        validated = AppConfig.model_validate(merged)
        self._config = validated
        self.save(self._config)
        return self._config
