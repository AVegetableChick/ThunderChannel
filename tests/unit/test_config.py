"""Unit tests for configuration models and ConfigManager."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from thunderchannel.core.config import AppConfig, ConfigManager


def test_load_creates_default_config_when_missing(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    manager = ConfigManager(config_path=cfg_path)

    cfg = manager.load()

    assert cfg_path.exists()
    assert isinstance(cfg, AppConfig)
    assert cfg.app.theme == "dark"
    assert cfg.device.reference_resolution == (720, 1280)
    assert cfg.dungeon.auto_buy_stamina is False
    assert cfg.dungeon.auto_revive is False
    assert cfg.rewards.requires_user_confirmation is True


def test_partial_config_merges_with_defaults(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        yaml.safe_dump({"app": {"theme": "light"}, "vision": {"default_threshold": 0.9}}),
        encoding="utf-8",
    )

    manager = ConfigManager(config_path=cfg_path)
    cfg = manager.load()

    assert cfg.app.theme == "light"
    assert cfg.app.language == "zh_CN"
    assert cfg.vision.default_threshold == pytest.approx(0.9)
    assert cfg.dungeon.max_consecutive_failures == 3


def test_corrupted_yaml_recovers_safely_with_backup(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("app: [unclosed_bracket\n  invalid: : :", encoding="utf-8")

    manager = ConfigManager(config_path=cfg_path)
    cfg = manager.load()

    assert cfg.app.theme == "dark"
    assert manager.last_recovery_warning is not None
    backups = list(tmp_path.glob("config.yaml.corrupt.*.bak"))
    assert len(backups) == 1
    # Re-loading repaired file should now succeed cleanly without warnings
    second_manager = ConfigManager(config_path=cfg_path)
    second_manager.load()
    assert second_manager.last_recovery_warning is None


def test_invalid_schema_values_trigger_recovery(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        yaml.safe_dump({"vision": {"default_threshold": 1.5}}),
        encoding="utf-8",
    )

    manager = ConfigManager(config_path=cfg_path)
    cfg = manager.load()

    assert cfg.vision.default_threshold == pytest.approx(0.85)
    assert manager.last_recovery_warning is not None


def test_save_export_and_import_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    export_path = tmp_path / "exported.yaml"

    manager = ConfigManager(config_path=cfg_path)
    cfg = manager.load()
    cfg.app.theme = "light"
    cfg.dungeon.max_runs = 15
    manager.save()
    manager.export_config(export_path)

    other_path = tmp_path / "other.yaml"
    other_manager = ConfigManager(config_path=other_path)
    other_manager.load()
    imported = other_manager.import_config(export_path)

    assert imported.app.theme == "light"
    assert imported.dungeon.max_runs == 15

    bad_import = tmp_path / "bad.yaml"
    bad_import.write_text("not_a_mapping_string", encoding="utf-8")
    with pytest.raises(ValueError):
        other_manager.import_config(bad_import)
    # Current config remains intact after failed import
    assert other_manager.config.app.theme == "light"
