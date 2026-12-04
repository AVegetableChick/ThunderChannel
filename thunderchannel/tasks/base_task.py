"""Abstract base task interface and shared task execution result structures."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from thunderchannel.core.engine.context import ExecutionContext, TaskStatus


@dataclass
class TaskResult:
    """Final outcome summary returned when a BaseTask finishes."""

    task_id: str
    task_name: str
    status: TaskStatus
    stop_reason: str = ""
    stats: dict[str, Any] = field(default_factory=dict)
    error_capture_dir: Path | None = None


class BaseTask(ABC):
    """Unified interface for all automation tasks (STARTUP.md Section 12.3)."""

    def __init__(self, task_id: str, name: str) -> None:
        self.task_id = task_id
        self.name = name
        self._status: TaskStatus = TaskStatus.IDLE
        self._on_stats_updated: Callable[[dict[str, Any]], None] | None = None

    @property
    def status(self) -> TaskStatus:
        return self._status

    def set_stats_callback(
        self,
        callback: Callable[[dict[str, Any]], None] | None,
    ) -> None:
        self._on_stats_updated = callback

    def emit_stats(self) -> None:
        if self._on_stats_updated is not None:
            self._on_stats_updated(self.stats_snapshot())

    @abstractmethod
    def validate(self, ctx: ExecutionContext) -> None:
        """Validate configuration and required templates before execution starts."""

    @abstractmethod
    def execute(self, ctx: ExecutionContext) -> TaskResult:
        """Run task logic inside ``ctx`` and return the final ``TaskResult``."""

    @abstractmethod
    def stats_snapshot(self) -> dict[str, Any]:
        """Return a thread-safe plain dictionary copy of live task statistics."""
