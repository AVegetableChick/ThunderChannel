"""Unit tests for multi-resolution scaling, letterbox detection, and normalized ROI mapping."""

from __future__ import annotations

import numpy as np
import pytest

from thunderchannel.core.vision import UnreliableResolutionError, map_resolution


def test_exact_and_scaled_resolution_mapping() -> None:
    m1 = map_resolution((720, 1280), (720, 1280))
    assert m1.is_reliable is True
    assert m1.orientation_matched is True
    assert m1.scale_x == pytest.approx(1.0)
    assert m1.scale_y == pytest.approx(1.0)
    assert m1.ref_to_actual_point(360, 640) == (360, 640)

    m2 = map_resolution((1080, 1920), (720, 1280))
    assert m2.is_reliable is True
    assert m2.scale_x == pytest.approx(1.5)
    assert m2.scale_y == pytest.approx(1.5)
    assert m2.ref_to_actual_point(360, 640) == (540, 960)
    assert m2.actual_to_ref_point(540, 960) == (360, 640)
    assert m2.scale_offset((20, -10)) == (30, -15)
    assert m2.compute_tap_point((540, 960), (20, -10)) == (570, 945)


def test_orientation_mismatch_refuses_click() -> None:
    m = map_resolution((1280, 720), (720, 1280))
    assert m.orientation_matched is False
    assert m.is_reliable is False
    assert "方向不匹配" in m.reason
    assert m.compute_tap_point((400, 300)) is None
    with pytest.raises(UnreliableResolutionError):
        m.ref_to_actual_point(360, 640)


def test_incompatible_aspect_ratio_refuses_click() -> None:
    # 720x1600 filled with non-black content deviates 20% from 720x1280
    frame = np.full((1600, 720, 3), 64, dtype=np.uint8)
    m = map_resolution((720, 1600), (720, 1280), frame=frame)
    assert m.orientation_matched is True
    assert m.is_reliable is False
    assert "宽高比不兼容" in m.reason
    assert m.compute_tap_point((360, 800)) is None
    with pytest.raises(UnreliableResolutionError):
        m.ref_to_actual_point(360, 640)


def test_letterbox_black_bars_detected_and_compensated() -> None:
    # 720x1440 frame with 80px black bars top and bottom, active 720x1280 viewport
    frame = np.zeros((1440, 720, 3), dtype=np.uint8)
    frame[80:1360, :, :] = 90

    m = map_resolution((720, 1440), (720, 1280), frame=frame)
    assert m.is_reliable is True
    assert m.viewport == (0, 80, 720, 1280)
    assert m.scale_x == pytest.approx(1.0)
    assert m.scale_y == pytest.approx(1.0)
    assert m.ref_to_actual_point(360, 640) == (360, 720)
    assert m.roi_to_pixels((0.0, 0.0, 1.0, 1.0)) == (0, 80, 720, 1280)


def test_roi_roundtrip_and_validation() -> None:
    m = map_resolution((720, 1280), (720, 1280))
    px = m.roi_to_pixels((0.25, 0.5, 0.75, 1.0))
    assert px == (180, 640, 360, 640)

    roi_back = m.pixels_to_roi(*px)
    assert roi_back == pytest.approx((0.25, 0.5, 0.75, 1.0), abs=1e-3)

    with pytest.raises(ValueError):
        m.roi_to_pixels((0.8, 0.2, 0.4, 0.9))
