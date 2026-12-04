"""Emulator / Mock device connection and testing page."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.device import DeviceInfo
from thunderchannel.core.logger import get_logger
from thunderchannel.services.device_service import DeviceService

_logger = get_logger("ui.device_page")


class DevicePage(QWidget):
    """Device discovery, ADB / Mock connection, and basic input test controls."""

    def __init__(
        self,
        config_manager: ConfigManager,
        device_service: DeviceService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self.device_service = device_service
        self._build_ui()
        self._load_from_config()
        self._bind_signals()
        # Automatically probe local ADB candidates at startup without blocking UI
        self.device_service.detect_adb()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Card 1: ADB & Device Discovery
        adb_card = QFrame()
        adb_card.setObjectName("cardPanel")
        adb_layout = QVBoxLayout(adb_card)
        adb_layout.setContentsMargins(16, 14, 16, 14)
        adb_layout.setSpacing(10)

        adb_title = QLabel("ADB 与模拟器连接")
        adb_title.setObjectName("sectionTitle")
        adb_layout.addWidget(adb_title)

        form = QFormLayout()
        form.setSpacing(10)

        adb_row = QHBoxLayout()
        self.adb_path_edit = QLineEdit()
        self.adb_path_edit.setPlaceholderText("adb 或 adb.exe 完整路径")
        self.adb_path_edit.editingFinished.connect(self._persist_connection_fields)
        adb_row.addWidget(self.adb_path_edit, 1)

        self.browse_adb_btn = QPushButton("浏览...")
        self.browse_adb_btn.clicked.connect(self._browse_adb)
        adb_row.addWidget(self.browse_adb_btn)

        self.detect_adb_btn = QPushButton("自动探测")
        self.detect_adb_btn.clicked.connect(self.device_service.detect_adb)
        adb_row.addWidget(self.detect_adb_btn)
        form.addRow("ADB 路径：", adb_row)

        self.adb_hint_label = QLabel("尚未探测本地 ADB 路径")
        self.adb_hint_label.setObjectName("mutedText")
        self.adb_hint_label.setWordWrap(True)
        form.addRow("", self.adb_hint_label)

        scan_row = QHBoxLayout()
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(220)
        scan_row.addWidget(self.device_combo, 1)

        self.scan_btn = QPushButton("扫描设备")
        self.scan_btn.clicked.connect(self._on_scan_clicked)
        scan_row.addWidget(self.scan_btn)

        self.connect_selected_btn = QPushButton("连接选中")
        self.connect_selected_btn.setObjectName("primaryButton")
        self.connect_selected_btn.clicked.connect(self._on_connect_selected)
        scan_row.addWidget(self.connect_selected_btn)
        form.addRow("已发现设备：", scan_row)

        manual_row = QHBoxLayout()
        self.endpoint_edit = QLineEdit()
        self.endpoint_edit.setPlaceholderText("例如 127.0.0.1:16384（MuMu 12 默认端口常见为 16384）")
        self.endpoint_edit.editingFinished.connect(self._persist_connection_fields)
        manual_row.addWidget(self.endpoint_edit, 1)

        self.connect_endpoint_btn = QPushButton("连接地址")
        self.connect_endpoint_btn.setObjectName("primaryButton")
        self.connect_endpoint_btn.clicked.connect(self._on_connect_endpoint)
        manual_row.addWidget(self.connect_endpoint_btn)
        form.addRow("手动 IP:端口：", manual_row)

        adb_layout.addLayout(form)

        mode_row = QHBoxLayout()
        self.connect_mock_btn = QPushButton("连接 Mock 演示设备")
        self.connect_mock_btn.clicked.connect(self._on_connect_mock)
        mode_row.addWidget(self.connect_mock_btn)

        self.disconnect_btn = QPushButton("断开连接")
        self.disconnect_btn.setObjectName("dangerButton")
        self.disconnect_btn.setEnabled(False)
        self.disconnect_btn.clicked.connect(self.device_service.disconnect_device)
        mode_row.addWidget(self.disconnect_btn)
        mode_row.addStretch()
        adb_layout.addLayout(mode_row)
        layout.addWidget(adb_card)

        # Card 2: Current Device Status
        info_card = QFrame()
        info_card.setObjectName("cardPanel")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(16, 14, 16, 14)
        info_layout.setSpacing(8)

        info_title = QLabel("当前设备信息")
        info_title.setObjectName("sectionTitle")
        info_layout.addWidget(info_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        self.status_value = QLabel("未连接")
        self.serial_value = QLabel("-")
        self.type_value = QLabel("-")
        self.resolution_value = QLabel("-")

        grid.addWidget(QLabel("连接状态："), 0, 0)
        grid.addWidget(self.status_value, 0, 1)
        grid.addWidget(QLabel("设备标识："), 0, 2)
        grid.addWidget(self.serial_value, 0, 3)
        grid.addWidget(QLabel("设备类型："), 1, 0)
        grid.addWidget(self.type_value, 1, 1)
        grid.addWidget(QLabel("屏幕分辨率："), 1, 2)
        grid.addWidget(self.resolution_value, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        info_layout.addLayout(grid)
        layout.addWidget(info_card)

        # Card 3: Input & Screenshot Test
        test_card = QFrame()
        test_card.setObjectName("cardPanel")
        test_layout = QVBoxLayout(test_card)
        test_layout.setContentsMargins(16, 14, 16, 14)
        test_layout.setSpacing(10)

        test_title = QLabel("通信与输入测试")
        test_title.setObjectName("sectionTitle")
        test_layout.addWidget(test_title)

        tap_row = QHBoxLayout()
        self.screenshot_btn = QPushButton("获取截图")
        self.screenshot_btn.clicked.connect(self.device_service.refresh_screenshot)
        tap_row.addWidget(self.screenshot_btn)

        tap_row.addSpacing(12)
        tap_row.addWidget(QLabel("点击 X:"))
        self.tap_x_spin = QSpinBox()
        self.tap_x_spin.setRange(0, 9999)
        self.tap_x_spin.setValue(360)
        tap_row.addWidget(self.tap_x_spin)

        tap_row.addWidget(QLabel("Y:"))
        self.tap_y_spin = QSpinBox()
        self.tap_y_spin.setRange(0, 9999)
        self.tap_y_spin.setValue(640)
        tap_row.addWidget(self.tap_y_spin)

        self.tap_btn = QPushButton("测试点击")
        self.tap_btn.clicked.connect(self._on_test_tap)
        tap_row.addWidget(self.tap_btn)
        tap_row.addStretch()
        test_layout.addLayout(tap_row)

        swipe_row = QHBoxLayout()
        swipe_row.addWidget(QLabel("滑动 X1:"))
        self.swipe_x1_spin = QSpinBox()
        self.swipe_x1_spin.setRange(0, 9999)
        self.swipe_x1_spin.setValue(360)
        swipe_row.addWidget(self.swipe_x1_spin)

        swipe_row.addWidget(QLabel("Y1:"))
        self.swipe_y1_spin = QSpinBox()
        self.swipe_y1_spin.setRange(0, 9999)
        self.swipe_y1_spin.setValue(900)
        swipe_row.addWidget(self.swipe_y1_spin)

        swipe_row.addWidget(QLabel("X2:"))
        self.swipe_x2_spin = QSpinBox()
        self.swipe_x2_spin.setRange(0, 9999)
        self.swipe_x2_spin.setValue(360)
        swipe_row.addWidget(self.swipe_x2_spin)

        swipe_row.addWidget(QLabel("Y2:"))
        self.swipe_y2_spin = QSpinBox()
        self.swipe_y2_spin.setRange(0, 9999)
        self.swipe_y2_spin.setValue(400)
        swipe_row.addWidget(self.swipe_y2_spin)

        swipe_row.addWidget(QLabel("时长(ms):"))
        self.swipe_dur_spin = QSpinBox()
        self.swipe_dur_spin.setRange(50, 5000)
        self.swipe_dur_spin.setValue(300)
        swipe_row.addWidget(self.swipe_dur_spin)

        self.swipe_btn = QPushButton("测试滑动")
        self.swipe_btn.clicked.connect(self._on_test_swipe)
        swipe_row.addWidget(self.swipe_btn)
        swipe_row.addStretch()
        test_layout.addLayout(swipe_row)

        self.feedback_label = QLabel("连接设备后可执行截图、点击与滑动测试")
        self.feedback_label.setObjectName("mutedText")
        test_layout.addWidget(self.feedback_label)
        layout.addWidget(test_card)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self._set_test_controls_enabled(False)

    def _bind_signals(self) -> None:
        self.device_service.adb_detected.connect(self._on_adb_detected)
        self.device_service.devices_scanned.connect(self._on_devices_scanned)
        self.device_service.connection_changed.connect(self._on_connection_changed)
        self.device_service.action_finished.connect(self._on_action_finished)
        self.device_service.error_occurred.connect(self._on_error)

    def _load_from_config(self) -> None:
        device_cfg = self.config_manager.config.device
        self.adb_path_edit.setText(device_cfg.adb_path)
        self.endpoint_edit.setText(device_cfg.manual_endpoint)

    def reload_from_config(self) -> None:
        """Refresh form values after config import or reset."""
        self._load_from_config()

    def _persist_connection_fields(self) -> None:
        cfg = self.config_manager.config
        adb_text = self.adb_path_edit.text().strip() or "adb"
        endpoint_text = self.endpoint_edit.text().strip()
        if cfg.device.adb_path != adb_text or cfg.device.manual_endpoint != endpoint_text:
            cfg.device.adb_path = adb_text
            cfg.device.manual_endpoint = endpoint_text
            self.config_manager.save()

    def _browse_adb(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 ADB 可执行文件",
            "",
            "可执行文件 (*.exe);;所有文件 (*)",
        )
        if file_path:
            self.adb_path_edit.setText(file_path)
            self._persist_connection_fields()

    def _on_adb_detected(self, candidates: list[str]) -> None:
        if not candidates:
            self.adb_hint_label.setText("未自动探测到 adb.exe，请手动指定或安装模拟器/Android Platform Tools")
            return
        current = self.adb_path_edit.text().strip()
        if current in ("", "adb"):
            self.adb_path_edit.setText(candidates[0])
            self._persist_connection_fields()
        preview_list = "；".join(candidates[:3])
        self.adb_hint_label.setText(f"探测到可用 ADB（共 {len(candidates)} 个）：{preview_list}")

    def _on_scan_clicked(self) -> None:
        self._persist_connection_fields()
        self.feedback_label.setText("正在扫描 ADB 设备...")
        self.device_service.scan_devices(self.adb_path_edit.text().strip())

    def _on_devices_scanned(self, devices: list[DeviceInfo]) -> None:
        self.device_combo.clear()
        if not devices:
            self.device_combo.addItem("未发现设备", "")
            self.feedback_label.setText("未扫描到在线设备，可确认模拟器已开启 ADB 调试或尝试手动输入 IP:端口")
            return

        saved_serial = self.config_manager.config.device.serial
        target_index = 0
        for idx, info in enumerate(devices):
            extra = f" ({info.model})" if info.model else ""
            label = f"{info.serial} [{info.status}]{extra}"
            self.device_combo.addItem(label, info.serial)
            if saved_serial and info.serial == saved_serial and info.status == "device":
                target_index = idx
        self.device_combo.setCurrentIndex(target_index)
        self.feedback_label.setText(f"扫描完成，发现 {len(devices)} 个设备")

    def _on_connect_selected(self) -> None:
        serial = str(self.device_combo.currentData() or "").strip()
        if not serial:
            self.feedback_label.setText("请先扫描并选择一个有效设备")
            return
        self._persist_connection_fields()
        self.config_manager.config.device.serial = serial
        self.config_manager.save()
        self.feedback_label.setText(f"正在连接 {serial}...")
        self.device_service.connect_adb(self.adb_path_edit.text().strip(), serial)

    def _on_connect_endpoint(self) -> None:
        endpoint = self.endpoint_edit.text().strip()
        if not endpoint:
            self.feedback_label.setText("请输入 IP:端口，例如 127.0.0.1:16384")
            return
        self._persist_connection_fields()
        self.config_manager.config.device.serial = endpoint
        self.config_manager.save()
        self.feedback_label.setText(f"正在连接 {endpoint}...")
        self.device_service.connect_adb(self.adb_path_edit.text().strip(), endpoint)

    def _on_connect_mock(self) -> None:
        res = self.config_manager.config.device.reference_resolution
        self.feedback_label.setText("正在启动 Mock 演示设备...")
        self.device_service.connect_mock(res)

    def _on_connection_changed(
        self,
        connected: bool,
        serial: str,
        resolution: object,
        mode: str,
    ) -> None:
        self.disconnect_btn.setEnabled(connected)
        self._set_test_controls_enabled(connected)
        if connected:
            self.status_value.setText("已连接")
            self.serial_value.setText(serial)
            self.type_value.setText("Mock 演示" if mode == "mock" else "ADB 模拟器")
            if isinstance(resolution, tuple) and len(resolution) == 2:
                self.resolution_value.setText(f"{resolution[0]} × {resolution[1]}")
            else:
                self.resolution_value.setText("未知")
            self.feedback_label.setText(f"已连接至 {serial}")
        else:
            self.status_value.setText("未连接")
            self.serial_value.setText("-")
            self.type_value.setText("-")
            self.resolution_value.setText("-")

    def _set_test_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self.screenshot_btn,
            self.tap_btn,
            self.swipe_btn,
            self.tap_x_spin,
            self.tap_y_spin,
            self.swipe_x1_spin,
            self.swipe_y1_spin,
            self.swipe_x2_spin,
            self.swipe_y2_spin,
            self.swipe_dur_spin,
        ):
            widget.setEnabled(enabled)

    def _on_test_tap(self) -> None:
        self.device_service.test_tap(self.tap_x_spin.value(), self.tap_y_spin.value())

    def _on_test_swipe(self) -> None:
        self.device_service.test_swipe(
            self.swipe_x1_spin.value(),
            self.swipe_y1_spin.value(),
            self.swipe_x2_spin.value(),
            self.swipe_y2_spin.value(),
            self.swipe_dur_spin.value(),
        )

    def _on_action_finished(self, _action: str, ok: bool, detail: str) -> None:
        prefix = "成功" if ok else "失败"
        self.feedback_label.setText(f"{prefix}：{detail}")

    def _on_error(self, message: str) -> None:
        self.feedback_label.setText(f"异常：{message}")
