"""Core automation execution engine: context, actions, and finite state machine."""

from thunderchannel.core.engine.actions import AutomationActions
from thunderchannel.core.engine.context import (
    TASK_STATUS_LABELS,
    ActionRecord,
    ExecutionContext,
    TaskCancelledError,
    TaskStatus,
)
from thunderchannel.core.engine.state_machine import (
    StateMachine,
    StateSpec,
    StateTimeoutError,
)

__all__ = [
    "TASK_STATUS_LABELS",
    "ActionRecord",
    "AutomationActions",
    "ExecutionContext",
    "StateMachine",
    "StateSpec",
    "StateTimeoutError",
    "TaskCancelledError",
    "TaskStatus",
]
