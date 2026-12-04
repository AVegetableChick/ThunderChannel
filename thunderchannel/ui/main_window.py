"""Milestone 1 main window with navigation, device/log/settings pages, and live preview."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from thunderchannel import APP_DISPLAY_NAME, __version__
from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.logger import get_logger
from thunderchannel.core.paths import get_logs_dir
from thunderchannel.services.device_service import DeviceService
from thunderchannel.services.log_service import QtLogBridge
from thunderchannel.ui.pages.device_page import DevicePage
from thunderchannel.ui.pages.log_page import LogPage
from thunderchannel.ui.pages.settings_page import SettingsPage
from thunderchannel.ui.themes import get_theme_stylesheet
from thunderchannel.ui.widgets.log_panel import LogPanel
from thunderchannel.ui.widgets.preview_panel import PreviewPanel

_logger = get_logger("ui.main_window")


class MainWindow(QMainWindow):
    """Main desktop shell integrating device control, live preview, logs, and settings."""

    def __init__(
        self,
        config_manager: ConfigManager,
        device_service: DeviceService | None = None,
        log_bridge: QtLogBridge | None = None,
        log_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self.config_manager = config_manager
        self.device_service = device_service if device_service is not None else DeviceService(self)
        self.log_bridge = log_bridge
        self.log_dir = log_dir if log_dir is not None else get_logs_dir()

        cfg = self.config_manager.config
        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{__version__}")
        self.setMinimumSize(960, 640)
        self.resize(cfg.app.window_width, cfg.app.window_height)

        self._build_ui()
        self._bind_signals()
        self._apply_theme(cfg.app.theme)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("centralRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Top header bar
        header = QFrame()
        header.setObjectName("headerBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 10, 16, 10)

        title = QLabel(f"{APP_DISPLAY_NAME}  v{__version__}")
        title.setObjectName("titleLabel")
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.connection_badge = QLabel("● 未连接设备")
        self.connection_badge.setObjectName("statusBadge")
        self.connection_badge.setProperty("state", "disconnected")
        header_layout.addWidget(self.connection_badge)
        root_layout.addWidget(header)

        # Body: left sidebar + (center stack | right preview) over bottom log drawer
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("navSidebar")
        sidebar.setFixedWidth(168)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(10, 14, 10, 14)
        side_layout.setSpacing(6)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.pages_stack = QStackedWidget()
        self.device_page = DevicePage(self.config_manager, self.device_service)
        self.log_page = LogPage(self.log_dir)
        self.settings_page = SettingsPage(self.config_manager)

        nav_items = [
            ("模拟器连接", self.device_page),
            ("运行日志", self.log_page),
            ("全局设置", self.settings_page),
        ]
        self.nav_buttons: list[QPushButton] = []
        for idx, (label, widget) in enumerate(nav_items):
            self.pages_stack.addWidget(widget)
            btn = QPushButton(label)
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            if idx == 0:
                btn.setChecked(True)
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            side_layout.addWidget(btn)

        side_layout.addStretch()
        milestone_note = QLabel(
            "当前：Milestone 1\n"
            "已接入模拟器连接与画面预览；素材裁剪、副本挂机与广告任务将在后续阶段依次加入。"
        )
        milestone_note.setObjectName("mutedText")
        milestone_note.setWordWrap(True)
        side_layout.addWidget(milestone_note)
        body_layout.addWidget(sidebar)

        # Main right area: vertical splitter (top: pages+preview, bottom: log panel)
        vertical_split = QSplitter(Qt.Orientation.Vertical)
        vertical_split.setContentsMargins(10, 10, 10, 10)

        top_split = QSplitter(Qt.Orientation.Horizontal)
        top_split.addWidget(self.pages_stack)

        self.preview_panel = PreviewPanel()
        top_split.addWidget(self.preview_panel)
        top_split.setStretchFactor(0, 3)
        top_split.setStretchFactor(1, 2)
        top_split.setSizes([640, 380])

        self.log_panel = LogPanel()
        vertical_split.addWidget(top_split)
        vertical_split.addWidget(self.log_panel)
        vertical_split.setStretchFactor(0, 4)
        vertical_split.setStretchFactor(1, 1)
        vertical_split.setSizes([520, 150])

        body_layout.addWidget(vertical_split, 1)
        root_layout.addWidget(body, 1)
        self.setCentralWidget(root)

        status_bar = QStatusBar()
        status_bar.showMessage("就绪 · 请连接模拟器或启动 Mock 演示设备")
        self.setStatusBar(status_bar)

    def _bind_signals(self) -> None:
        self.nav_group.idClicked.connect(self.pages_stack.setCurrentIndex)

        self.preview_panel.refresh_requested.connect(self.device_service.refresh_screenshot)
        self.preview_panel.auto_refresh_toggled.connect(self._on_auto_refresh_toggled)
        self.preview_panel.preview_tap_requested.connect(self.device_service.test_tap)

        self.device_service.connection_changed.connect(self._on_connection_changed)
        self.device_service.screenshot_ready.connect(self.preview_panel.update_frame)
        self.device_service.error_occurred.connect(
            lambda msg: self.statusBar().showMessage(f"设备异常: {msg}", 5000)
        )

        self.settings_page.theme_changed.connect(self._apply_theme)
        self.settings_page.preview_interval_changed.connect(
            self.device_service.set_preview_interval
        )
        self.settings_page.config_reloaded.connect(self.device_page.reload_from_config)

        if self.log_bridge is not None:
            self.log_bridge.log_received.connect(self._on_log_received)

    def _apply_theme(self, theme: str) -> None:
        self.setStyleSheet(get_theme_stylesheet(theme))
        self.connection_badge.style().unpolish(self.connection_badge)
        self.connection_badge.style().polish(self.connection_badge)

    def _on_auto_refresh_toggled(self, enabled: bool) -> None:
        if enabled:
            interval = self.config_manager.config.device.screenshot_interval
            self.device_service.start_preview(interval)
        else:
            self.device_service.stop_preview()

    def _on_connection_changed(
        self,
        connected: bool,
        serial: str,
        resolution: object,
        mode: str,
    ) -> None:
        if connected:
            if mode == "mock":
                self.connection_badge.setText(f"● Mock 演示 ({serial})")
                self.connection_badge.setProperty("state", "mock")
            else:
                self.connection_badge.setText(f"● 已连接 ADB: {serial}")
                self.connection_badge.setProperty("state", "connected")
            res_txt = (
                f"{resolution[0]}×{resolution[1]}"
                if isinstance(resolution, tuple) and len(resolution) == 2
                else ""
            )
            self.preview_panel.set_connected(True, f"{serial} {res_txt}".strip())
            self.statusBar().showMessage(f"已连接设备 {serial}", 4000)
        else:
            self.connection_badge.setText("● 未连接设备")
            self.connection_badge.setProperty("state", "disconnected")
            self.preview_panel.set_connected(False)
            self.statusBar().showMessage("设备已断开", 4000)

        self.connection_badge.style().unpolish(self.connection_badge)
        self.connection_badge.style().polish(self.connection_badge)

    def _on_log_received(self, level_name: str, formatted_line: str) -> None:
        self.log_panel.append_log(formatted_line)
        self.log_page.append_log(level_name, formatted_line)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        try:
            self.device_service.shutdown()
        except Exception as exc:
            _logger.warning("停止设备服务时出错: %s", exc)

        if self.log_bridge is not None:
            try:
                self.log_bridge.log_received.disconnect(self._on_log_received)
            except (RuntimeError, TypeError):
                pass
            self.log_bridge.detach()

        try:
            cfg = self.config_manager.config
            cfg.app.window_width = max(800, self.width())
            cfg.app.window_height = max(560, self.height())
            self.config_manager.save()
            _logger.info("应用窗口关闭，已保存窗口尺寸 (%dx%d)", self.width(), self.height())
        except Exception as exc:
            _logger.warning("关闭时保存配置失败: %s", exc)
        super().closeEvent(event)
