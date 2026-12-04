"""Headless GUI tests for TemplatePage crop, save, match test, and screen detection."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from thunderchannel.app import bootstrap, create_application
from thunderchannel.core.logger import shutdown_logging
from thunderchannel.core.paths import ENV_DATA_DIR
from thunderchannel.services.device_service import DeviceService
from thunderchannel.ui.pages.template_page import TemplatePage


def _pump_until(app, predicate, timeout_s: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_template_page_crop_save_and_match_workflow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path / "appdata"))

    app = create_application(["thunderchannel-tpl-test"])
    config_manager, _log_dir = bootstrap()
    device_service = DeviceService()

    try:
        page = TemplatePage(config_manager=config_manager, device_service=device_service)
        page.resize(980, 680)
        page.show()
        app.processEvents()

        # Connect MockDevice and grab screenshot into TemplatePage
        device_service.connect_mock((720, 1280))
        assert _pump_until(app, lambda: page.canvas.frame is not None)
        assert page.canvas.image_size == (720, 1280)

        # Simulate cropping MOCK START BTN at (180, 520, 360, 90)
        page.canvas.set_crop_rect((180, 520, 360, 90))
        page._on_canvas_crop_selected(180, 520, 360, 90)
        page._set_roi_around_crop()

        page.id_edit.setText("mock.start_btn")
        page.name_edit.setText("模拟开始按钮")
        page.category_combo.setCurrentText("mock")
        page.threshold_spin.setValue(0.90)
        page.offset_x_spin.setValue(10)
        page.offset_y_spin.setValue(-5)

        assert page.save_current_template() is True
        assert page.template_table.rowCount() == 1

        # Test single template match and verify visual overlays + tap coordinates
        res = page.run_single_match_test()
        assert res is not None
        assert res.matched is True
        assert res.confidence >= 0.98
        assert res.tap_point == (370, 560)
        assert len(page.canvas._match_overlays) == 1

        # Test full screen evaluation
        screen_res = page.run_full_screen_test()
        assert screen_res is not None
        assert screen_res.screen_id == "UNKNOWN"
        assert "mock.start_btn" in page.match_result_label.text()

        # Delete user template cleanly
        assert page.delete_template_by_id("mock.start_btn") is True
        assert page.template_table.rowCount() == 0

        page.close()
        app.processEvents()
    finally:
        device_service.shutdown()
        shutdown_logging()
