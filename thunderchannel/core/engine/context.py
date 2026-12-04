"""Execution context, lifecycle status, cancellation/pause primitives, and error capture."""

from __future__ import annotations

import json
import shutil
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np

from thunderchannel.core.device.base import DeviceClient
from thunderchannel.core.logger import get_logger
from thunderchannel.core.paths import get_error_captures_dir
from thunderchannel.core.vision import (
    MatchResult,
    ScreenDetectionResult,
    ScreenDetector,
    TemplateMatcher,
    TemplateRegistry,
    write_image_png,
)

_logger = get_logger("engine.context")


class TaskStatus(StrEnum):
    """Canonical task lifecycle states defined in STARTUP.md Section 12.3."""

    IDLE = "IDLE"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    WAITING_USER = "WAITING_USER"
    STOPPING = "STOPPING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


TASK_STATUS_LABELS: dict[str, str] = {
    TaskStatus.IDLE: "待机",
    TaskStatus.STARTING: "启动中",
    TaskStatus.RUNNING: "运行中",
    TaskStatus.PAUSED: "已暂停",
    TaskStatus.WAITING_USER: "等待人工确认",
    TaskStatus.STOPPING: "正在停止",
    TaskStatus.COMPLETED: "已完成",
    TaskStatus.CANCELLED: "已手动停止",
    TaskStatus.FAILED: "异常停止",
}


class TaskCancelledError(Exception):
    """Raised internally to unwind cleanly when a user or system stop is requested."""


@dataclass(frozen=True)
class ActionRecord:
    """Audit entry for a recent device or dry-run operation."""

    timestamp: str
    action: str
    detail: str
    dry_run: bool = False


def _prune_old_captures(captures_root: Path, max_keep: int = 30) -> None:
    if not captures_root.is_dir():
        return
    dirs = sorted(
        (p for p in captures_root.iterdir() if p.is_dir()),
        key=lambda p: p.name,
    )
    excess = len(dirs) - max_keep
    for old_dir in dirs[: max(0, excess)]:
        shutil.rmtree(old_dir, ignore_errors=True)


class ExecutionContext:
    """Runtime context shared by a running task, its FSM, and reusable actions."""

    def __init__(
        self,
        task_id: str,
        device: DeviceClient,
        registry: TemplateRegistry,
        matcher: TemplateMatcher,
        screen_detector: ScreenDetector,
        device_lock: threading.RLock | None = None,
        dry_run: bool = False,
        save_error_screenshot: bool = True,
        error_captures_dir: Path | None = None,
        on_frame_captured: Callable[[np.ndarray, float, str], None] | None = None,
        on_screen_detected: Callable[[ScreenDetectionResult], None] | None = None,
        on_pause_changed: Callable[[bool], None] | None = None,
    ) -> None:
        self.task_id = task_id
        self.device = device
        self.registry = registry
        self.matcher = matcher
        self.screen_detector = screen_detector
        self.device_lock = device_lock if device_lock is not None else threading.RLock()
        self.dry_run = dry_run
        self.save_error_screenshot = save_error_screenshot
        self.error_captures_dir = (
            Path(error_captures_dir)
            if error_captures_dir is not None
            else get_error_captures_dir()
        )
        self.on_frame_captured = on_frame_captured
        self.on_screen_detected = on_screen_detected
        self.on_pause_changed = on_pause_changed

        self._stop_event = threading.Event()
        self._resume_event = threading.Event()
        self._resume_event.set()  # Not paused initially

        self.current_state: str = "INIT"
        self.last_frame: np.ndarray | None = None
        self.last_screen: ScreenDetectionResult | None = None
        self.recent_actions: deque[ActionRecord] = deque(maxlen=30)

    @property
    def is_stop_requested(self) -> bool:
        return self._stop_event.is_set()

    @property
    def is_paused(self) -> bool:
        return not self._resume_event.is_set()

    def request_stop(self) -> None:
        """Signal immediate cancellation and unblock any paused wait."""
        self._stop_event.set()
        self._resume_event.set()

    def request_pause(self) -> None:
        if not self._stop_event.is_set() and self._resume_event.is_set():
            self._resume_event.clear()
            if self.on_pause_changed is not None:
                self.on_pause_changed(True)

    def request_resume(self) -> None:
        if not self._resume_event.is_set():
            self._resume_event.set()
            if self.on_pause_changed is not None:
                self.on_pause_changed(False)

    def check_cancelled(self) -> None:
        """Wait while paused; raise ``TaskCancelledError`` if stop was requested."""
        while not self._resume_event.is_set():
            if self._stop_event.is_set():
                raise TaskCancelledError("任务已收到停止指令")
            self._resume_event.wait(timeout=0.1)

        if self._stop_event.is_set():
            raise TaskCancelledError("任务已收到停止指令")

    def record_action(self, action: str, detail: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.recent_actions.append(
            ActionRecord(
                timestamp=stamp,
                action=action,
                detail=detail,
                dry_run=self.dry_run,
            )
        )

    def capture_error_snapshot(
        self,
        reason: str,
        exc: BaseException | None = None,
        extra_matches: dict[str, MatchResult] | None = None,
    ) -> Path | None:
        """Persist screenshot and diagnostic JSON when a task stops abnormally."""
        if not self.save_error_screenshot:
            return None

        try:
            self.error_captures_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            safe_task = "".join(c if c.isalnum() or c in "_-" else "_" for c in self.task_id)
            snap_dir = self.error_captures_dir / f"{stamp}_{safe_task}"
            snap_dir.mkdir(parents=True, exist_ok=True)

            frame = self.last_frame
            if frame is not None and frame.size > 0:
                write_image_png(snap_dir / "screenshot.png", frame)

            matches_source = dict(extra_matches or {})
            if self.last_screen is not None and self.last_screen.matches:
                matches_source.update(self.last_screen.matches)

            serialized_matches: dict[str, Any] = {}
            for tid, mres in matches_source.items():
                serialized_matches[tid] = {
                    "matched": mres.matched,
                    "confidence": round(mres.confidence, 4),
                    "threshold": mres.threshold,
                    "rect": mres.rect,
                    "tap_point": mres.tap_point,
                    "reliable_mapping": mres.reliable_mapping,
                    "mapping_warning": mres.mapping_warning,
                }

            payload = {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "task_id": self.task_id,
                "state": self.current_state,
                "reason": reason,
                "dry_run": self.dry_run,
                "screen_id": self.last_screen.screen_id if self.last_screen else "UNKNOWN",
                "screen_name": self.last_screen.screen_name if self.last_screen else "未知界面",
                "recent_actions": [asdict(rec) for rec in self.recent_actions],
                "template_matches": serialized_matches,
                "exception": (
                    "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                    if exc is not None
                    else ""
                ),
            }
            (snap_dir / "context.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            _prune_old_captures(self.error_captures_dir, max_keep=30)
            _logger.info("已保存异常诊断现场: %s", snap_dir)
            return snap_dir
        except Exception as snap_exc:
            _logger.warning("保存异常诊断现场失败: %s", snap_exc)
            return None
