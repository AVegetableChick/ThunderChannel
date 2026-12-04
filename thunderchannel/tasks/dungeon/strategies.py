"""Pluggable in-battle strategies: IdleStrategy, PatrolStrategy, and CustomStrategy."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Callable

from thunderchannel.core.engine.actions import AutomationActions


class BattleStrategy(ABC):
    """Pluggable strategy executed on each ``IN_BATTLE`` cycle."""

    @property
    @abstractmethod
    def strategy_name(self) -> str:
        """Human-readable name of the battle strategy."""

    def on_battle_start(self) -> None:
        """Reset per-battle internal state when entering a new battle."""

    @abstractmethod
    def tick(self, actions: AutomationActions, frame_size: tuple[int, int]) -> None:
        """Perform one bounded in-battle step."""


class IdleStrategy(BattleStrategy):
    """Stationary farming strategy: keep fighter still and poll battle status."""

    def __init__(self, poll_interval_s: float = 1.0) -> None:
        self.poll_interval_s = max(0.1, float(poll_interval_s))

    @property
    def strategy_name(self) -> str:
        return "原地挂机 (Idle)"

    def tick(self, actions: AutomationActions, frame_size: tuple[int, int]) -> None:
        del frame_size
        actions.safe_sleep(self.poll_interval_s)


class PatrolStrategy(BattleStrategy):
    """Horizontal back-and-forth movement strategy in the lower fighter zone."""

    def __init__(
        self,
        x_range: tuple[float, float] = (0.22, 0.78),
        y_norm: float = 0.76,
        swipe_duration_ms: int = 350,
        interval_s: float = 1.5,
    ) -> None:
        self.x_range = (float(x_range[0]), float(x_range[1]))
        self.y_norm = max(0.2, min(0.9, float(y_norm)))
        self.swipe_duration_ms = max(80, int(swipe_duration_ms))
        self.interval_s = max(0.2, float(interval_s))
        self._moving_right = True
        self._last_move_at = 0.0

    @property
    def strategy_name(self) -> str:
        return "左右往复移动 (Patrol)"

    def on_battle_start(self) -> None:
        self._moving_right = True
        self._last_move_at = 0.0

    def tick(self, actions: AutomationActions, frame_size: tuple[int, int]) -> None:
        now = time.monotonic()
        if now - self._last_move_at < self.interval_s:
            actions.safe_sleep(min(0.4, self.interval_s - (now - self._last_move_at)))
            return

        width, height = frame_size
        left_x = int(round(width * self.x_range[0]))
        right_x = int(round(width * self.x_range[1]))
        pos_y = int(round(height * self.y_norm))

        if self._moving_right:
            x1, x2 = left_x, right_x
        else:
            x1, x2 = right_x, left_x

        actions.swipe(
            x1,
            pos_y,
            x2,
            pos_y,
            duration_ms=self.swipe_duration_ms,
            reason="战斗巡航移动",
        )
        self._moving_right = not self._moving_right
        self._last_move_at = time.monotonic()
        actions.safe_sleep(0.25)


class CustomStrategy(BattleStrategy):
    """Extensible strategy hook delegating to a user/plugin callable or safe idle fallback."""

    def __init__(
        self,
        hook: Callable[[AutomationActions, tuple[int, int]], None] | None = None,
        poll_interval_s: float = 1.0,
    ) -> None:
        self._hook = hook
        self._poll_interval_s = max(0.1, float(poll_interval_s))

    @property
    def strategy_name(self) -> str:
        return "自定义策略 (Custom)"

    def tick(self, actions: AutomationActions, frame_size: tuple[int, int]) -> None:
        if self._hook is not None:
            self._hook(actions, frame_size)
        else:
            actions.safe_sleep(self._poll_interval_s)
