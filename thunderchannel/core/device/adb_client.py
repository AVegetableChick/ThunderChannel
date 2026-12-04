"""ADB executable discovery and real emulator communication client."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from thunderchannel.core.device.base import (
    DeviceClient,
    DeviceConnectionError,
    DeviceError,
    DeviceInfo,
)
from thunderchannel.core.logger import get_logger

_logger = get_logger("device.adb")

_RESOLUTION_OVERRIDE_RE = re.compile(r"Override size:\s*(\d+)x(\d+)")
_RESOLUTION_PHYSICAL_RE = re.compile(r"Physical size:\s*(\d+)x(\d+)")
_ENDPOINT_RE = re.compile(r"^[A-Za-z0-9._-]+:\d{1,5}$")
_KEYCODE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _subprocess_kwargs() -> dict[str, object]:
    """Return platform-safe subprocess kwargs that suppress console windows on Windows."""
    kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kwargs


def detect_adb_candidates() -> list[Path]:
    """Discover candidate ADB binaries on the host without hardcoding a single port/path."""
    candidates: list[Path] = []
    seen: set[str] = set()

    def _add(path: Path | None) -> None:
        if path is None:
            return
        try:
            resolved = path.expanduser()
        except OSError:
            return
        key = str(resolved).lower()
        if key not in seen and resolved.is_file():
            seen.add(key)
            candidates.append(resolved)

    which_adb = shutil.which("adb")
    if which_adb:
        _add(Path(which_adb))

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        if local_app_data:
            _add(Path(local_app_data) / "Android" / "Sdk" / "platform-tools" / "adb.exe")

        drives = ["C:", "D:", "E:", "F:", "G:"]
        relative_emulator_bins = [
            "MuMu Player 12/shell/adb.exe",
            "MuMu Player 12/nx_main/adb.exe",
            "Program Files/Netease/MuMuPlayer-12.0/shell/adb.exe",
            "Program Files/Netease/MuMuPlayerGlobal-12.0/shell/adb.exe",
            "MuMuPlayer-12.0/shell/adb.exe",
            "LDPlayer/LDPlayer9/adb.exe",
            "LDPlayer/LDPlayer4.0/adb.exe",
            "leidian/LDPlayer9/adb.exe",
            "Nox/bin/nox_adb.exe",
            "Program Files (x86)/Nox/bin/nox_adb.exe",
            "Program Files/BlueStacks_nxt/HD-Adb.exe",
            "Program Files/BlueStacks/HD-Adb.exe",
        ]
        for drive in drives:
            for rel in relative_emulator_bins:
                _add(Path(f"{drive}/{rel}"))

    return candidates


def resolve_adb_path(configured_path: str | None = None) -> str | None:
    """Resolve a usable ADB executable path from config, PATH, or emulator installations."""
    if configured_path:
        cleaned = configured_path.strip()
        if cleaned:
            direct = Path(cleaned)
            if direct.is_file():
                return str(direct)
            found_in_path = shutil.which(cleaned)
            if found_in_path:
                return found_in_path

    candidates = detect_adb_candidates()
    return str(candidates[0]) if candidates else None


def parse_adb_devices(output: str) -> list[DeviceInfo]:
    """Parse ``adb devices -l`` stdout into DeviceInfo records."""
    devices: list[DeviceInfo] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial = parts[0]
        status = parts[1]
        attrs: dict[str, str] = {}
        for token in parts[2:]:
            if ":" in token:
                k, v = token.split(":", 1)
                attrs[k] = v
        devices.append(
            DeviceInfo(
                serial=serial,
                status=status,
                model=attrs.get("model", ""),
                product=attrs.get("product", ""),
                transport_id=attrs.get("transport_id", ""),
            )
        )
    return devices


def parse_wm_size(output: str) -> tuple[int, int] | None:
    """Parse ``adb shell wm size`` output into ``(width, height)``."""
    for pattern in (_RESOLUTION_OVERRIDE_RE, _RESOLUTION_PHYSICAL_RE):
        match = pattern.search(output)
        if match:
            w, h = int(match.group(1)), int(match.group(2))
            if w > 0 and h > 0:
                return (w, h)
    return None


class ADBClient(DeviceClient):
    """ADB-backed device client strictly bound to a single device serial."""

    def __init__(
        self,
        serial: str,
        adb_path: str = "adb",
        command_timeout: float = 10.0,
        screenshot_timeout: float = 15.0,
    ) -> None:
        cleaned_serial = serial.strip()
        if not cleaned_serial:
            raise ValueError("ADB device serial must not be empty")
        self._serial = cleaned_serial
        self._configured_adb_path = adb_path
        self._command_timeout = command_timeout
        self._screenshot_timeout = screenshot_timeout
        self._connected = False

    @property
    def serial(self) -> str:
        return self._serial

    @property
    def device_type(self) -> str:
        return "adb"

    @property
    def adb_executable(self) -> str:
        resolved = resolve_adb_path(self._configured_adb_path)
        if not resolved:
            raise DeviceConnectionError(
                f"未找到可用的 ADB 可执行文件（当前配置: {self._configured_adb_path!r}）"
            )
        return resolved

    @classmethod
    def list_devices(
        cls,
        adb_path: str = "adb",
        timeout: float = 10.0,
    ) -> list[DeviceInfo]:
        """List devices visible to the resolved ADB server."""
        resolved = resolve_adb_path(adb_path)
        if not resolved:
            raise DeviceConnectionError(f"未找到可用的 ADB 可执行文件（当前配置: {adb_path!r}）")
        result = cls._exec([resolved, "devices", "-l"], timeout=timeout, text=True)
        if result.returncode != 0:
            err = (result.stderr or result.stdout or "").strip()
            raise DeviceError(f"adb devices 执行失败: {err or result.returncode}")
        return parse_adb_devices(result.stdout)

    @classmethod
    def connect_endpoint(
        cls,
        endpoint: str,
        adb_path: str = "adb",
        timeout: float = 10.0,
    ) -> str:
        """Run ``adb connect <host:port>`` for network/emulator ADB endpoints."""
        target = endpoint.strip()
        if not _ENDPOINT_RE.match(target):
            raise ValueError(f"无效的 ADB 地址格式（应为 IP:端口）: {endpoint!r}")
        resolved = resolve_adb_path(adb_path)
        if not resolved:
            raise DeviceConnectionError(f"未找到可用的 ADB 可执行文件（当前配置: {adb_path!r}）")
        result = cls._exec([resolved, "connect", target], timeout=timeout, text=True)
        output = (result.stdout or result.stderr or "").strip()
        if result.returncode != 0 or "unable to connect" in output.lower() or "failed" in output.lower():
            raise DeviceConnectionError(f"连接模拟器 {target} 失败: {output or result.returncode}")
        return output

    @staticmethod
    def _exec(
        args: list[str],
        timeout: float,
        text: bool = True,
    ) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                args,
                capture_output=True,
                text=text,
                timeout=timeout,
                check=False,
                **_subprocess_kwargs(),
            )
        except subprocess.TimeoutExpired as exc:
            raise DeviceConnectionError(f"ADB 命令超时 ({timeout:.1f}s): {' '.join(args)}") from exc
        except OSError as exc:
            raise DeviceConnectionError(f"无法启动 ADB 进程: {exc}") from exc

    def _run_device_cmd(
        self,
        subargs: list[str],
        timeout: float | None = None,
        text: bool = True,
    ) -> subprocess.CompletedProcess:
        cmd = [self.adb_executable, "-s", self._serial, *subargs]
        effective_timeout = timeout if timeout is not None else self._command_timeout
        result = self._exec(cmd, timeout=effective_timeout, text=text)
        if result.returncode != 0:
            if text:
                err_text = (result.stderr or result.stdout or "").strip()
            else:
                err_text = (result.stderr or b"").decode("utf-8", errors="replace").strip()
            lower_err = err_text.lower()
            if any(k in lower_err for k in ("not found", "offline", "unauthorized", "closed")):
                self._connected = False
                raise DeviceConnectionError(f"设备 {self._serial} 不可用: {err_text}")
            raise DeviceError(f"ADB 命令失败 ({' '.join(subargs)}): {err_text or result.returncode}")
        return result

    def _verify_online(self) -> DeviceInfo:
        devices = self.list_devices(adb_path=self._configured_adb_path, timeout=self._command_timeout)
        for info in devices:
            if info.serial == self._serial:
                if info.status != "device":
                    self._connected = False
                    raise DeviceConnectionError(
                        f"设备 {self._serial} 状态异常: {info.status}（请检查模拟器授权或重启 ADB 调试）"
                    )
                return info
        self._connected = False
        raise DeviceConnectionError(f"未检测到设备: {self._serial}")

    def connect(self) -> None:
        if _ENDPOINT_RE.match(self._serial):
            self.connect_endpoint(
                self._serial,
                adb_path=self._configured_adb_path,
                timeout=self._command_timeout,
            )
        self._verify_online()
        self._connected = True
        _logger.info("ADB 设备已连接: %s", self._serial)

    def disconnect(self) -> None:
        was_connected = self._connected
        self._connected = False
        if _ENDPOINT_RE.match(self._serial):
            try:
                resolved = resolve_adb_path(self._configured_adb_path)
                if resolved:
                    self._exec([resolved, "disconnect", self._serial], timeout=5.0, text=True)
            except DeviceError as exc:
                _logger.warning("断开 ADB 端口 %s 时出现警告: %s", self._serial, exc)
        if was_connected:
            _logger.info("ADB 设备已断开: %s", self._serial)

    def is_connected(self) -> bool:
        if not self._connected:
            return False
        try:
            self._verify_online()
            return True
        except DeviceError:
            self._connected = False
            return False

    def screenshot(self) -> np.ndarray:
        if not self._connected:
            raise DeviceConnectionError("ADB 设备尚未连接")
        result = self._run_device_cmd(
            ["exec-out", "screencap", "-p"],
            timeout=self._screenshot_timeout,
            text=False,
        )
        raw: bytes = result.stdout or b""
        if not raw:
            raise DeviceError("ADB 截图返回空数据")

        buf = np.frombuffer(raw, dtype=np.uint8)
        image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if image is None and b"\r\n" in raw:
            # Compatibility fallback if an older ADB translates LF -> CRLF
            normalized = raw.replace(b"\r\n", b"\n")
            image = cv2.imdecode(np.frombuffer(normalized, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            raise DeviceError("无法解码 ADB 返回的 PNG 截图数据")
        return image

    def tap(self, x: int, y: int) -> None:
        if not self._connected:
            raise DeviceConnectionError("ADB 设备尚未连接")
        ix, iy = int(x), int(y)
        if ix < 0 or iy < 0:
            raise ValueError(f"点击坐标不能为负: ({ix}, {iy})")
        self._run_device_cmd(["shell", "input", "tap", str(ix), str(iy)])

    def swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 300,
    ) -> None:
        if not self._connected:
            raise DeviceConnectionError("ADB 设备尚未连接")
        coords = (int(x1), int(y1), int(x2), int(y2))
        if any(v < 0 for v in coords):
            raise ValueError(f"滑动坐标不能为负: {coords}")
        dur = max(50, int(duration_ms))
        self._run_device_cmd(
            [
                "shell",
                "input",
                "swipe",
                str(coords[0]),
                str(coords[1]),
                str(coords[2]),
                str(coords[3]),
                str(dur),
            ]
        )

    def keyevent(self, keycode: str | int) -> None:
        if not self._connected:
            raise DeviceConnectionError("ADB 设备尚未连接")
        code_str = str(keycode).strip()
        if not _KEYCODE_RE.match(code_str):
            raise ValueError(f"非法按键代码: {keycode!r}")
        self._run_device_cmd(["shell", "input", "keyevent", code_str])

    def get_resolution(self) -> tuple[int, int]:
        if not self._connected:
            raise DeviceConnectionError("ADB 设备尚未连接")
        result = self._run_device_cmd(["shell", "wm", "size"])
        parsed = parse_wm_size(result.stdout or "")
        if parsed is not None:
            return parsed
        frame = self.screenshot()
        h, w = frame.shape[:2]
        return (int(w), int(h))
