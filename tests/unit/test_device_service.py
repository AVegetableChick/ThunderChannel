"""Unit tests for DeviceService worker thread and Qt signal flow."""

from __future__ import annotations

import time

import numpy as np
import pytest

from thunderchannel.app import create_application
from thunderchannel.services.device_service import DeviceService


def _pump_until(app, predicate, timeout_s: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_device_service_mock_connect_screenshot_and_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = create_application(["thunderchannel-test"])

    service = DeviceService()
    connections: list[tuple[bool, str, object, str]] = []
    frames: list[tuple[np.ndarray, float, str]] = []
    actions: list[tuple[str, bool, str]] = []

    service.connection_changed.connect(lambda c, s, r, m: connections.append((c, s, r, m)))
    service.screenshot_ready.connect(lambda f, ms, lbl: frames.append((f, ms, lbl)))
    service.action_finished.connect(lambda a, ok, d: actions.append((a, ok, d)))

    try:
        service.connect_mock((360, 640))
        assert _pump_until(app, lambda: len(connections) >= 1 and len(frames) >= 1)
        assert service.is_connected
        assert service.current_resolution == (360, 640)
        assert frames[-1][0].shape == (640, 360, 3)

        service.test_tap(120, 200)
        service.test_swipe(100, 500, 100, 150, 250)
        assert _pump_until(app, lambda: len(actions) >= 2 and len(frames) >= 3)
        assert actions[0][0] == "tap" and actions[0][1] is True
        assert actions[1][0] == "swipe" and actions[1][1] is True

        service.disconnect_device()
        assert _pump_until(app, lambda: not service.is_connected)
    finally:
        service.shutdown()
