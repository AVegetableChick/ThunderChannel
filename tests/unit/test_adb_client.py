"""Unit tests for ADBClient and ADB output parsing (mocking subprocess)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest

from thunderchannel.core.device import (
    ADBClient,
    DeviceConnectionError,
    DeviceError,
    parse_adb_devices,
    parse_wm_size,
    resolve_adb_path,
)
from thunderchannel.core.device.adb_client import discover_emulator_config_ports


def _encode_dummy_png(width: int = 120, height: int = 200) -> bytes:
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :, 1] = 180
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_parse_adb_devices_handles_states() -> None:
    raw = (
        "List of devices attached\n"
        "* daemon started successfully\n"
        "127.0.0.1:16384\tdevice product:cancro model:MuMu12 transport_id:1\n"
        "emulator-5554\toffline\n"
        "ABCD1234\tunauthorized\n"
    )
    devices = parse_adb_devices(raw)
    assert len(devices) == 3
    assert devices[0].serial == "127.0.0.1:16384"
    assert devices[0].status == "device"
    assert devices[0].model == "MuMu12"
    assert devices[1].status == "offline"
    assert devices[2].status == "unauthorized"


def test_parse_wm_size_prefers_override() -> None:
    assert parse_wm_size("Physical size: 1080x1920\n") == (1080, 1920)
    assert parse_wm_size("Physical size: 1080x1920\nOverride size: 720x1280\n") == (720, 1280)
    assert parse_wm_size("unexpected output") is None


def test_resolve_adb_path_uses_existing_file(tmp_path: Path) -> None:
    fake_adb = tmp_path / "adb.exe"
    fake_adb.write_text("", encoding="utf-8")
    assert resolve_adb_path(str(fake_adb)) == str(fake_adb)


def test_adb_client_connect_screenshot_and_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_adb = tmp_path / "adb.exe"
    fake_adb.write_text("", encoding="utf-8")
    png_bytes = _encode_dummy_png(72, 128)
    calls: list[list[str]] = []

    def fake_run(args, capture_output, text, timeout, check, **kwargs):
        calls.append(list(args))
        sub = args[1:]
        if sub == ["connect", "127.0.0.1:16384"]:
            return subprocess.CompletedProcess(args, 0, stdout="connected to 127.0.0.1:16384\n", stderr="")
        if sub == ["devices", "-l"]:
            return subprocess.CompletedProcess(
                args,
                0,
                stdout="List of devices attached\n127.0.0.1:16384\tdevice model:MuMu\n",
                stderr="",
            )
        if sub == ["-s", "127.0.0.1:16384", "shell", "wm", "size"]:
            return subprocess.CompletedProcess(args, 0, stdout="Physical size: 720x1280\n", stderr="")
        if sub == ["-s", "127.0.0.1:16384", "exec-out", "screencap", "-p"]:
            return subprocess.CompletedProcess(args, 0, stdout=png_bytes, stderr=b"")
        if sub[:4] == ["-s", "127.0.0.1:16384", "shell", "input"]:
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        if sub == ["disconnect", "127.0.0.1:16384"]:
            return subprocess.CompletedProcess(args, 0, stdout="disconnected 127.0.0.1:16384\n", stderr="")
        raise AssertionError(f"Unexpected ADB command: {args}")

    monkeypatch.setattr(subprocess, "run", fake_run)

    client = ADBClient(serial="127.0.0.1:16384", adb_path=str(fake_adb))
    client.connect()
    assert client.is_connected()
    assert client.get_resolution() == (720, 1280)

    shot = client.screenshot()
    assert shot.shape == (128, 72, 3)

    client.tap(100, 200)
    client.swipe(100, 800, 100, 300, duration_ms=250)
    client.keyevent("KEYCODE_BACK")
    client.disconnect()
    assert not client.is_connected()

    assert [str(fake_adb), "-s", "127.0.0.1:16384", "shell", "input", "tap", "100", "200"] in calls


def test_adb_client_handles_offline_and_corrupt_screenshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_adb = tmp_path / "adb.exe"
    fake_adb.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(
            return_value=subprocess.CompletedProcess(
                ["adb", "devices", "-l"],
                0,
                stdout="List of devices attached\nemulator-5554\toffline\n",
                stderr="",
            )
        ),
    )
    client = ADBClient(serial="emulator-5554", adb_path=str(fake_adb))
    with pytest.raises(DeviceConnectionError):
        client.connect()

    # Force connected state and verify corrupt PNG bytes raise DeviceError
    client._connected = True
    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(
            return_value=subprocess.CompletedProcess(
                ["adb"],
                0,
                stdout=b"not-a-png",
                stderr=b"",
            )
        ),
    )
    with pytest.raises(DeviceError):
        client.screenshot()


def test_adb_client_rejects_negative_coords_and_invalid_keyevent(tmp_path: Path) -> None:
    fake_adb = tmp_path / "adb.exe"
    fake_adb.write_text("", encoding="utf-8")
    client = ADBClient(serial="emulator-5554", adb_path=str(fake_adb))
    client._connected = True

    with pytest.raises(ValueError):
        client.tap(-1, 10)
    with pytest.raises(ValueError):
        client.swipe(0, 0, -5, 10)
    with pytest.raises(ValueError):
        client.keyevent("4; rm -rf /")


def test_discover_mumu_vm_config_and_auto_connect_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mumu_root = tmp_path / "MuMu Player 12"
    fake_adb = mumu_root / "shell" / "adb.exe"
    fake_adb.parent.mkdir(parents=True)
    fake_adb.write_text("", encoding="utf-8")

    vm_cfg = mumu_root / "vms" / "MuMuPlayer-12.0-0" / "configs" / "vm_config.json"
    vm_cfg.parent.mkdir(parents=True)
    vm_cfg.write_text(
        '{"vm": {"nat": {"port_forward": {"adb": {"host_port": "16416"}}}}}',
        encoding="utf-8",
    )

    ports = discover_emulator_config_ports(fake_adb)
    assert 16416 in ports

    monkeypatch.setattr(
        "thunderchannel.core.device.adb_client.probe_open_localhost_ports",
        lambda candidates, timeout=0.12: [p for p in candidates if p == 16416],
    )

    connected_endpoints: list[str] = []

    def fake_run(args, capture_output, text, timeout, check, **kwargs):
        sub = args[1:]
        if sub == ["devices", "-l"]:
            if "127.0.0.1:16416" in connected_endpoints:
                out = (
                    "List of devices attached\n"
                    "emulator-5554\toffline\n"
                    "127.0.0.1:16416\tdevice model:MuMu12\n"
                )
            else:
                out = "List of devices attached\n\n"
            return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")
        if sub == ["connect", "127.0.0.1:16416"]:
            connected_endpoints.append("127.0.0.1:16416")
            return subprocess.CompletedProcess(
                args, 0, stdout="connected to 127.0.0.1:16416\n", stderr=""
            )
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(subprocess, "run", fake_run)

    devices = ADBClient.list_devices(adb_path=str(fake_adb), auto_connect_local=True)
    assert len(devices) == 2
    # Online 'device' sorted ahead of 'offline'
    assert devices[0].serial == "127.0.0.1:16416"
    assert devices[0].status == "device"
