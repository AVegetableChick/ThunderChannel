"""Unit tests for TemplateSpec validation, Unicode image IO, and OpenCV TemplateMatcher."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from thunderchannel.core.device.mock_device import MockDevice
from thunderchannel.core.vision import (
    TemplateMatcher,
    TemplateSpec,
    read_image_bgr,
    write_image_png,
)


def test_template_spec_validation() -> None:
    spec = TemplateSpec(
        id="dungeon.start_button",
        name="开始战斗按钮",
        category="dungeon",
        image="dungeon/start_button.png",
        threshold=0.88,
        roi=(0.2, 0.3, 0.8, 0.9),
        click_offset=(10, -5),
    )
    assert spec.id == "dungeon.start_button"

    with pytest.raises(ValidationError):
        TemplateSpec(id="../bad", name="x", image="a.png")

    with pytest.raises(ValidationError):
        TemplateSpec(id="ok.id", name="x", image="../escape.png")

    with pytest.raises(ValidationError):
        TemplateSpec(id="ok.id", name="x", image="a.png", roi=(0.7, 0.2, 0.5, 0.9))


def test_unicode_chinese_path_image_io(tmp_path: Path) -> None:
    cn_dir = tmp_path / "中文目录_素材测试"
    img = np.zeros((48, 96, 3), dtype=np.uint8)
    img[:, :] = (40, 120, 210)
    cv2.circle(img, (48, 24), 14, (255, 255, 255), -1)

    saved_path = write_image_png(cn_dir / "开始按钮_模板.png", img)
    assert saved_path.is_file()

    loaded = read_image_bgr(saved_path)
    assert loaded.shape == img.shape
    assert np.array_equal(loaded, img)


def test_template_matcher_multiresolution_and_roi(tmp_path: Path) -> None:
    # Capture template from 720x1280 MockDevice static button (180..540, 520..610)
    dev_ref = MockDevice(resolution=(720, 1280))
    dev_ref.connect()
    frame_720 = dev_ref.screenshot()
    tpl_patch = frame_720[520:610, 180:540].copy()
    tpl_path = write_image_png(tmp_path / "mock" / "start.png", tpl_patch)

    spec = TemplateSpec(
        id="mock.start",
        name="模拟开始",
        category="mock",
        image="mock/start.png",
        threshold=0.90,
        roi=(0.15, 0.35, 0.85, 0.55),
        click_offset=(20, 10),
        reference_resolution=(720, 1280),
        is_mock=True,
    )

    matcher = TemplateMatcher()

    # 1. Exact resolution match (720x1280) -> center (360, 565) + offset (20, 10) = (380, 575)
    res_720 = matcher.match(frame_720, spec, template_source=tpl_path)
    assert res_720.matched is True
    assert res_720.confidence >= 0.98
    assert res_720.center == (360, 565)
    assert res_720.tap_point == (380, 575)

    # 2. Multi-resolution match on 1080x1920 (1.5x) -> center ~(540, 847) + scaled offset (30, 15)
    dev_1080 = MockDevice(resolution=(1080, 1920))
    dev_1080.connect()
    frame_1080 = dev_1080.screenshot()

    res_1080 = matcher.match(frame_1080, spec, template_source=tpl_path)
    assert res_1080.matched is True
    assert res_1080.confidence >= 0.92
    assert res_1080.tap_point is not None
    assert abs(res_1080.tap_point[0] - 570) <= 3
    assert abs(res_1080.tap_point[1] - 862) <= 3

    # 3. ROI excluding the button should NOT match
    wrong_roi_spec = spec.model_copy(update={"roi": (0.0, 0.75, 1.0, 0.98)})
    res_miss = matcher.match(frame_720, wrong_roi_spec, template_source=tpl_path)
    assert res_miss.matched is False
    assert res_miss.tap_point is None

    # 4. Alternative methods (SQDIFF_NORMED + grayscale)
    sq_spec = spec.model_copy(update={"method": "TM_SQDIFF_NORMED", "grayscale": True})
    res_sq = matcher.match(frame_720, sq_spec, template_source=tpl_path)
    assert res_sq.matched is True
    assert res_sq.confidence >= 0.98


def test_template_matcher_refuses_incompatible_resolution(tmp_path: Path) -> None:
    tpl_patch = np.full((40, 80, 3), 180, dtype=np.uint8)
    cv2.rectangle(tpl_patch, (10, 10), (70, 30), (20, 40, 200), -1)
    tpl_path = write_image_png(tmp_path / "btn.png", tpl_patch)

    spec = TemplateSpec(
        id="test.btn",
        name="按钮",
        image="btn.png",
        threshold=0.80,
        reference_resolution=(720, 1280),
    )

    # Landscape frame (orientation mismatch)
    landscape = np.full((720, 1280, 3), 50, dtype=np.uint8)
    landscape[100:140, 200:280] = tpl_patch

    matcher = TemplateMatcher()
    res = matcher.match(landscape, spec, template_source=tpl_path)
    assert res.matched is False
    assert res.reliable_mapping is False
    assert res.tap_point is None

    # Stretched portrait frame (720x1650 non-black)
    tall = np.full((1650, 720, 3), 50, dtype=np.uint8)
    tall[200:240, 200:280] = tpl_patch
    res_tall = matcher.match(tall, spec, template_source=tpl_path)
    assert res_tall.matched is False
    assert res_tall.reliable_mapping is False
    assert res_tall.tap_point is None
