"""Unit tests for TemplateRegistry CRUD/ZIP bundles and ScreenDetector priority rules."""

from __future__ import annotations

import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from thunderchannel.core.vision import (
    ConsecutiveScreenTracker,
    ScreenDetector,
    ScreenRule,
    TemplateRegistry,
    TemplateSpec,
)


def _make_distinct_patch(seed_color: tuple[int, int, int], label: str) -> np.ndarray:
    patch = np.full((56, 140, 3), seed_color, dtype=np.uint8)
    cv2.rectangle(patch, (4, 4), (135, 51), (245, 245, 245), 2)
    cv2.putText(patch, label, (14, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    return patch


def test_template_registry_crud_and_zip_bundle(tmp_path: Path) -> None:
    user_dir = tmp_path / "user_templates"
    bundled_cfg = tmp_path / "bundled_templates.yaml"
    bundled_imgs = tmp_path / "bundled_imgs"
    bundled_cfg.write_text("version: 1\ntemplates: []\n", encoding="utf-8")

    reg = TemplateRegistry(
        user_templates_dir=user_dir,
        bundled_config_path=bundled_cfg,
        bundled_images_dir=bundled_imgs,
    )
    assert reg.list_templates() == []

    patch = _make_distinct_patch((40, 100, 180), "START")
    spec = TemplateSpec(
        id="dungeon.start",
        name="开始战斗",
        category="dungeon",
        image="dungeon/start.png",
        threshold=0.88,
        roi=(0.1, 0.4, 0.9, 0.9),
    )
    reg.save_user_template(spec, image_bgr=patch)

    assert len(reg.list_templates()) == 1
    assert len(reg.list_templates(category="dungeon")) == 1
    assert reg.list_templates(category="rewards") == []
    assert (user_dir / "dungeon" / "start.png").is_file()

    # Metadata-only update without passing image_bgr
    updated_spec = spec.model_copy(update={"threshold": 0.92})
    reg.save_user_template(updated_spec)
    assert reg.get("dungeon.start") is not None
    assert reg.get("dungeon.start").threshold == pytest.approx(0.92)  # type: ignore[union-attr]

    # Export to ZIP and import into a second clean registry
    bundle_zip = tmp_path / "export_pack.zip"
    exported = reg.export_bundle(bundle_zip)
    assert exported == 1
    assert bundle_zip.is_file()

    reg2 = TemplateRegistry(
        user_templates_dir=tmp_path / "user_templates_2",
        bundled_config_path=bundled_cfg,
        bundled_images_dir=bundled_imgs,
    )
    imported = reg2.import_bundle(bundle_zip)
    assert imported == 1
    loaded_spec = reg2.get("dungeon.start")
    assert loaded_spec is not None
    assert loaded_spec.threshold == pytest.approx(0.92)
    assert reg2.load_template_image("dungeon.start").shape == patch.shape

    # Delete user template and verify image cleanup
    assert reg.delete_user_template("dungeon.start") is True
    assert reg.get("dungeon.start") is None
    assert not (user_dir / "dungeon" / "start.png").exists()


def test_registry_import_rejects_missing_manifest(tmp_path: Path) -> None:
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("random.txt", "hello")

    reg = TemplateRegistry(user_templates_dir=tmp_path / "u")
    with pytest.raises(ValueError, match="templates.yaml"):
        reg.import_bundle(bad_zip)


def test_screen_detector_priority_and_combinators(tmp_path: Path) -> None:
    reg = TemplateRegistry(
        user_templates_dir=tmp_path / "tpls",
        bundled_config_path=tmp_path / "none.yaml",
        bundled_images_dir=tmp_path / "none_imgs",
    )

    patch_ready = _make_distinct_patch((35, 90, 175), "READY")
    patch_popup = _make_distinct_patch((180, 50, 50), "NO_STAMINA")

    reg.save_user_template(
        TemplateSpec(
            id="dungeon.ready_banner",
            name="准备横幅",
            category="dungeon",
            image="dungeon/ready_banner.png",
            threshold=0.90,
        ),
        image_bgr=patch_ready,
    )
    reg.save_user_template(
        TemplateSpec(
            id="popup.stamina",
            name="体力不足弹窗",
            category="common",
            image="common/stamina.png",
            threshold=0.90,
        ),
        image_bgr=patch_popup,
    )

    rules = [
        ScreenRule(
            screen_id="DUNGEON_READY",
            name="副本准备界面",
            priority=40,
            all_of=["dungeon.ready_banner"],
            none_of=["popup.stamina"],
        ),
        ScreenRule(
            screen_id="STAMINA_INSUFFICIENT",
            name="体力不足弹窗",
            priority=100,
            any_of=["popup.stamina"],
        ),
    ]
    detector = ScreenDetector(registry=reg, rules=rules)

    # 1. Blank frame -> UNKNOWN
    blank = np.full((1280, 720, 3), 25, dtype=np.uint8)
    r_unknown = detector.detect(blank)
    assert r_unknown.screen_id == "UNKNOWN"

    # 2. Only DUNGEON_READY banner on screen -> DUNGEON_READY
    frame_ready = blank.copy()
    frame_ready[200:256, 100:240] = patch_ready
    r_ready = detector.detect(frame_ready)
    assert r_ready.screen_id == "DUNGEON_READY"
    assert "dungeon.ready_banner" in r_ready.matched_templates

    # 3. Blocking popup appears over DUNGEON_READY -> STAMINA_INSUFFICIENT wins by priority & none_of
    frame_popup = frame_ready.copy()
    frame_popup[560:616, 280:420] = patch_popup
    r_popup = detector.detect(frame_popup)
    assert r_popup.screen_id == "STAMINA_INSUFFICIENT"
    assert r_popup.confidence >= 0.95


def test_consecutive_screen_tracker() -> None:
    tracker = ConsecutiveScreenTracker(confirm_frames=2, initial_screen="UNKNOWN")
    assert tracker.update("DUNGEON_READY") == "UNKNOWN"
    assert tracker.update("DUNGEON_READY") == "DUNGEON_READY"
    # Single noisy frame does not flip confirmed screen
    assert tracker.update("UNKNOWN") == "DUNGEON_READY"
    assert tracker.update("BATTLE_RUNNING") == "DUNGEON_READY"
    assert tracker.update("BATTLE_RUNNING") == "BATTLE_RUNNING"
