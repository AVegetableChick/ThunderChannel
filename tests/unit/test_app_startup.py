"""Headless startup, 6-page navigation, Mock preview, crop handoff, and settings tests."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from thunderchannel.app import bootstrap, create_application, main
from thunderchannel.core.logger import shutdown_logging
from thunderchannel.core.paths import ENV_DATA_DIR
from thunderchannel.services.device_service import DeviceService
from thunderchannel.services.log_service import QtLogBridge
from thunderchannel.services.task_service import TaskService
from thunderchannel.ui.main_window import MainWindow


def _pump_until(app, predicate, timeout_s: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_main_window_navigation_mock_preview_and_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path / "appdata"))

    app = create_application(["thunderchannel-test"])
    config_manager, log_dir = bootstrap()
    log_bridge = QtLogBridge()
    log_bridge.attach()
    device_service = DeviceService()
    task_service = TaskService(device_service)

    try:
        window = MainWindow(
            config_manager=config_manager,
            device_service=device_service,
            task_service=task_service,
            log_bridge=log_bridge,
            log_dir=log_dir,
        )
        window.resize(1120, 720)
        window.show()
        app.processEvents()

        assert "ThunderChannel" in window.windowTitle()
        assert window.pages_stack.count() == 6
        assert window.pages_stack.currentWidget() is window.dashboard_page
        assert window.start_task_btn.isEnabled() is True
        assert window.stop_task_btn.isEnabled() is False

        # Switch to DevicePage (index 1), connect MockDevice, and verify Dashboard & Preview update
        window.nav_buttons[1].click()
        app.processEvents()
        window.device_page.connect_mock_btn.click()
        assert _pump_until(
            app,
            lambda: device_service.is_connected and window.preview_panel.save_btn.isEnabled(),
        )
        assert "Mock 演示" in window.connection_badge.text()
        assert "Mock:" in window.dashboard_page.device_val.text()

        # Verify DungeonPage (index 2) saves config cleanly
        window.nav_buttons[2].click()
        app.processEvents()
        assert window.pages_stack.currentWidget() is window.dungeon_page
        window.dungeon_page.max_fail_spin.setValue(4)
        window.dungeon_page.dry_run_chk.setChecked(True)
        assert window.dungeon_page.save_to_config() is True

        # Verify PreviewPanel "送至裁剪" jumps to TemplatePage (index 3)
        window.preview_panel.crop_btn.click()
        app.processEvents()
        assert window.pages_stack.currentWidget() is window.template_page
        assert window.template_page.canvas.image_size == (720, 1280)

        # Switch to SettingsPage (index 5), change theme & interval, save
        window.nav_buttons[5].click()
        app.processEvents()
        assert window.pages_stack.currentWidget() is window.settings_page

        light_idx = window.settings_page.theme_combo.findData("light")
        window.settings_page.theme_combo.setCurrentIndex(light_idx)
        window.settings_page.interval_spin.setValue(0.6)
        window.settings_page.save_and_apply()
        app.processEvents()

        # Switch to LogPage (index 4) and verify logs were forwarded by QtLogBridge
        window.nav_buttons[4].click()
        app.processEvents()
        assert "全局设置已更新" in window.log_page.text_edit.toPlainText()

        window.close()
        app.processEvents()
    finally:
        task_service.shutdown()
        device_service.shutdown()
        log_bridge.detach()
        shutdown_logging()

    reloaded = config_manager.__class__(config_path=config_manager.config_path).load()
    assert reloaded.app.theme == "light"
    assert reloaded.device.screenshot_interval == pytest.approx(0.6)
    assert reloaded.dungeon.max_consecutive_failures == 4
    assert reloaded.dungeon.dry_run is True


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
