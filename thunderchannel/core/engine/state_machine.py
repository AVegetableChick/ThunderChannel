"""Bounded finite state machine (FSM) runner with per-state timeout enforcement."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from thunderchannel.core.engine.context import ExecutionContext
from thunderchannel.core.logger import get_logger

_logger = get_logger("engine.fsm")


class StateTimeoutError(RuntimeError):
    """Raised when an FSM state exceeds its maximum allowed duration."""


@dataclass(frozen=True)
class StateSpec:
    """Definition of a single state handler and its safety timeout."""

    name: str
    handler: Callable[[ExecutionContext], str | None]
    timeout_s: float = 60.0


class StateMachine:
    """Deterministic finite state machine driving task state transitions."""

    def __init__(
        self,
        initial_state: str,
        terminal_states: set[str] | None = None,
    ) -> None:
        self.initial_state = initial_state
        self.terminal_states = set(terminal_states or {"FINISHED"})
        self._states: dict[str, StateSpec] = {}

    def register(
        self,
        name: str,
        handler: Callable[[ExecutionContext], str | None],
        timeout_s: float = 60.0,
    ) -> None:
        if timeout_s <= 0:
            raise ValueError(f"State timeout_s must be positive for {name}")
        self._states[name] = StateSpec(name=name, handler=handler, timeout_s=timeout_s)

    def run(self, ctx: ExecutionContext) -> str:
        """Execute state handlers until reaching a terminal state or raising an error."""
        current = self.initial_state
        ctx.current_state = current
        entered_at = time.monotonic()

        while current not in self.terminal_states:
            ctx.check_cancelled()
            spec = self._states.get(current)
            if spec is None:
                raise KeyError(f"未注册的状态机节点: {current}")

            elapsed_in_state = time.monotonic() - entered_at
            if elapsed_in_state > spec.timeout_s:
                raise StateTimeoutError(
                    f"状态 [{current}] 超时 ({elapsed_in_state:.1f}s > {spec.timeout_s:.0f}s)"
                )

            next_state = spec.handler(ctx)
            if next_state is not None and next_state != current:
                _logger.debug("状态切换: %s -> %s", current, next_state)
                current = next_state
                ctx.current_state = current
                entered_at = time.monotonic()

        return current
