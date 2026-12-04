"""End-to-end integration tests for DungeonTask FSM using stateful simulated game screens."""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from thunderchannel.app import bootstrap, create_application
from thunderchannel.core.config.models import DungeonSettings
from thunderchannel.core.device.base import DeviceClient
from thunderchannel.core.engine import ExecutionContext, TaskStatus
from thunderchannel.core.logger import shutdown_logging
from thunderchannel.core.paths import ENV_DATA_DIR
from thunderchannel.core.vision import TemplateMatcher, TemplateRegistry, TemplateSpec
from thunderchannel.game import create_game_screen_detector
from thunderchannel.services.device_service import DeviceService
from thunderchannel.services.task_service import TaskService
from thunderchannel.tasks.dungeon import DungeonTask

W, H = 900, 1600


def _draw_badge(
    canvas: np.ndarray,
    rect: tuple[int, int, int, int],
    bg_bgr: tuple[int, int, int],
    border_bgr: tuple[int, int, int],
    text: str,
) -> np.ndarray:
    x, y, w, h = rect
    patch = np.zeros((h, w, 3), dtype=np.uint8)
    patch[:, :] = bg_bgr
    cv2.rectangle(patch, (2, 2), (w - 3, h - 3), border_bgr, 3)
    cv2.putText(
        patch,
        text,
        (14, h // 2 + 10),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.85,
        (250, 250, 250),
        2,
        cv2.LINE_AA,
    )
    canvas[y : y + h, x : x + w] = patch
    return patch.copy()


def _setup_synthetic_templates(tpl_dir: Path) -> tuple[TemplateRegistry, dict[str, np.ndarray]]:
    """Build synthetic 900x1600 screen frames and register matching templates."""
    reg = TemplateRegistry(user_templates_dir=tpl_dir)

    # 1. Select map (scrolled away from stage 53 initially)
    map_far = np.full((H, W, 3), (28, 22, 18), dtype=np.uint8)
    for gy in range(120, H, 160):
        cv2.line(map_far, (80, gy), (W - 80, gy + 40), (70, 55, 40), 2)
    select_patch = _draw_badge(map_far, (24, 1320, 180, 86), (150, 75, 20), (255, 190, 90), "QUICK")

    map_far_2 = np.full((H, W, 3), (28, 22, 18), dtype=np.uint8)
    for gy in range(60, H, 160):
        cv2.circle(map_far_2, (300, gy), 25, (90, 80, 50), -1)
    _draw_badge(map_far_2, (24, 1320, 180, 86), (150, 75, 20), (255, 190, 90), "QUICK")

    # 2. Select map WITH stage 53 visible at (360, 860, 110, 100)
    map_with_53 = map_far.copy()
    stage53_patch = _draw_badge(
        map_with_53, (360, 860, 110, 100), (170, 110, 30), (255, 240, 180), "S53"
    )

    # 3. Stage ready popup (dims select_anchor, shows orange START button)
    ready_frame = (map_with_53 * 0.35).astype(np.uint8)
    start_patch = _draw_badge(
        ready_frame, (280, 960, 340, 88), (20, 145, 245), (120, 220, 255), "START"
    )

    # 4. Stamina purchase popup
    stamina_frame = (ready_frame * 0.5).astype(np.uint8)
    stamina_patch = _draw_badge(
        stamina_frame, (300, 260, 300, 84), (140, 70, 25), (240, 200, 120), "BUY STAM"
    )

    # 5. In-battle screen with bottom-left bomb indicator
    battle_frame = np.full((H, W, 3), (36, 30, 28), dtype=np.uint8)
    bomb_patch = _draw_badge(
        battle_frame, (46, 1310, 104, 104), (190, 140, 30), (255, 245, 160), "BOMB"
    )

    # 6. Unknown 2-second transition banner
    unknown_frame = np.full((H, W, 3), (45, 45, 55), dtype=np.uint8)

    # 7. Victory settlement (left CONTINUE button)
    win_settle = np.full((H, W, 3), (30, 38, 48), dtype=np.uint8)
    next_patch = _draw_badge(
        win_settle, (120, 1350, 300, 100), (25, 175, 245), (160, 235, 255), "NEXT"
    )

    # 8. Revive prompt (revive_anchor + top-right X close)
    revive_frame = (battle_frame * 0.35).astype(np.uint8)
    revive_anchor_patch = _draw_badge(
        revive_frame, (480, 760, 260, 90), (220, 130, 40), (255, 210, 140), "AD REV"
    )
    revive_close_patch = _draw_badge(
        revive_frame, (690, 640, 120, 74), (180, 95, 25), (255, 255, 255), "X"
    )

    # 9. Defeat settlement (top-right CRACK + centered NEXT button using exact same sprite!)
    lose_settle = np.full((H, W, 3), (25, 28, 36), dtype=np.uint8)
    defeat_patch = _draw_badge(
        lose_settle, (660, 120, 200, 180), (60, 35, 20), (210, 160, 90), "CRACK"
    )
    lose_settle[1350 : 1350 + 100, 300 : 300 + 300] = next_patch

    specs_and_patches = [
        (
            TemplateSpec(
                id="dungeon.select_anchor",
                name="快速扫荡",
                category="dungeon",
                image="dungeon/select_anchor.png",
                roi=(0.0, 0.78, 0.32, 0.92),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            select_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.stage_53",
                name="第53关",
                category="dungeon",
                image="dungeon/stage_53.png",
                roi=(0.0, 0.15, 1.0, 0.90),
                reference_resolution=(W, H),
                method="TM_CCOEFF_NORMED",
            ),
            stage53_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.start_button",
                name="出击",
                category="dungeon",
                image="dungeon/start_button.png",
                roi=(0.20, 0.50, 0.80, 0.76),
                reference_resolution=(W, H),
                method="TM_CCOEFF_NORMED",
            ),
            start_patch,
        ),
        (
            TemplateSpec(
                id="common.stamina_purchase",
                name="体力购买",
                category="common",
                image="common/stamina_purchase.png",
                roi=(0.25, 0.10, 0.75, 0.40),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            stamina_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.in_battle_anchor",
                name="战斗核弹",
                category="dungeon",
                image="dungeon/in_battle_anchor.png",
                roi=(0.01, 0.78, 0.22, 0.96),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            bomb_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.next_battle",
                name="继续",
                category="dungeon",
                image="dungeon/next_battle.png",
                roi=(0.04, 0.78, 0.75, 0.96),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            next_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.revive_anchor",
                name="复活标志",
                category="dungeon",
                image="dungeon/revive_anchor.png",
                roi=(0.43, 0.38, 0.93, 0.64),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            revive_anchor_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.revive_close",
                name="关闭复活",
                category="dungeon",
                image="dungeon/revive_close.png",
                roi=(0.68, 0.31, 1.0, 0.56),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            revive_close_patch,
        ),
        (
            TemplateSpec(
                id="dungeon.defeat_anchor",
                name="失败弹孔",
                category="dungeon",
                image="dungeon/defeat_anchor.png",
                roi=(0.65, 0.03, 1.0, 0.37),
                reference_resolution=(W, H),
                method="TM_SQDIFF_NORMED",
            ),
            defeat_patch,
        ),
    ]
    for spec, patch in specs_and_patches:
        reg.save_user_template(spec, image_bgr=patch)

    screens = {
        "map_far_1": map_far,
        "map_far_2": map_far_2,
        "map_53": map_with_53,
        "ready": ready_frame,
        "stamina": stamina_frame,
        "battle": battle_frame,
        "unknown": unknown_frame,
        "win_settle": win_settle,
        "revive": revive_frame,
        "lose_settle": lose_settle,
    }
    return reg, screens


class _SimulatedGameDevice(DeviceClient):
    """Stateful fake emulator advancing screens in response to swipes and taps."""

    def __init__(self, screens: dict[str, np.ndarray], scenario: str = "victory_loop") -> None:
        self.screens = screens
        self.scenario = scenario
        self._connected = True
        self.state = "map_far_1" if scenario == "victory_loop" else "map_53"
        self.taps: list[tuple[int, int]] = []
        self.swipes: list[tuple[int, int, int, int]] = []
        self._battle_polls = 0
        self._settle_taps_this_run = 0

    @property
    def serial(self) -> str:
        return "sim-900x1600"

    @property
    def device_type(self) -> str:
        return "mock"

    def connect(self) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def get_resolution(self) -> tuple[int, int]:
        return (W, H)

    def screenshot(self) -> np.ndarray:
        if self.state == "battle":
            self._battle_polls += 1
            if self._battle_polls == 2:
                return self.screens["unknown"].copy()  # 2-second transition flash
            if self._battle_polls >= 3:
                if self.scenario == "defeat_loop":
                    self.state = "revive"
                else:
                    self.state = "win_settle"
                    self._settle_taps_this_run = 0
        return self.screens[self.state].copy()

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))
        if self.state == "map_53" and 350 <= x <= 480 and 850 <= y <= 970:
            self.state = "ready"
        elif self.state == "ready" and 270 <= x <= 630 and 950 <= y <= 1060:
            if self.scenario == "stamina_empty":
                self.state = "stamina"
            else:
                self.state = "battle"
                self._battle_polls = 0
        elif self.state == "revive" and 680 <= x <= 820 and 630 <= y <= 730:
            self.state = "lose_settle"
            self._settle_taps_this_run = 0
        elif self.state == "win_settle" and 110 <= x <= 430 and 1340 <= y <= 1460:
            self._settle_taps_this_run += 1
            # Intentionally require 2 taps on Run 1 to test duplicate-settlement-count protection!
            if self._settle_taps_this_run >= 2:
                self.state = "map_53"
        elif self.state == "lose_settle" and 290 <= x <= 610 and 1340 <= y <= 1460:
            self.state = "map_53"

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        del duration_ms
        self.swipes.append((x1, y1, x2, y2))
        if self.state == "map_far_1" and y2 < y1:
            self.state = "map_far_2"
        elif self.state == "map_far_2" and y2 < y1:
            self.state = "map_53"

    def keyevent(self, keycode: str | int) -> None:
        del keycode


def _make_ctx(
    dev: DeviceClient,
    reg: TemplateRegistry,
    tmp_path: Path,
    dry_run: bool = False,
) -> ExecutionContext:
    matcher = TemplateMatcher()
    detector = create_game_screen_detector(reg, matcher=matcher)
    return ExecutionContext(
        task_id="dungeon.farming",
        device=dev,
        registry=reg,
        matcher=matcher,
        screen_detector=detector,
        dry_run=dry_run,
        error_captures_dir=tmp_path / "error_captures",
    )


def test_dungeon_scroll_victory_loop_and_no_double_counting(tmp_path: Path) -> None:
    reg, screens = _setup_synthetic_templates(tmp_path / "tpls")
    dev = _SimulatedGameDevice(screens, scenario="victory_loop")

    settings = DungeonSettings(
        mode="fixed_runs",
        max_runs=2,
        target_stage_template="dungeon.stage_53",
        scroll_direction="down_first",
        max_scroll_steps=6,
    )
    task = DungeonTask(settings=settings, poll_interval_s=0.05)
    # Speed up post-action sleeps in unit test via monkeypatch or fast execution
    ctx = _make_ctx(dev, reg, tmp_path)
    res = task.execute(ctx)

    assert res.status == TaskStatus.COMPLETED
    assert len(dev.swipes) == 2  # Scrolled twice on Run 1, 0 swipes on Run 2!
    assert res.stats["total_runs"] == 2  # Not double-counted despite lingering win_settle!
    assert res.stats["victories"] == 2
    assert res.stats["defeats"] == 0


def test_dungeon_stops_cleanly_on_stamina_purchase_popup(tmp_path: Path) -> None:
    reg, screens = _setup_synthetic_templates(tmp_path / "tpls")
    dev = _SimulatedGameDevice(screens, scenario="stamina_empty")

    settings = DungeonSettings(mode="until_stamina_empty")
    task = DungeonTask(settings=settings, poll_interval_s=0.05)
    ctx = _make_ctx(dev, reg, tmp_path)
    res = task.execute(ctx)

    assert res.status == TaskStatus.COMPLETED
    assert "体力不足" in res.stop_reason
    # Only 2 taps total: 1 on stage_53, 1 on start_button; ZERO taps on stamina purchase popup!
    assert len(dev.taps) == 2


def test_dungeon_closes_revive_and_stops_on_consecutive_defeats(tmp_path: Path) -> None:
    reg, screens = _setup_synthetic_templates(tmp_path / "tpls")
    dev = _SimulatedGameDevice(screens, scenario="defeat_loop")

    settings = DungeonSettings(
        mode="until_stamina_empty",
        max_consecutive_failures=2,
    )
    task = DungeonTask(settings=settings, poll_interval_s=0.05)
    ctx = _make_ctx(dev, reg, tmp_path)
    res = task.execute(ctx)

    assert res.status == TaskStatus.FAILED
    assert "连续战斗失败达到上限" in res.stop_reason
    assert res.stats["total_runs"] == 2
    assert res.stats["defeats"] == 2
    assert res.stats["victories"] == 0
    assert res.error_capture_dir is not None
    assert (res.error_capture_dir / "screenshot.png").is_file()
    assert (res.error_capture_dir / "context.json").is_file()


def test_unknown_screen_timeout_saves_error_capture_without_blind_taps(tmp_path: Path) -> None:
    reg, screens = _setup_synthetic_templates(tmp_path / "tpls")
    dev = _SimulatedGameDevice(screens, scenario="victory_loop")
    dev.state = "unknown"

    settings = DungeonSettings(unknown_screen_timeout=5)
    task = DungeonTask(settings=settings, poll_interval_s=0.05)
    # Override timeout to 0.2s for fast test verification
    object.__setattr__(settings, "unknown_screen_timeout", 1)

    ctx = _make_ctx(dev, reg, tmp_path)
    res = task.execute(ctx)

    assert res.status == TaskStatus.FAILED
    assert "未知界面" in res.stop_reason
    assert dev.taps == []
    assert dev.swipes == []
    assert res.error_capture_dir is not None
    meta = json.loads((res.error_capture_dir / "context.json").read_text(encoding="utf-8"))
    assert meta["screen_id"] == "UNKNOWN"


def test_task_service_dry_run_and_manual_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path / "appdata"))

    app = create_application(["thunderchannel-tasksvc-test"])
    config_manager, _ = bootstrap()
    reg, _screens = _setup_synthetic_templates(tmp_path / "appdata" / "templates")

    device_service = DeviceService()
    task_service = TaskService(device_service)

    try:
        device_service.connect_mock((W, H))
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not device_service.is_connected:
            app.processEvents()
            time.sleep(0.02)
        assert device_service.is_connected

        cfg = config_manager.config
        cfg.dungeon.dry_run = True
        cfg.dungeon.target_stage_template = "dungeon.stage_53"

        ok, _msg = task_service.start_dungeon_task(cfg, registry=reg, poll_interval_s=0.05)
        assert ok is True
        assert task_service.is_running_or_active is True

        time.sleep(0.25)
        app.processEvents()

        # Request stop and verify clean transition to CANCELLED with zero MockDevice inputs
        task_service.stop_task()
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and task_service.is_running_or_active:
            app.processEvents()
            time.sleep(0.02)

        assert task_service.status == TaskStatus.CANCELLED
        leased = device_service.acquire_client_for_task()
        assert leased is not None
        mock_client = leased[0]
        assert len(mock_client.events) == 0  # type: ignore[attr-defined]
    finally:
        task_service.shutdown()
        device_service.shutdown()
        shutdown_logging()
