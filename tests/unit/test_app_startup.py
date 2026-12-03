"""Headless startup and MainWindow lifecycle tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from thunderchannel.app import bootstrap, create_application, main
from thunderchannel.core.logger import shutdown_logging
from thunderchannel.core.paths import ENV_DATA_DIR
from thunderchannel.ui.main_window import MainWindow


def test_bootstrap_and_main_window_offscreen(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path / "appdata"))

    app = create_application(["thunderchannel-test"])
    try:
        config_manager, log_dir = bootstrap()
        window = MainWindow(config_manager=config_manager, log_dir=log_dir)
        window.resize(1024, 680)
        window.show()
        app.processEvents()

        assert "ThunderChannel" in window.windowTitle()
        assert config_manager.config.app.theme == "dark"

        # Toggle theme and verify persistence
        window.theme_button.click()
        app.processEvents()
        assert config_manager.config.app.theme == "light"

        window.close()
        app.processEvents()
    finally:
        shutdown_logging()

    reloaded = config_manager.__class__(config_path=config_manager.config_path).load()
    assert reloaded.app.theme == "light"
    assert reloaded.app.window_width == 1024
    assert reloaded.app.window_height == 680


def test_main_smoke_test_exits_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path / "smoke_appdata"))

    exit_code = main(["--smoke-test"])
    assert exit_code == 0
    assert (tmp_path / "smoke_appdata" / "config.yaml").exists()
    assert (tmp_path / "smoke_appdata" / "logs" / "thunderchannel.log").exists()
