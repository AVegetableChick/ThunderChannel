"""Core device communication abstraction and exceptions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


class DeviceError(RuntimeError):
    """Raised when a device communication or input operation fails."""


class DeviceConnectionError(DeviceError):
    """Raised when a device is disconnected, offline, or unauthorized."""


@dataclass(frozen=True)
class DeviceInfo:
    """Metadata describing a discovered or connected device."""

    serial: str
    status: str  # e.g. "device", "offline", "unauthorized", "mock"
    model: str = ""
    product: str = ""
    transport_id: str = ""


class DeviceClient(ABC):
    """Unified interface for controlling an Android emulator or mock device."""

    @property
    @abstractmethod
    def serial(self) -> str:
        """Return the device serial or endpoint identifier."""

    @property
    @abstractmethod
    def device_type(self) -> str:
        """Return the backend type name (e.g. ``adb`` or ``mock``)."""

    @abstractmethod
    def connect(self) -> None:
        """Establish a connection and verify the device is ready."""

    @abstractmethod
    def disconnect(self) -> None:
        """Disconnect or release resources bound to this device."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if the device is currently online and responsive."""

    @abstractmethod
    def screenshot(self) -> np.ndarray:
        """Capture and return the current screen as a BGR uint8 numpy array."""

    @abstractmethod
    def tap(self, x: int, y: int) -> None:
        """Tap at device pixel coordinates ``(x, y)``."""

    @abstractmethod
    def swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 300,
    ) -> None:
        """Swipe from ``(x1, y1)`` to ``(x2, y2)`` over ``duration_ms`` ms."""

    @abstractmethod
    def keyevent(self, keycode: str | int) -> None:
        """Send an Android keyevent to the device."""

    @abstractmethod
    def get_resolution(self) -> tuple[int, int]:
        """Return ``(width, height)`` of the device display in pixels."""
