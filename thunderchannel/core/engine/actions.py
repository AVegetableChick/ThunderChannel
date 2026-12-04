"""Reusable safe automation primitives (screenshot, template match, tap, swipe, sleep)."""

from __future__ import annotations

import time
from collections.abc import Container

import numpy as np

from thunderchannel.core.engine.context import ExecutionContext
from thunderchannel.core.logger import get_logger
from thunderchannel.core.vision import MatchResult, ScreenDetectionResult, UnreliableResolutionError

_logger = get_logger("engine.actions")


class AutomationActions:
    """High-level device & vision helper bound to an ``ExecutionContext``."""

    def __init__(self, ctx: ExecutionContext) -> None:
        self.ctx = ctx

    def safe_sleep(self, seconds: float) -> None:
        """Sleep up to ``seconds`` while staying responsive to pause and stop signals."""
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            self.ctx.check_cancelled()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(0.05, remaining))

    def capture_frame(self) -> np.ndarray:
        """Capture a screenshot via the serialized device lock and broadcast to preview."""
        self.ctx.check_cancelled()
        start = time.perf_counter()
        with self.ctx.device_lock:
            frame = self.ctx.device.screenshot()
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        self.ctx.last_frame = frame

        if self.ctx.on_frame_captured is not None:
            label = f"{self.ctx.device.device_type.upper()}: {self.ctx.device.serial}"
            self.ctx.on_frame_captured(frame, elapsed_ms, label)
        return frame

    def detect_screen(self, frame: np.ndarray | None = None) -> ScreenDetectionResult:
        """Capture (if needed) and identify the current screen state."""
        target_frame = frame if frame is not None else self.capture_frame()
        res = self.ctx.screen_detector.detect(target_frame)
        self.ctx.last_screen = res
        if self.ctx.on_screen_detected is not None:
            self.ctx.on_screen_detected(res)
        return res

    def find_template(
        self,
        template_id: str,
        frame: np.ndarray | None = None,
    ) -> MatchResult | None:
        """Match a registered template against ``frame`` (or a new screenshot)."""
        self.ctx.check_cancelled()
        spec = self.ctx.registry.get(template_id)
        if spec is None:
            return None
        img_path = self.ctx.registry.resolve_image_path(template_id)
        if not img_path.is_file():
            return None

        target_frame = frame if frame is not None else self.capture_frame()
        res = self.ctx.matcher.match(target_frame, spec, template_source=img_path)
        if not res.reliable_mapping:
            raise UnreliableResolutionError(
                res.mapping_warning or "分辨率与参考模板不兼容，拒绝继续自动化操作"
            )
        return res

    def wait_template(
        self,
        template_id: str,
        timeout_s: float = 8.0,
        poll_s: float = 0.6,
    ) -> MatchResult | None:
        """Poll screenshots until ``template_id`` matches or ``timeout_s`` expires."""
        deadline = time.monotonic() + max(0.1, timeout_s)
        while True:
            res = self.find_template(template_id)
            if res is not None and res.matched:
                return res
            if time.monotonic() >= deadline:
                return res
            self.safe_sleep(poll_s)

    def wait_until_disappears(
        self,
        template_id: str,
        timeout_s: float = 6.0,
        poll_s: float = 0.5,
    ) -> bool:
        """Poll until ``template_id`` is no longer matched on screen."""
        deadline = time.monotonic() + max(0.1, timeout_s)
        while True:
            res = self.find_template(template_id)
            if res is None or not res.matched:
                return True
            if time.monotonic() >= deadline:
                return False
            self.safe_sleep(poll_s)

    def wait_screen(
        self,
        target_screens: Container[str],
        timeout_s: float = 10.0,
        poll_s: float = 0.6,
    ) -> ScreenDetectionResult:
        """Poll until detected screen_id is in ``target_screens`` or timeout expires."""
        deadline = time.monotonic() + max(0.1, timeout_s)
        while True:
            det = self.detect_screen()
            if det.screen_id in target_screens:
                return det
            if time.monotonic() >= deadline:
                return det
            self.safe_sleep(poll_s)

    def tap(self, x: int, y: int, reason: str = "") -> None:
        """Execute a device tap (or log only in Dry Run mode) if not cancelled."""
        self.ctx.check_cancelled()
        ix, iy = int(x), int(y)
        desc = f"({ix}, {iy})" + (f" [{reason}]" if reason else "")
        self.ctx.record_action("tap", desc)

        if self.ctx.dry_run:
            _logger.info("[Dry Run] 拟点击坐标 %s", desc)
            return

        with self.ctx.device_lock:
            self.ctx.device.tap(ix, iy)
        _logger.debug("执行点击 %s", desc)

    def swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 400,
        reason: str = "",
    ) -> None:
        """Execute a device swipe (or log only in Dry Run mode) if not cancelled."""
        self.ctx.check_cancelled()
        coords = (int(x1), int(y1), int(x2), int(y2))
        dur = max(50, int(duration_ms))
        desc = (
            f"({coords[0]}, {coords[1]}) -> ({coords[2]}, {coords[3]}), {dur}ms"
            + (f" [{reason}]" if reason else "")
        )
        self.ctx.record_action("swipe", desc)

        if self.ctx.dry_run:
            _logger.info("[Dry Run] 拟滑动屏幕 %s", desc)
            return

        with self.ctx.device_lock:
            self.ctx.device.swipe(*coords, duration_ms=dur)
        _logger.debug("执行滑动 %s", desc)

    def press_back(self, reason: str = "") -> None:
        """Send Android KEYCODE_BACK (or log only in Dry Run mode)."""
        self.ctx.check_cancelled()
        desc = f"KEYCODE_BACK{f' [{reason}]' if reason else ''}"
        self.ctx.record_action("keyevent", desc)

        if self.ctx.dry_run:
            _logger.info("[Dry Run] 拟发送返回键 %s", desc)
            return

        with self.ctx.device_lock:
            self.ctx.device.keyevent("KEYCODE_BACK")

    def click_template(
        self,
        template_id: str,
        frame: np.ndarray | None = None,
        reason: str = "",
    ) -> MatchResult | None:
        """Find ``template_id`` and tap its mapped ``tap_point`` when matched."""
        res = self.find_template(template_id, frame=frame)
        if res is None or not res.matched or res.tap_point is None:
            return res
        label = reason or template_id
        self.tap(res.tap_point[0], res.tap_point[1], reason=label)
        return res

    def click_if_exists(
        self,
        template_id: str,
        frame: np.ndarray | None = None,
        reason: str = "",
    ) -> bool:
        """Click ``template_id`` if present on screen; return True if clicked."""
        res = self.click_template(template_id, frame=frame, reason=reason)
        return bool(res is not None and res.matched and res.tap_point is not None)
