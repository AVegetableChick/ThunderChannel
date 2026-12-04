"""Unit tests for MockDevice."""

from __future__ import annotations

import numpy as np
import pytest

from thunderchannel.core.device import DeviceConnectionError, MockDevice


def test_mock_device_lifecycle_and_diagnostic_frames() -> None:
    dev = MockDevice(resolution=(540, 960))
    assert not dev.is_connected()

    with pytest.raises(DeviceConnectionError):
        dev.screenshot()

    dev.connect()
    assert dev.is_connected()
    assert dev.get_resolution() == (540, 960)

    dev.tap(120, 340)
    dev.swipe(100, 700, 100, 200, duration_ms=250)
    dev.keyevent("KEYCODE_BACK")
    assert [ev.kind for ev in dev.events] == ["tap", "swipe", "keyevent"]

    frame = dev.screenshot()
    assert isinstance(frame, np.ndarray)
    assert frame.shape == (960, 540, 3)
    assert frame.dtype == np.uint8

    dev.simulate_disconnect()
    assert not dev.is_connected()
    with pytest.raises(DeviceConnectionError):
        dev.tap(10, 10)


def test_mock_device_preset_frames_cycle() -> None:
    f1 = np.zeros((100, 80, 3), dtype=np.uint8)
    f2 = np.full((100, 80, 3), 255, dtype=np.uint8)
    dev = MockDevice(resolution=(80, 100), frames=[f1, f2])
    dev.connect()

    assert int(dev.screenshot().mean()) == 0
    assert int(dev.screenshot().mean()) == 255
    assert int(dev.screenshot().mean()) == 0
