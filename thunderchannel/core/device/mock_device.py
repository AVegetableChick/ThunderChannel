"""Mock device client for UI development and testing without an emulator."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

from thunderchannel.core.device.base import DeviceClient, DeviceConnectionError


@dataclass(frozen=True)
class MockInputEvent:
    """Recorded input event on a MockDevice."""

    kind: str
    coords: tuple[int | str, ...]
    timestamp: float


class MockDevice(DeviceClient):
    """In-memory simulated Android device generating live diagnostic frames."""

    def __init__(
        self,
        serial: str = "mock-720x1280",
        resolution: tuple[int, int] = (720, 1280),
        frames: list[np.ndarray] | None = None,
    ) -> None:
        width, height = resolution
        if width <= 0 or height <= 0:
            raise ValueError("MockDevice resolution must be positive")
        self._serial = serial
        self._resolution = (int(width), int(height))
        self._connected = False
        self._frame_index = 0
        self._lock = threading.Lock()
        self._preset_frames = [frame.copy() for frame in frames] if frames else None
        self.events: deque[MockInputEvent] = deque(maxlen=20)

    @property
    def serial(self) -> str:
        return self._serial

    @property
    def device_type(self) -> str:
        return "mock"

    def connect(self) -> None:
        with self._lock:
            self._connected = True

    def disconnect(self) -> None:
        with self._lock:
            self._connected = False

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def simulate_disconnect(self) -> None:
        """Simulate an unexpected disconnection for testing."""
        self.disconnect()

    def get_resolution(self) -> tuple[int, int]:
        if not self.is_connected():
            raise DeviceConnectionError("MockDevice is not connected")
        return self._resolution

    def screenshot(self) -> np.ndarray:
        with self._lock:
            if not self._connected:
                raise DeviceConnectionError("MockDevice is not connected")

            self._frame_index += 1
            if self._preset_frames:
                frame = self._preset_frames[(self._frame_index - 1) % len(self._preset_frames)]
                return frame.copy()

            return self._render_diagnostic_frame(self._frame_index)

    def tap(self, x: int, y: int) -> None:
        with self._lock:
            if not self._connected:
                raise DeviceConnectionError("MockDevice is not connected")
            self.events.append(MockInputEvent("tap", (int(x), int(y)), time.monotonic()))

    def swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 300,
    ) -> None:
        with self._lock:
            if not self._connected:
                raise DeviceConnectionError("MockDevice is not connected")
            self.events.append(
                MockInputEvent(
                    "swipe",
                    (int(x1), int(y1), int(x2), int(y2), int(duration_ms)),
                    time.monotonic(),
                )
            )

    def keyevent(self, keycode: str | int) -> None:
        with self._lock:
            if not self._connected:
                raise DeviceConnectionError("MockDevice is not connected")
            self.events.append(MockInputEvent("keyevent", (str(keycode),), time.monotonic()))

    def _render_diagnostic_frame(self, frame_no: int) -> np.ndarray:
        width, height = self._resolution
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        # Subtle dark slate gradient background
        y_grad = np.linspace(22, 46, height, dtype=np.uint8)[:, None]
        frame[:, :, 0] = y_grad + 10
        frame[:, :, 1] = y_grad + 4
        frame[:, :, 2] = y_grad

        # Subtle grid lines
        step = max(60, min(width, height) // 8)
        for gx in range(step, width, step):
            cv2.line(frame, (gx, 0), (gx, height), (45, 55, 72), 1)
        for gy in range(step, height, step):
            cv2.line(frame, (0, gy), (width, gy), (45, 55, 72), 1)

        # Header banner
        cv2.rectangle(frame, (24, 24), (width - 24, 150), (35, 48, 68), -1)
        cv2.rectangle(frame, (24, 24), (width - 24, 150), (80, 140, 210), 2)
        cv2.putText(
            frame,
            "ThunderChannel MockDevice",
            (44, 72),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (235, 242, 250),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"Resolution: {width}x{height}  Frame: #{frame_no}",
            (44, 118),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (150, 200, 255),
            1,
            cv2.LINE_AA,
        )

        # Moving indicator bar so live preview updates are clearly visible
        bar_y = 200
        track_w = max(120, width - 96)
        cursor_x = 48 + ((frame_no * 28) % track_w)
        cv2.rectangle(frame, (48, bar_y), (width - 48, bar_y + 18), (45, 60, 82), -1)
        cv2.circle(frame, (cursor_x, bar_y + 9), 12, (95, 210, 165), -1)

        # Static deterministic mock controls (sprite-scaled like game UI atlas) for crop & match testing
        sx = width / 720.0
        sy = height / 1280.0

        btn1_ref = np.zeros((90, 360, 3), dtype=np.uint8)
        btn1_ref[:, :] = (32, 92, 168)
        cv2.rectangle(btn1_ref, (2, 2), (357, 87), (110, 190, 255), 3)
        cv2.putText(
            btn1_ref,
            "MOCK START BTN",
            (48, 56),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (245, 250, 255),
            2,
            cv2.LINE_AA,
        )
        b1_x1, b1_y1 = int(round(180 * sx)), int(round(520 * sy))
        b1_w, b1_h = max(1, int(round(360 * sx))), max(1, int(round(90 * sy)))
        frame[b1_y1 : b1_y1 + b1_h, b1_x1 : b1_x1 + b1_w] = (
            btn1_ref
            if (b1_w, b1_h) == (360, 90)
            else cv2.resize(btn1_ref, (b1_w, b1_h), interpolation=cv2.INTER_LINEAR)
        )

        btn2_ref = np.zeros((76, 300, 3), dtype=np.uint8)
        btn2_ref[:, :] = (42, 108, 82)
        cv2.rectangle(btn2_ref, (2, 2), (297, 73), (125, 225, 175), 3)
        cv2.putText(
            btn2_ref,
            "MOCK REWARD",
            (54, 48),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (240, 252, 245),
            2,
            cv2.LINE_AA,
        )
        b2_x1, b2_y1 = int(round(210 * sx)), int(round(680 * sy))
        b2_w, b2_h = max(1, int(round(300 * sx))), max(1, int(round(76 * sy)))
        frame[b2_y1 : b2_y1 + b2_h, b2_x1 : b2_x1 + b2_w] = (
            btn2_ref
            if (b2_w, b2_h) == (300, 76)
            else cv2.resize(btn2_ref, (b2_w, b2_h), interpolation=cv2.INTER_LINEAR)
        )

        # Draw recent tap/swipe markers for interactive feedback
        now = time.monotonic()
        recent = [ev for ev in self.events if now - ev.timestamp < 8.0]
        for idx, ev in enumerate(recent[-5:]):
            if ev.kind == "tap":
                tx, ty = ev.coords
                cv2.circle(frame, (tx, ty), 22, (80, 190, 255), 3)
                cv2.circle(frame, (tx, ty), 5, (255, 255, 255), -1)
                cv2.putText(
                    frame,
                    f"TAP ({tx},{ty})",
                    (min(tx + 14, max(20, width - 190)), max(30, ty - 12)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (120, 220, 255),
                    1,
                    cv2.LINE_AA,
                )
            elif ev.kind == "swipe":
                x1, y1, x2, y2, _dur = ev.coords
                cv2.arrowedLine(frame, (x1, y1), (x2, y2), (120, 235, 160), 3, tipLength=0.12)
                cv2.putText(
                    frame,
                    f"SWIPE ({x1},{y1})->({x2},{y2})",
                    (28, height - 48 - idx * 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (130, 240, 175),
                    1,
                    cv2.LINE_AA,
                )

        cv2.putText(
            frame,
            "Demo Mode - Not Real Game Screen",
            (40, height - 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (160, 175, 195),
            1,
            cv2.LINE_AA,
        )
        return frame
