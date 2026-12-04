"""Continuous stage/dungeon farming task with star-map scrolling search and safety guards."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from thunderchannel.core.config.models import DungeonSettings
from thunderchannel.core.device.base import DeviceError
from thunderchannel.core.engine import (
    AutomationActions,
    ExecutionContext,
    StateMachine,
    StateTimeoutError,
    TaskCancelledError,
    TaskStatus,
)
from thunderchannel.core.logger import get_logger
from thunderchannel.core.vision import ScreenDetectionResult, UnreliableResolutionError
from thunderchannel.game.screens import ScreenId
from thunderchannel.tasks.base_task import BaseTask, TaskResult
from thunderchannel.tasks.dungeon.strategies import (
    BattleStrategy,
    CustomStrategy,
    IdleStrategy,
    PatrolStrategy,
)

_logger = get_logger("tasks.dungeon")

# Required core templates (besides user-selected target_stage_template)
TPL_CAMPAIGNS = "common.campaigns"
TPL_START_BATTLE = "dungeon.start_button"
TPL_IN_BATTLE = "dungeon.in_battle_anchor"
TPL_REVIVE_CLOSE = "dungeon.revive_close"
TPL_NEXT_BATTLE = "dungeon.next_battle"


class DungeonStopError(RuntimeError):
    """Raised when a safety condition halts dungeon farming abnormally."""


@dataclass
class DungeonStats:
    """Runtime statistics for a DungeonTask session."""

    total_runs: int = 0
    victories: int = 0
    defeats: int = 0
    consecutive_failures: int = 0
    total_battle_seconds: float = 0.0
    started_at_monotonic: float = 0.0
    stop_reason: str = ""
    target_stage: str = ""
    strategy_label: str = ""

    def to_dict(self) -> dict[str, Any]:
        elapsed = (
            max(0.0, time.monotonic() - self.started_at_monotonic)
            if self.started_at_monotonic > 0
            else 0.0
        )
        avg_battle = (
            self.total_battle_seconds / self.total_runs if self.total_runs > 0 else 0.0
        )
        win_rate = (
            (self.victories / self.total_runs) * 100.0 if self.total_runs > 0 else None
        )
        return {
            "total_runs": self.total_runs,
            "victories": self.victories,
            "defeats": self.defeats,
            "consecutive_failures": self.consecutive_failures,
            "avg_battle_seconds": round(avg_battle, 1),
            "elapsed_seconds": round(elapsed, 1),
            "win_rate": round(win_rate, 1) if win_rate is not None else None,
            "consumed_stamina": None,  # Unknown without OCR
            "remaining_stamina": None,  # Unknown without OCR
            "stop_reason": self.stop_reason,
            "target_stage": self.target_stage,
            "strategy_label": self.strategy_label,
        }


def build_battle_strategy(
    settings: DungeonSettings,
    poll_interval_s: float = 1.0,
) -> BattleStrategy:
    """Instantiate the configured ``BattleStrategy``."""
    if settings.strategy == "patrol":
        return PatrolStrategy(
            x_range=settings.patrol_range,
            swipe_duration_ms=settings.patrol_swipe_duration_ms,
            interval_s=settings.patrol_interval,
        )
    if settings.strategy == "custom":
        return CustomStrategy(poll_interval_s=poll_interval_s)
    return IdleStrategy(poll_interval_s=poll_interval_s)


class DungeonTask(BaseTask):
    """Finite-state-machine task for continuous stage farming in Thunder Fighter."""

    # FSM state names
    S_CHECK_ENTRY = "CHECK_ENTRY"
    S_SELECT_STAGE = "SELECT_STAGE"
    S_WAIT_STAGE_READY = "WAIT_STAGE_READY"
    S_START_BATTLE = "START_BATTLE"
    S_WAIT_BATTLE_START = "WAIT_BATTLE_START"
    S_IN_BATTLE = "IN_BATTLE"
    S_HANDLE_REVIVE = "HANDLE_REVIVE"
    S_SETTLEMENT = "SETTLEMENT"
    S_COMPLETED = "COMPLETED"

    def __init__(
        self,
        settings: DungeonSettings,
        poll_interval_s: float = 0.8,
        strategy: BattleStrategy | None = None,
    ) -> None:
        super().__init__(task_id="dungeon.farming", name="指定副本持续挂机")
        self.settings = settings
        self.poll_interval_s = max(0.05, float(poll_interval_s))
        self.strategy = strategy or build_battle_strategy(
            settings, poll_interval_s=max(0.2, self.poll_interval_s)
        )

        self._stats_lock = threading.Lock()
        self._stats = DungeonStats(
            target_stage=settings.target_stage_template,
            strategy_label=self.strategy.strategy_name,
        )

        # Internal FSM tracking
        self._unknown_since: float | None = None
        self._battle_started_at: float | None = None
        self._active_battle_uncounted: bool = True
        self._scroll_phase: int = 0
        self._scroll_steps_in_phase: int = 0
        self._static_frame_streak: int = 0
        self._start_click_retries: int = 0
        self._stage_click_retries: int = 0

    def stats_snapshot(self) -> dict[str, Any]:
        with self._stats_lock:
            return self._stats.to_dict()

    def _set_stop_reason(self, reason: str) -> None:
        with self._stats_lock:
            self._stats.stop_reason = reason
        self.emit_stats()

    def validate(self, ctx: ExecutionContext) -> None:
        """Ensure core templates required for safe dungeon farming exist in registry."""
        required_ids = [
            self.settings.target_stage_template,
            TPL_START_BATTLE,
            TPL_IN_BATTLE,
            TPL_NEXT_BATTLE,
        ]
        missing: list[str] = []
        for tid in required_ids:
            if not tid or ctx.registry.get(tid) is None:
                missing.append(tid or "<未指定模板>")
                continue
            if not ctx.registry.resolve_image_path(tid).is_file():
                missing.append(f"{tid} (缺少图片文件)")

        if missing:
            joined = "、".join(missing)
            raise ValueError(
                f"缺少副本挂机必需模板：{joined}。请先在「素材管理」页面完成截取保存。"
            )

    def _check_runtime_limit(self) -> bool:
        """Return True and record reason if ``max_runtime`` seconds has been reached."""
        if self.settings.max_runtime is None:
            return False
        elapsed = time.monotonic() - self._stats.started_at_monotonic
        if elapsed >= float(self.settings.max_runtime):
            self._set_stop_reason(
                f"已达到设定最长运行时间 ({self.settings.max_runtime} 秒)，挂机正常结束"
            )
            _logger.info("%s", self._stats.stop_reason)
            return True
        return False

    def _check_runs_limit(self) -> bool:
        """Return True if target run count is satisfied."""
        max_runs = self.settings.max_runs
        if self.settings.mode == "fixed_runs" and max_runs is not None:
            if self._stats.total_runs >= max_runs:
                self._set_stop_reason(f"已完成设定挑战次数 ({max_runs} 次)，挂机正常结束")
                _logger.info("%s", self._stats.stop_reason)
                return True
        elif max_runs is not None and self._stats.total_runs >= max_runs:
            self._set_stop_reason(f"已达到最大挑战次数上限 ({max_runs} 次)，挂机正常结束")
            _logger.info("%s", self._stats.stop_reason)
            return True
        return False

    def _reset_scroll_search(self) -> None:
        self._scroll_phase = 0
        self._scroll_steps_in_phase = 0
        self._static_frame_streak = 0

    def _is_on_select_map(
        self,
        det: ScreenDetectionResult,
        frame: np.ndarray,
        actions: AutomationActions,
    ) -> bool:
        if det.screen_id == ScreenId.DUNGEON_SELECT:
            return True
        custom_anchor = self.settings.select_anchor_template.strip()
        if custom_anchor and custom_anchor != "dungeon.select_anchor":
            anchor_res = actions.find_template(custom_anchor, frame=frame)
            start_res = actions.find_template(TPL_START_BATTLE, frame=frame)
            if (
                anchor_res is not None
                and anchor_res.matched
                and (start_res is None or not start_res.matched)
            ):
                return True
        return False

    def _handle_unknown_screen(
        self,
        actions: AutomationActions,
        context_hint: str,
    ) -> None:
        """Track continuous UNKNOWN duration and raise if exceeding ``unknown_screen_timeout``."""
        now = time.monotonic()
        if self._unknown_since is None:
            self._unknown_since = now
            _logger.debug("界面未识别 (%s)，等待过渡...", context_hint)
        elif now - self._unknown_since > float(self.settings.unknown_screen_timeout):
            raise DungeonStopError(
                f"连续 {self.settings.unknown_screen_timeout} 秒处于未知界面 ({context_hint})，触发安全停机保护"
            )
        actions.safe_sleep(self.poll_interval_s)

    def execute(self, ctx: ExecutionContext) -> TaskResult:
        self._status = TaskStatus.STARTING
        with self._stats_lock:
            self._stats = DungeonStats(
                started_at_monotonic=time.monotonic(),
                target_stage=self.settings.target_stage_template,
                strategy_label=self.strategy.strategy_name,
            )
        self._unknown_since = None
        self._battle_started_at = None
        self._active_battle_uncounted = True
        self._start_click_retries = 0
        self._stage_click_retries = 0
        self._reset_scroll_search()
        self.emit_stats()

        try:
            self.validate(ctx)
        except Exception as exc:
            self._status = TaskStatus.FAILED
            self._set_stop_reason(str(exc))
            _logger.error("挂机任务启动校验失败: %s", exc)
            return TaskResult(
                task_id=self.task_id,
                task_name=self.name,
                status=TaskStatus.FAILED,
                stop_reason=str(exc),
                stats=self.stats_snapshot(),
            )

        actions = AutomationActions(ctx)
        scroll_timeout = max(90.0, float(self.settings.max_scroll_steps) * 6.0 + 30.0)
        battle_state_timeout = float(self.settings.battle_timeout) + float(
            self.settings.unknown_screen_timeout
        ) + 15.0

        fsm = StateMachine(
            initial_state=self.S_CHECK_ENTRY,
            terminal_states={self.S_COMPLETED},
        )
        fsm.register(
            self.S_CHECK_ENTRY,
            lambda c: self._st_check_entry(c, actions),
            timeout_s=max(45.0, float(self.settings.unknown_screen_timeout) * 2.0),
        )
        fsm.register(
            self.S_SELECT_STAGE,
            lambda c: self._st_select_stage(c, actions),
            timeout_s=scroll_timeout,
        )
        fsm.register(
            self.S_WAIT_STAGE_READY,
            lambda c: self._st_wait_stage_ready(c, actions),
            timeout_s=20.0,
        )
        fsm.register(
            self.S_START_BATTLE,
            lambda c: self._st_start_battle(c, actions),
            timeout_s=20.0,
        )
        fsm.register(
            self.S_WAIT_BATTLE_START,
            lambda c: self._st_wait_battle_start(c, actions),
            timeout_s=30.0,
        )
        fsm.register(
            self.S_IN_BATTLE,
            lambda c: self._st_in_battle(c, actions),
            timeout_s=battle_state_timeout,
        )
        fsm.register(
            self.S_HANDLE_REVIVE,
            lambda c: self._st_handle_revive(c, actions),
            timeout_s=25.0,
        )
        fsm.register(
            self.S_SETTLEMENT,
            lambda c: self._st_settlement(c, actions),
            timeout_s=30.0,
        )

        self._status = TaskStatus.RUNNING
        mode_tag = " [Dry Run 空跑演练]" if ctx.dry_run else ""
        _logger.info(
            "开始执行副本持续挂机%s：目标关卡=%s, 策略=%s",
            mode_tag,
            self.settings.target_stage_template,
            self.strategy.strategy_name,
        )

        try:
            fsm.run(ctx)
            self._status = TaskStatus.COMPLETED
            return TaskResult(
                task_id=self.task_id,
                task_name=self.name,
                status=TaskStatus.COMPLETED,
                stop_reason=self._stats.stop_reason or "挂机任务已完成",
                stats=self.stats_snapshot(),
            )
        except TaskCancelledError:
            self._status = TaskStatus.CANCELLED
            self._set_stop_reason("用户手动停止任务")
            _logger.info("副本挂机任务已按指令安全停止")
            return TaskResult(
                task_id=self.task_id,
                task_name=self.name,
                status=TaskStatus.CANCELLED,
                stop_reason=self._stats.stop_reason,
                stats=self.stats_snapshot(),
            )
        except (
            DungeonStopError,
            StateTimeoutError,
            UnreliableResolutionError,
            DeviceError,
        ) as exc:
            self._status = TaskStatus.FAILED
            reason = str(exc)
            self._set_stop_reason(reason)
            _logger.error("副本挂机安全停机: %s", reason)
            snap_dir = ctx.capture_error_snapshot(reason=reason, exc=exc)
            return TaskResult(
                task_id=self.task_id,
                task_name=self.name,
                status=TaskStatus.FAILED,
                stop_reason=reason,
                stats=self.stats_snapshot(),
                error_capture_dir=snap_dir,
            )
        except Exception as exc:
            self._status = TaskStatus.FAILED
            reason = f"未预期异常: {exc}"
            self._set_stop_reason(reason)
            _logger.exception("副本挂机出现未预期异常")
            snap_dir = ctx.capture_error_snapshot(reason=reason, exc=exc)
            return TaskResult(
                task_id=self.task_id,
                task_name=self.name,
                status=TaskStatus.FAILED,
                stop_reason=reason,
                stats=self.stats_snapshot(),
                error_capture_dir=snap_dir,
            )

    # ---- FSM State Handlers ----

    def _st_check_entry(
        self,
        ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        if self._check_runs_limit() or self._check_runtime_limit():
            return self.S_COMPLETED

        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id != ScreenId.UNKNOWN:
            self._unknown_since = None

        if det.screen_id == ScreenId.STAMINA_INSUFFICIENT:
            self._set_stop_reason("检测到体力不足（体力购买弹窗），挂机正常结束")
            _logger.info("检测到体力不足弹窗，安全停止挂机（不执行任何购买操作）")
            return self.S_COMPLETED

        if det.screen_id == ScreenId.DUNGEON_READY:
            return self.S_START_BATTLE

        if self._is_on_select_map(det, frame, actions):
            self._unknown_since = None
            return self.S_SELECT_STAGE

        if det.screen_id == ScreenId.BATTLE_RUNNING:
            if self._battle_started_at is None:
                self._battle_started_at = time.monotonic()
            self._active_battle_uncounted = True
            self.strategy.on_battle_start()
            return self.S_IN_BATTLE

        if det.screen_id == ScreenId.REVIVE_PROMPT:
            return self.S_HANDLE_REVIVE

        if det.screen_id in (ScreenId.BATTLE_SETTLEMENT, ScreenId.BATTLE_FAILED):
            return self.S_SETTLEMENT

        if det.screen_id == ScreenId.HOME:
            if self.settings.entry_mode == "auto" or ctx.registry.get(TPL_CAMPAIGNS) is not None:
                _logger.info("当前位于游戏主界面，点击进入闯关模式")
                actions.click_template(TPL_CAMPAIGNS, frame=frame, reason="进入闯关模式")
                actions.safe_sleep(1.2 if not ctx.dry_run else 1.5)
                return self.S_CHECK_ENTRY
            raise DungeonStopError("当前处于游戏主界面，请进入关卡选择星图或开启自动进入")

        self._handle_unknown_screen(actions, "检查入口页面")
        return self.S_CHECK_ENTRY

    def _st_select_stage(
        self,
        ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        if self._check_runs_limit() or self._check_runtime_limit():
            return self.S_COMPLETED

        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id == ScreenId.STAMINA_INSUFFICIENT:
            self._set_stop_reason("检测到体力不足，挂机正常结束")
            return self.S_COMPLETED
        if det.screen_id == ScreenId.DUNGEON_READY:
            self._stage_click_retries = 0
            self._reset_scroll_search()
            return self.S_START_BATTLE
        if not self._is_on_select_map(det, frame, actions):
            return self.S_CHECK_ENTRY

        stage_id = self.settings.target_stage_template
        stage_res = actions.find_template(stage_id, frame=frame)
        height, width = frame.shape[:2]

        if stage_res is not None and stage_res.matched and stage_res.tap_point is not None:
            tx, ty = stage_res.tap_point
            # Ensure stage icon is not tucked beneath top resource bar or bottom mode bar
            if ty < int(0.16 * height) and not ctx.dry_run:
                _logger.info("目标关卡 [%s] 靠近顶部边缘，微调下滑后再点击", stage_id)
                actions.swipe(
                    width // 2,
                    int(0.35 * height),
                    width // 2,
                    int(0.58 * height),
                    duration_ms=480,
                    reason="微调星图使关卡居中",
                )
                actions.safe_sleep(0.6)
                return self.S_SELECT_STAGE
            if ty > int(0.84 * height) and not ctx.dry_run:
                _logger.info("目标关卡 [%s] 靠近底部边缘，微调上滑后再点击", stage_id)
                actions.swipe(
                    width // 2,
                    int(0.68 * height),
                    width // 2,
                    int(0.45 * height),
                    duration_ms=480,
                    reason="微调星图使关卡居中",
                )
                actions.safe_sleep(0.6)
                return self.S_SELECT_STAGE

            if not ctx.dry_run:
                self._stage_click_retries += 1
                if self._stage_click_retries > 5:
                    raise DungeonStopError(
                        f"连续点击关卡 [{stage_id}] 超过 5 次仍未弹出准备窗，触发重复操作保护停机"
                    )
            _logger.info("在选关星图中找到目标关卡 [%s]，点击 (%d, %d)", stage_id, tx, ty)
            actions.tap(tx, ty, reason=f"选择关卡 {stage_id}")
            self._reset_scroll_search()
            if ctx.dry_run:
                actions.safe_sleep(1.5)
                return self.S_CHECK_ENTRY
            actions.safe_sleep(0.75)
            return self.S_WAIT_STAGE_READY

        # Stage not visible on current viewport -> bounded star-map scrolling search
        max_steps = self.settings.max_scroll_steps
        if max_steps <= 0:
            raise DungeonStopError(
                f"当前星图画面未找到 [{stage_id}]，且最大滑动寻关步数设为 0"
            )

        reveal_lower = (
            (self.settings.scroll_direction == "down_first")
            if self._scroll_phase == 0
            else (self.settings.scroll_direction != "down_first")
        )
        cx = width // 2
        if reveal_lower:
            # Finger drags UP -> pushes map up to reveal lower stage numbers at the bottom
            y1, y2 = int(0.67 * height), int(0.32 * height)
            dir_desc = "向下寻找低编号关卡"
        else:
            # Finger drags DOWN -> pulls map down to reveal higher stage numbers at the top
            y1, y2 = int(0.32 * height), int(0.67 * height)
            dir_desc = "向上寻找高编号关卡"

        if ctx.dry_run:
            actions.swipe(cx, y1, cx, y2, duration_ms=550, reason=f"星图寻关({dir_desc})")
            actions.safe_sleep(1.5)
            return self.S_CHECK_ENTRY

        before_band = frame[
            int(0.24 * height) : int(0.74 * height),
            int(0.12 * width) : int(0.88 * width),
        ]
        _logger.info(
            "当前屏未见 [%s]，滑动星图 (%s, 阶段 %d 第 %d 步)",
            stage_id,
            dir_desc,
            self._scroll_phase + 1,
            self._scroll_steps_in_phase + 1,
        )
        actions.swipe(cx, y1, cx, y2, duration_ms=550, reason=f"星图寻关({dir_desc})")
        actions.safe_sleep(0.65)

        after_frame = actions.capture_frame()
        after_band = after_frame[
            int(0.24 * height) : int(0.74 * height),
            int(0.12 * width) : int(0.88 * width),
        ]
        mean_diff = float(np.mean(cv2.absdiff(before_band, after_band)))
        self._scroll_steps_in_phase += 1

        if mean_diff < 2.2:
            self._static_frame_streak += 1
        else:
            self._static_frame_streak = 0

        phase_limit = max_steps if self._scroll_phase == 0 else max_steps * 2
        if self._static_frame_streak >= 2 or self._scroll_steps_in_phase >= phase_limit:
            if self._scroll_phase == 0:
                _logger.info("星图单向搜索已到边界或步数上限，自动调转方向继续搜索")
                self._scroll_phase = 1
                self._scroll_steps_in_phase = 0
                self._static_frame_streak = 0
            else:
                raise DungeonStopError(
                    f"已在选关星图上下双向搜索完毕，仍未找到目标关卡 [{stage_id}]"
                )

        return self.S_SELECT_STAGE

    def _st_wait_stage_ready(
        self,
        _ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id == ScreenId.STAMINA_INSUFFICIENT:
            self._set_stop_reason("检测到体力不足，挂机正常结束")
            return self.S_COMPLETED
        if det.screen_id == ScreenId.DUNGEON_READY:
            return self.S_START_BATTLE
        if self._is_on_select_map(det, frame, actions):
            # Previous tap on stage icon may not have registered; return to SELECT_STAGE
            actions.safe_sleep(0.4)
            return self.S_SELECT_STAGE

        actions.safe_sleep(self.poll_interval_s)
        return self.S_WAIT_STAGE_READY

    def _st_start_battle(
        self,
        ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        if self._check_runs_limit() or self._check_runtime_limit():
            return self.S_COMPLETED

        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id == ScreenId.STAMINA_INSUFFICIENT:
            self._set_stop_reason("检测到体力不足（体力购买弹窗），挂机正常结束")
            _logger.info("检测到体力不足弹窗，安全停止挂机")
            return self.S_COMPLETED

        start_res = actions.click_template(TPL_START_BATTLE, frame=frame, reason="出击开始战斗")
        if start_res is not None and start_res.matched:
            if not ctx.dry_run:
                self._start_click_retries += 1
                if self._start_click_retries > 4:
                    raise DungeonStopError(
                        "连续点击「出击」超过 4 次仍未进入战斗（可能次数耗尽或被未知弹窗阻挡），安全停机"
                    )
            self._stage_click_retries = 0
            self._active_battle_uncounted = True
            self._battle_started_at = time.monotonic()
            _logger.info("已点击「出击」（准备第 %d 局挑战）", self._stats.total_runs + 1)
            if ctx.dry_run:
                actions.safe_sleep(1.5)
                return self.S_CHECK_ENTRY
            actions.safe_sleep(1.0)
            return self.S_WAIT_BATTLE_START

        return self.S_CHECK_ENTRY

    def _st_wait_battle_start(
        self,
        _ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id == ScreenId.STAMINA_INSUFFICIENT:
            self._set_stop_reason("检测到体力不足（体力购买弹窗），挂机正常结束")
            _logger.info("点击出击后检测到体力不足弹窗，安全结束挂机")
            return self.S_COMPLETED

        if det.screen_id == ScreenId.BATTLE_RUNNING:
            self._unknown_since = None
            self._start_click_retries = 0
            self._battle_started_at = time.monotonic()
            self.strategy.on_battle_start()
            _logger.info("已进入战斗画面，执行策略: %s", self.strategy.strategy_name)
            return self.S_IN_BATTLE

        if det.screen_id == ScreenId.REVIVE_PROMPT:
            return self.S_HANDLE_REVIVE

        if det.screen_id in (ScreenId.BATTLE_SETTLEMENT, ScreenId.BATTLE_FAILED):
            return self.S_SETTLEMENT

        if det.screen_id == ScreenId.DUNGEON_READY:
            # Retry clicking start if the first tap landed during popup opening animation
            actions.safe_sleep(0.5)
            return self.S_START_BATTLE

        actions.safe_sleep(self.poll_interval_s)
        return self.S_WAIT_BATTLE_START

    def _st_in_battle(
        self,
        _ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        if self._battle_started_at is not None:
            battle_elapsed = time.monotonic() - self._battle_started_at
            if battle_elapsed > float(self.settings.battle_timeout):
                raise DungeonStopError(
                    f"单局战斗超时 ({battle_elapsed:.0f}s > {self.settings.battle_timeout}s)，安全停止"
                )

        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id == ScreenId.REVIVE_PROMPT:
            self._unknown_since = None
            return self.S_HANDLE_REVIVE

        if det.screen_id in (ScreenId.BATTLE_SETTLEMENT, ScreenId.BATTLE_FAILED):
            self._unknown_since = None
            return self.S_SETTLEMENT

        if det.screen_id == ScreenId.BATTLE_RUNNING:
            self._unknown_since = None
            h, w = frame.shape[:2]
            self.strategy.tick(actions, (w, h))
            return self.S_IN_BATTLE

        if self._is_on_select_map(det, frame, actions):
            self._unknown_since = None
            return self.S_SELECT_STAGE

        # During 2-second victory flash or boss explosion transition, wait calmly without clicking
        self._handle_unknown_screen(actions, "战斗等待结算")
        return self.S_IN_BATTLE

    def _st_handle_revive(
        self,
        ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id in (ScreenId.BATTLE_FAILED, ScreenId.BATTLE_SETTLEMENT):
            return self.S_SETTLEMENT

        if det.screen_id == ScreenId.REVIVE_PROMPT:
            # Default safety policy: never spend diamonds/ads to revive; click close (X)
            _logger.warning("检测到战机阵亡复活询问框，点击右上角关闭放弃复活（保护钻石）")
            clicked = actions.click_if_exists(
                TPL_REVIVE_CLOSE,
                frame=frame,
                reason="关闭阵亡复活弹窗",
            )
            if not clicked:
                raise DungeonStopError("识别到阵亡复活弹窗，但未能定位关闭按钮 (dungeon.revive_close)")
            if ctx.dry_run:
                actions.safe_sleep(1.5)
                return self.S_CHECK_ENTRY
            actions.safe_sleep(1.0)
            return self.S_HANDLE_REVIVE

        actions.safe_sleep(self.poll_interval_s)
        return self.S_CHECK_ENTRY

    def _st_settlement(
        self,
        ctx: ExecutionContext,
        actions: AutomationActions,
    ) -> str:
        frame = actions.capture_frame()
        det = actions.detect_screen(frame)

        if det.screen_id not in (ScreenId.BATTLE_SETTLEMENT, ScreenId.BATTLE_FAILED):
            return self.S_CHECK_ENTRY

        is_defeat = det.screen_id == ScreenId.BATTLE_FAILED
        now = time.monotonic()

        # Strict once-per-battle statistics recording
        if self._active_battle_uncounted:
            self._active_battle_uncounted = False
            dur = (
                max(0.0, now - self._battle_started_at)
                if self._battle_started_at is not None
                else 0.0
            )
            self._battle_started_at = None
            with self._stats_lock:
                self._stats.total_runs += 1
                self._stats.total_battle_seconds += dur
                if is_defeat:
                    self._stats.defeats += 1
                    self._stats.consecutive_failures += 1
                else:
                    self._stats.victories += 1
                    self._stats.consecutive_failures = 0
                runs = self._stats.total_runs
                wins = self._stats.victories
                losses = self._stats.defeats
                consec_fail = self._stats.consecutive_failures
            self.emit_stats()

            if is_defeat:
                _logger.warning(
                    "第 %d 局战斗失败（累计 %d 胜 %d 负，连续失败 %d/%d）",
                    runs,
                    wins,
                    losses,
                    consec_fail,
                    self.settings.max_consecutive_failures,
                )
            else:
                _logger.info(
                    "第 %d 局战斗胜利！本局耗时 %.1fs（累计 %d 胜 %d 负）",
                    runs,
                    dur,
                    wins,
                    losses,
                )

        # Click "继续" to exit settlement back to the star map even if we are about to stop
        actions.click_template(TPL_NEXT_BATTLE, frame=frame, reason="结算点击继续")

        if ctx.dry_run:
            actions.safe_sleep(1.5)
            return self.S_CHECK_ENTRY

        # Check failure threshold after clicking continue
        if self._stats.consecutive_failures >= self.settings.max_consecutive_failures:
            actions.safe_sleep(0.8)
            raise DungeonStopError(
                f"连续战斗失败达到上限 ({self._stats.consecutive_failures} 次)，已自动停机"
            )

        # Check target run count or runtime limit
        if self._check_runs_limit() or self._check_runtime_limit():
            actions.safe_sleep(0.8)
            return self.S_COMPLETED

        actions.safe_sleep(1.0)
        return self.S_SETTLEMENT
