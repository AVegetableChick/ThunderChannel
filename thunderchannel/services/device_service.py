"""Asynchronous device management service running ADB/Mock calls on a worker thread."""

from __future__ import annotations

import threading
import time

import numpy as np
from PySide6.QtCore import QMetaObject, QObject, Qt, QThread, QTimer, Signal, Slot

from thunderchannel.core.device import (
    ADBClient,
    DeviceClient,
    DeviceConnectionError,
    DeviceError,
    DeviceInfo,
    MockDevice,
    detect_adb_candidates,
)
from thunderchannel.core.logger import get_logger

_logger = get_logger("services.device")


class _DeviceWorker(QObject):
    """Worker running serialized device operations on a dedicated QThread."""

    adb_detected = Signal(list)  # list[str]
    devices_scanned = Signal(list)  # list[DeviceInfo]
    connection_changed = Signal(bool, str, object, str)  # connected, serial, resolution, mode
    screenshot_ready = Signal(object, float, str)  # np.ndarray, latency_ms, source_label
    action_finished = Signal(str, bool, str)  # action, ok, detail
    error_occurred = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._client: DeviceClient | None = None
        self._lock = threading.RLock()
        self._closing = False

    def get_client_and_lock(self) -> tuple[DeviceClient | None, threading.RLock]:
        """Thread-safe accessor allowing TaskService to share the active client serially."""
        with self._lock:
            return self._client, self._lock

    def _safe_disconnect_current(self) -> None:
        with self._lock:
            if self._client is not None:
                try:
                    self._client.disconnect()
                except Exception as exc:
                    _logger.warning("断开设备时出现异常: %s", exc)
                finally:
                    self._client = None

    @Slot()
    def detect_adb(self) -> None:
        candidates = [str(p) for p in detect_adb_candidates()]
        self.adb_detected.emit(candidates)

    @Slot(str)
    def scan_devices(self, adb_path: str) -> None:
        try:
            devices = ADBClient.list_devices(adb_path=adb_path, auto_connect_local=True)
            self.devices_scanned.emit(devices)
            _logger.info("ADB 设备扫描完成，共发现 %d 个设备", len(devices))
        except DeviceError as exc:
            _logger.warning("扫描 ADB 设备失败: %s", exc)
            self.devices_scanned.emit([])
            self.error_occurred.emit(str(exc))

    @Slot(str, str)
    def connect_adb(self, adb_path: str, serial: str) -> None:
        self._safe_disconnect_current()
        try:
            client = ADBClient(serial=serial, adb_path=adb_path)
            client.connect()
            resolution = client.get_resolution()
            with self._lock:
                self._client = client
            self.connection_changed.emit(True, client.serial, resolution, "adb")
            self.capture_screenshot()
        except (DeviceError, ValueError) as exc:
            _logger.error("连接 ADB 设备失败 (%s): %s", serial, exc)
            self.connection_changed.emit(False, "", None, "")
            self.error_occurred.emit(str(exc))

    @Slot(int, int)
    def connect_mock(self, width: int, height: int) -> None:
        self._safe_disconnect_current()
        try:
            client = MockDevice(serial=f"mock-{width}x{height}", resolution=(width, height))
            client.connect()
            resolution = client.get_resolution()
            with self._lock:
                self._client = client
            _logger.info("已连接 Mock 演示设备: %s (%dx%d)", client.serial, width, height)
            self.connection_changed.emit(True, client.serial, resolution, "mock")
            self.capture_screenshot()
        except Exception as exc:
            _logger.error("启动 Mock 设备失败: %s", exc)
            self.connection_changed.emit(False, "", None, "")
            self.error_occurred.emit(str(exc))

    @Slot()
    def disconnect_device(self) -> None:
        self._safe_disconnect_current()
        self.connection_changed.emit(False, "", None, "")

    @Slot()
    def capture_screenshot(self) -> None:
        with self._lock:
            client = self._client
        if client is None or self._closing:
            return

        start = time.perf_counter()
        try:
            frame = client.screenshot()
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            label = f"{client.device_type.upper()}: {client.serial}"
            self.screenshot_ready.emit(frame, elapsed_ms, label)
        except DeviceConnectionError as exc:
            _logger.error("设备连接中断: %s", exc)
            self._safe_disconnect_current()
            self.connection_changed.emit(False, "", None, "")
            self.error_occurred.emit(str(exc))
        except DeviceError as exc:
            _logger.warning("获取截图失败: %s", exc)
            self.error_occurred.emit(str(exc))

    @Slot(int, int)
    def perform_tap(self, x: int, y: int) -> None:
        with self._lock:
            client = self._client
        if client is None:
            self.action_finished.emit("tap", False, "尚未连接设备")
            return
        try:
            client.tap(x, y)
            _logger.info("已发送点击测试: (%d, %d)", x, y)
            self.action_finished.emit("tap", True, f"点击 ({x}, {y}) 已发送")
            self.capture_screenshot()
        except DeviceConnectionError as exc:
            self._safe_disconnect_current()
            self.connection_changed.emit(False, "", None, "")
            self.action_finished.emit("tap", False, str(exc))
            self.error_occurred.emit(str(exc))
        except (DeviceError, ValueError) as exc:
            self.action_finished.emit("tap", False, str(exc))
            self.error_occurred.emit(str(exc))

    @Slot(int, int, int, int, int)
    def perform_swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        with self._lock:
            client = self._client
        if client is None:
            self.action_finished.emit("swipe", False, "尚未连接设备")
            return
        try:
            client.swipe(x1, y1, x2, y2, duration_ms=duration_ms)
            _logger.info("已发送滑动测试: (%d, %d) -> (%d, %d), %dms", x1, y1, x2, y2, duration_ms)
            self.action_finished.emit(
                "swipe", True, f"滑动 ({x1}, {y1}) -> ({x2}, {y2}) 已发送"
            )
            self.capture_screenshot()
        except DeviceConnectionError as exc:
            self._safe_disconnect_current()
            self.connection_changed.emit(False, "", None, "")
            self.action_finished.emit("swipe", False, str(exc))
            self.error_occurred.emit(str(exc))
        except (DeviceError, ValueError) as exc:
            self.action_finished.emit("swipe", False, str(exc))
            self.error_occurred.emit(str(exc))

    @Slot()
    def prepare_shutdown(self) -> None:
        self._closing = True
        self._safe_disconnect_current()


class DeviceService(QObject):
    """Main-thread facade managing device connections and live screenshot polling."""

    adb_detected = Signal(list)
    devices_scanned = Signal(list)
    connection_changed = Signal(bool, str, object, str)
    screenshot_ready = Signal(object, float, str)
    action_finished = Signal(str, bool, str)
    error_occurred = Signal(str)

    _req_detect_adb = Signal()
    _req_scan_devices = Signal(str)
    _req_connect_adb = Signal(str, str)
    _req_connect_mock = Signal(int, int)
    _req_disconnect = Signal()
    _req_screenshot = Signal()
    _req_tap = Signal(int, int)
    _req_swipe = Signal(int, int, int, int, int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._connected = False
        self._mode = ""
        self._serial = ""
        self._resolution: tuple[int, int] | None = None
        self._screenshot_inflight = False
        self._last_frame: np.ndarray | None = None
        self._paused_preview_interval_ms: int | None = None
        self._shutdown_done = False

        self._thread = QThread(self)
        self._worker = _DeviceWorker()
        self._worker.moveToThread(self._thread)

        # Requests (main -> worker)
        self._req_detect_adb.connect(self._worker.detect_adb, Qt.ConnectionType.QueuedConnection)
        self._req_scan_devices.connect(self._worker.scan_devices, Qt.ConnectionType.QueuedConnection)
        self._req_connect_adb.connect(self._worker.connect_adb, Qt.ConnectionType.QueuedConnection)
        self._req_connect_mock.connect(self._worker.connect_mock, Qt.ConnectionType.QueuedConnection)
        self._req_disconnect.connect(
            self._worker.disconnect_device, Qt.ConnectionType.QueuedConnection
        )
        self._req_screenshot.connect(
            self._worker.capture_screenshot, Qt.ConnectionType.QueuedConnection
        )
        self._req_tap.connect(self._worker.perform_tap, Qt.ConnectionType.QueuedConnection)
        self._req_swipe.connect(self._worker.perform_swipe, Qt.ConnectionType.QueuedConnection)

        # Responses (worker -> main)
        self._worker.adb_detected.connect(self.adb_detected)
        self._worker.devices_scanned.connect(self.devices_scanned)
        self._worker.connection_changed.connect(self._on_worker_connection_changed)
        self._worker.screenshot_ready.connect(self._on_worker_screenshot_ready)
        self._worker.action_finished.connect(self.action_finished)
        self._worker.error_occurred.connect(self._on_worker_error)

        self._preview_timer = QTimer(self)
        self._preview_timer.timeout.connect(self.refresh_screenshot)

        self._thread.start()

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def current_serial(self) -> str:
        return self._serial

    @property
    def current_mode(self) -> str:
        return self._mode

    @property
    def current_resolution(self) -> tuple[int, int] | None:
        return self._resolution

    @property
    def last_frame(self) -> np.ndarray | None:
        return self._last_frame

    @property
    def is_preview_active(self) -> bool:
        return self._preview_timer.isActive()

    def detect_adb(self) -> None:
        self._req_detect_adb.emit()

    def scan_devices(self, adb_path: str) -> None:
        self._req_scan_devices.emit(adb_path)

    def connect_adb(self, adb_path: str, serial: str) -> None:
        self._preview_timer.stop()
        self._req_connect_adb.emit(adb_path, serial)

    def connect_mock(self, resolution: tuple[int, int] = (720, 1280)) -> None:
        self._preview_timer.stop()
        self._req_connect_mock.emit(int(resolution[0]), int(resolution[1]))

    def disconnect_device(self) -> None:
        self._preview_timer.stop()
        self._screenshot_inflight = False
        self._req_disconnect.emit()

    def refresh_screenshot(self) -> None:
        if not self._connected or self._screenshot_inflight:
            return
        self._screenshot_inflight = True
        self._req_screenshot.emit()

    def start_preview(self, interval_seconds: float = 1.0) -> None:
        interval_ms = max(100, int(interval_seconds * 1000))
        self._preview_timer.start(interval_ms)
        if self._connected:
            self.refresh_screenshot()

    def stop_preview(self) -> None:
        self._preview_timer.stop()

    def set_preview_interval(self, interval_seconds: float) -> None:
        ms = max(100, int(interval_seconds * 1000))
        if self._preview_timer.isActive():
            self._preview_timer.start(ms)
        if self._paused_preview_interval_ms is not None:
            self._paused_preview_interval_ms = ms

    def acquire_client_for_task(self) -> tuple[DeviceClient, threading.RLock] | None:
        """Return ``(client, lock)`` if a device is connected, else ``None``."""
        client, lock = self._worker.get_client_and_lock()
        if client is None or not self._connected:
            return None
        return client, lock

    def suspend_preview_for_task(self) -> None:
        """Temporarily pause timer-based preview polling while a task feeds frames."""
        if self._preview_timer.isActive():
            self._paused_preview_interval_ms = self._preview_timer.interval()
            self._preview_timer.stop()
        else:
            self._paused_preview_interval_ms = None

    def resume_preview_after_task(self) -> None:
        """Restore timer-based preview polling if it was active before the task."""
        if self._paused_preview_interval_ms is not None and self._connected:
            self._preview_timer.start(self._paused_preview_interval_ms)
        self._paused_preview_interval_ms = None

    @Slot(object, float, str)
    def publish_external_frame(
        self,
        frame: object,
        latency_ms: float,
        source_label: str,
    ) -> None:
        """Broadcast a screenshot captured by TaskService to PreviewPanel without re-polling."""
        if isinstance(frame, np.ndarray):
            self._last_frame = frame
        self.screenshot_ready.emit(frame, latency_ms, source_label)

    def test_tap(self, x: int, y: int) -> None:
        self._req_tap.emit(int(x), int(y))

    def test_swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 300,
    ) -> None:
        self._req_swipe.emit(int(x1), int(y1), int(x2), int(y2), int(duration_ms))

    @Slot(bool, str, object, str)
    def _on_worker_connection_changed(
        self,
        connected: bool,
        serial: str,
        resolution: object,
        mode: str,
    ) -> None:
        self._connected = connected
        self._serial = serial
        self._resolution = resolution if isinstance(resolution, tuple) else None
        self._mode = mode
        if not connected:
            self._preview_timer.stop()
            self._screenshot_inflight = False
        self.connection_changed.emit(connected, serial, resolution, mode)

    @Slot(object, float, str)
    def _on_worker_screenshot_ready(
        self,
        frame: object,
        latency_ms: float,
        source_label: str,
    ) -> None:
        self._screenshot_inflight = False
        if isinstance(frame, np.ndarray):
            self._last_frame = frame
        self.screenshot_ready.emit(frame, latency_ms, source_label)

    @Slot(str)
    def _on_worker_error(self, message: str) -> None:
        self._screenshot_inflight = False
        self.error_occurred.emit(message)

    def shutdown(self) -> None:
        """Stop preview polling and cleanly terminate the worker thread."""
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._preview_timer.stop()
        if self._thread.isRunning():
            QMetaObject.invokeMethod(
                self._worker,
                "prepare_shutdown",
                Qt.ConnectionType.BlockingQueuedConnection,
            )
            self._thread.quit()
            self._thread.wait(3000)
        self._worker.deleteLater()
