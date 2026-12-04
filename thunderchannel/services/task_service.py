"""Background automation task lifecycle and QThread worker service."""

from __future__ import annotations

import threading
import time
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from thunderchannel.core.config.models import AppConfig
from thunderchannel.core.engine import ExecutionContext, TaskStatus
from thunderchannel.core.logger import get_logger
from thunderchannel.core.vision import ScreenDetectionResult, TemplateMatcher, TemplateRegistry
from thunderchannel.game import create_game_screen_detector
from thunderchannel.services.device_service import DeviceService
from thunderchannel.tasks.base_task import BaseTask, TaskResult
from thunderchannel.tasks.dungeon import DungeonTask

_logger = get_logger("services.task")


class TaskService(QObject):
    """Main-thread controller managing serial task execution on a worker thread."""

    status_changed = Signal(str)  # TaskStatus value
    stats_updated = Signal(dict)  # plain dict snapshot
    screen_changed = Signal(str, str, float)  # screen_id, screen_name, confidence
    task_finished = Signal(str, str, str)  # status, stop_reason, error_capture_dir

    _worker_frame = Signal(object, float, str)
    _worker_screen = Signal(str, str, float)
    _worker_stats = Signal(dict)
    _worker_pause = Signal(bool)
    _worker_done = Signal(object)  # TaskResult

    def __init__(
        self,
        device_service: DeviceService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.device_service = device_service

        self._status: TaskStatus = TaskStatus.IDLE
        self._active_task: BaseTask | None = None
        self._active_ctx: ExecutionContext | None = None
        self._runner_thread: threading.Thread | None = None
        self._started_wall_monotonic: float = 0.0
        self._last_stats: dict[str, Any] = {}
        self._shutdown_done = False

        # Cross-thread Qt signal relays
        self._worker_frame.connect(self.device_service.publish_external_frame)
        self._worker_screen.connect(self.screen_changed)
        self._worker_stats.connect(self._on_worker_stats)
        self._worker_pause.connect(self._on_worker_pause_changed)
        self._worker_done.connect(self._on_worker_done)

        # Disconnect safety: automatically stop running task if device disconnects
        self.device_service.connection_changed.connect(self._on_device_connection_changed)

        # 1s UI ticker for smooth runtime clock updates
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._on_clock_tick)

    @property
    def status(self) -> TaskStatus:
        return self._status

    @property
    def is_running_or_active(self) -> bool:
        return self._status in {
            TaskStatus.STARTING,
            TaskStatus.RUNNING,
            TaskStatus.PAUSED,
            TaskStatus.WAITING_USER,
            TaskStatus.STOPPING,
        }

    @property
    def active_task_name(self) -> str:
        return self._active_task.name if self._active_task is not None else "无"

    @property
    def last_stats(self) -> dict[str, Any]:
        return dict(self._last_stats)

    def _set_status(self, new_status: TaskStatus) -> None:
        if self._status != new_status:
            self._status = new_status
            self.status_changed.emit(new_status.value)

    def start_dungeon_task(
        self,
        config: AppConfig,
        registry: TemplateRegistry | None = None,
        poll_interval_s: float = 0.8,
    ) -> tuple[bool, str]:
        """Start ``DungeonTask`` asynchronously if idle and a device is connected."""
        if self.is_running_or_active:
            return False, "当前已有正在运行的任务，请先停止后再启动"

        leased = self.device_service.acquire_client_for_task()
        if leased is None:
            return False, "尚未连接模拟器或 Mock 设备，请先在「模拟器连接」页面连接设备"

        device_client, device_lock = leased
        tpl_registry = registry if registry is not None else TemplateRegistry()
        tpl_registry.reload()
        matcher = TemplateMatcher()
        detector = create_game_screen_detector(tpl_registry, matcher=matcher)

        task = DungeonTask(
            settings=config.dungeon.model_copy(deep=True),
            poll_interval_s=poll_interval_s,
        )

        ctx = ExecutionContext(
            task_id=task.task_id,
            device=device_client,
            registry=tpl_registry,
            matcher=matcher,
            screen_detector=detector,
            device_lock=device_lock,
            dry_run=config.dungeon.dry_run,
            save_error_screenshot=config.logging.save_error_screenshot,
            on_frame_captured=lambda f, ms, lbl: self._worker_frame.emit(f, ms, lbl),
            on_screen_detected=self._emit_screen_from_worker,
            on_pause_changed=lambda paused: self._worker_pause.emit(paused),
        )

        # Pre-validate synchronously so missing-template errors give instant UI feedback
        try:
            task.validate(ctx)
        except Exception as exc:
            return False, str(exc)

        task.set_stats_callback(lambda snap: self._worker_stats.emit(snap))

        self._active_task = task
        self._active_ctx = ctx
        self._started_wall_monotonic = time.monotonic()
        self.device_service.suspend_preview_for_task()
        self._set_status(TaskStatus.STARTING)
        self._clock_timer.start()

        def _thread_entry() -> None:
            result = task.execute(ctx)
            self._worker_done.emit(result)

        self._runner_thread = threading.Thread(
            target=_thread_entry,
            name="ThunderChannel-TaskWorker",
            daemon=True,
        )
        self._set_status(TaskStatus.RUNNING)
        self._runner_thread.start()
        return True, "副本挂机任务已启动"

    def _emit_screen_from_worker(self, res: ScreenDetectionResult) -> None:
        self._worker_screen.emit(res.screen_id, res.screen_name, res.confidence)

    def pause_task(self) -> None:
        if self._active_ctx is not None and self._status == TaskStatus.RUNNING:
            self._active_ctx.request_pause()
            _logger.info("已暂停当前挂机任务")

    def resume_task(self) -> None:
        if self._active_ctx is not None and self._status == TaskStatus.PAUSED:
            self._active_ctx.request_resume()
            _logger.info("已恢复继续当前挂机任务")

    def toggle_pause(self) -> None:
        if self._status == TaskStatus.RUNNING:
            self.pause_task()
        elif self._status == TaskStatus.PAUSED:
            self.resume_task()

    def stop_task(self) -> None:
        """Immediately transition to STOPPING and signal the worker to stop submitting actions."""
        if self._active_ctx is None or not self.is_running_or_active:
            return
        if self._status != TaskStatus.STOPPING:
            _logger.info("收到停止指令，正在安全停止任务...")
            self._set_status(TaskStatus.STOPPING)
        self._active_ctx.request_stop()

    @Slot(bool, str, object, str)
    def _on_device_connection_changed(
        self,
        connected: bool,
        _serial: str,
        _resolution: object,
        _mode: str,
    ) -> None:
        if not connected and self.is_running_or_active:
            _logger.warning("检测到设备连接断开，正在安全停止挂机任务")
            self.stop_task()

    @Slot(bool)
    def _on_worker_pause_changed(self, paused: bool) -> None:
        if self._status == TaskStatus.STOPPING:
            return
        self._set_status(TaskStatus.PAUSED if paused else TaskStatus.RUNNING)

    @Slot(dict)
    def _on_worker_stats(self, snap: dict[str, Any]) -> None:
        self._last_stats = dict(snap)
        self.stats_updated.emit(dict(snap))

    @Slot()
    def _on_clock_tick(self) -> None:
        if self._active_task is not None and self.is_running_or_active:
            snap = self._active_task.stats_snapshot()
            self._last_stats = dict(snap)
            self.stats_updated.emit(dict(snap))

    @Slot(object)
    def _on_worker_done(self, result_obj: object) -> None:
        self._clock_timer.stop()
        self.device_service.resume_preview_after_task()

        if isinstance(result_obj, TaskResult):
            self._last_stats = dict(result_obj.stats)
            self.stats_updated.emit(dict(result_obj.stats))
            self._set_status(result_obj.status)
            err_dir = str(result_obj.error_capture_dir) if result_obj.error_capture_dir else ""
            self.task_finished.emit(
                result_obj.status.value,
                result_obj.stop_reason,
                err_dir,
            )
        else:
            self._set_status(TaskStatus.IDLE)

        self._active_ctx = None
        self._active_task = None

    def shutdown(self, wait_timeout_s: float = 4.0) -> None:
        """Stop active task cleanly and wait for worker thread exit before window close."""
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._clock_timer.stop()
        if self._active_ctx is not None:
            self._active_ctx.request_stop()
        if self._runner_thread is not None and self._runner_thread.is_alive():
            self._runner_thread.join(timeout=max(0.5, wait_timeout_s))
        self._active_ctx = None
        self._active_task = None
