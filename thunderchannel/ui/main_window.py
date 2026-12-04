"""Main desktop window integrating dashboard, device, dungeon farming, templates, logs, and settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from thunderchannel import APP_DISPLAY_NAME, __version__
from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.engine import TASK_STATUS_LABELS, TaskStatus
from thunderchannel.core.logger import get_logger
from thunderchannel.core.paths import get_logs_dir
from thunderchannel.core.vision import TemplateRegistry
from thunderchannel.services.device_service import DeviceService
from thunderchannel.services.log_service import QtLogBridge
from thunderchannel.services.task_service import TaskService
from thunderchannel.ui.pages.dashboard_page import DashboardPage, format_duration_hms
from thunderchannel.ui.pages.device_page import DevicePage
from thunderchannel.ui.pages.dungeon_page import DungeonPage
from thunderchannel.ui.pages.log_page import LogPage
from thunderchannel.ui.pages.settings_page import SettingsPage
from thunderchannel.ui.pages.template_page import TemplatePage
from thunderchannel.ui.themes import get_theme_stylesheet
from thunderchannel.ui.widgets.log_panel import LogPanel
from thunderchannel.ui.widgets.preview_panel import PreviewPanel

_logger = get_logger("ui.main_window")


class MainWindow(QMainWindow):
    """Main desktop shell integrating all functional pages, live preview, and global task bar."""

    def __init__(
        self,
        config_manager: ConfigManager,
        device_service: DeviceService | None = None,
        task_service: TaskService | None = None,
        log_bridge: QtLogBridge | None = None,
        log_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self.config_manager = config_manager
        self.device_service = (
            device_service if device_service is not None else DeviceService(self)
        )
        self.task_service = (
            task_service if task_service is not None else TaskService(self.device_service, self)
        )
        self.template_registry = TemplateRegistry()
        self.log_bridge = log_bridge
        self.log_dir = log_dir if log_dir is not None else get_logs_dir()

        cfg = self.config_manager.config
        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{__version__}")
        self.setMinimumSize(980, 660)
        self.resize(cfg.app.window_width, cfg.app.window_height)

        self._build_ui()
        self._bind_signals()
        self._apply_theme(cfg.app.theme)
        self._update_task_controls(TaskStatus.IDLE.value)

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
        self.dashboard_page = DashboardPage(self.device_service, self.task_service)
        self.device_page = DevicePage(self.config_manager, self.device_service)
        self.dungeon_page = DungeonPage(self.config_manager, self.template_registry)
        self.template_page = TemplatePage(
            self.config_manager,
            self.device_service,
            registry=self.template_registry,
        )
        self.log_page = LogPage(self.log_dir)
        self.settings_page = SettingsPage(self.config_manager)

        nav_items = [
            ("运行总览", self.dashboard_page),
            ("模拟器连接", self.device_page),
            ("副本挂机", self.dungeon_page),
            ("素材管理", self.template_page),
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
            "当前：Milestone 3\n"
            "已支持模拟器连接、素材管理与指定副本持续挂机；激励广告管理与 EXE 打包将在 Milestone 4 加入。"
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
        top_split.setSizes([650, 370])

        self.log_panel = LogPanel()
        vertical_split.addWidget(top_split)
        vertical_split.addWidget(self.log_panel)
        vertical_split.setStretchFactor(0, 4)
        vertical_split.setStretchFactor(1, 1)
        vertical_split.setSizes([500, 140])

        body_layout.addWidget(vertical_split, 1)
        root_layout.addWidget(body, 1)

        # Global bottom task control bar (STARTUP.md Section 8.1)
        ctrl_bar = QFrame()
        ctrl_bar.setObjectName("controlBar")
        ctrl_layout = QHBoxLayout(ctrl_bar)
        ctrl_layout.setContentsMargins(16, 8, 16, 8)
        ctrl_layout.setSpacing(10)

        self.task_status_badge = QLabel("当前状态：待机")
        self.task_status_badge.setObjectName("statusBadge")
        ctrl_layout.addWidget(self.task_status_badge)

        self.task_summary_label = QLabel("完成: 0 局 · 用时: 00:00:00 · 当前界面: -")
        self.task_summary_label.setObjectName("mutedText")
        ctrl_layout.addWidget(self.task_summary_label)
        ctrl_layout.addStretch()

        self.start_task_btn = QPushButton("开始挂机")
        self.start_task_btn.setObjectName("primaryButton")
        self.start_task_btn.clicked.connect(self.start_dungeon_farming)
        ctrl_layout.addWidget(self.start_task_btn)

        self.pause_task_btn = QPushButton("暂停")
        self.pause_task_btn.clicked.connect(self.task_service.toggle_pause)
        ctrl_layout.addWidget(self.pause_task_btn)

        self.stop_task_btn = QPushButton("紧急停止")
        self.stop_task_btn.setObjectName("dangerButton")
        self.stop_task_btn.clicked.connect(self.task_service.stop_task)
        ctrl_layout.addWidget(self.stop_task_btn)

        root_layout.addWidget(ctrl_bar)
        self.setCentralWidget(root)

        status_bar = QStatusBar()
        status_bar.showMessage("就绪 · 请连接模拟器并选择挂机参数后点击「开始挂机」")
        self.setStatusBar(status_bar)

    def _bind_signals(self) -> None:
        self.nav_group.idClicked.connect(self._on_nav_clicked)

        self.preview_panel.refresh_requested.connect(self.device_service.refresh_screenshot)
        self.preview_panel.auto_refresh_toggled.connect(self._on_auto_refresh_toggled)
        self.preview_panel.preview_tap_requested.connect(self.device_service.test_tap)
        self.preview_panel.send_to_crop_requested.connect(self._on_send_frame_to_crop)

        self.device_service.connection_changed.connect(self._on_connection_changed)
        self.device_service.screenshot_ready.connect(self.preview_panel.update_frame)
        self.device_service.error_occurred.connect(
            lambda msg: self.statusBar().showMessage(f"设备异常: {msg}", 5000)
        )

        self.dungeon_page.start_requested.connect(self.start_dungeon_farming)

        self.task_service.status_changed.connect(self._update_task_controls)
        self.task_service.stats_updated.connect(self._on_task_stats_updated)
        self.task_service.screen_changed.connect(self._on_task_screen_changed)
        self.task_service.task_finished.connect(self._on_task_finished)

        self.settings_page.theme_changed.connect(self._apply_theme)
        self.settings_page.preview_interval_changed.connect(
            self.device_service.set_preview_interval
        )
        self.settings_page.config_reloaded.connect(self.device_page.reload_from_config)
        self.settings_page.config_reloaded.connect(self.dungeon_page.load_from_config)
        self.settings_page.config_reloaded.connect(
            self.template_page.reload_defaults_from_config
        )

        if self.log_bridge is not None:
            self.log_bridge.log_received.connect(self._on_log_received)

    def _on_nav_clicked(self, index: int) -> None:
        widget = self.pages_stack.widget(index)
        if widget is self.dungeon_page:
            self.dungeon_page.refresh_template_choices()
        self.pages_stack.setCurrentIndex(index)

    def _apply_theme(self, theme: str) -> None:
        self.setStyleSheet(get_theme_stylesheet(theme))
        for badge in (self.connection_badge, self.task_status_badge):
            badge.style().unpolish(badge)
            badge.style().polish(badge)

    def _on_auto_refresh_toggled(self, enabled: bool) -> None:
        if enabled:
            interval = self.config_manager.config.device.screenshot_interval
            self.device_service.start_preview(interval)
        else:
            self.device_service.stop_preview()

    def _on_send_frame_to_crop(self, frame: object) -> None:
        if not isinstance(frame, np.ndarray):
            return
        is_mock = self.device_service.current_mode == "mock"
        serial = self.device_service.current_serial or "预览画面"
        self.template_page.load_working_frame(frame, f"预览送入: {serial}", is_mock=is_mock)
        tpl_idx = self.pages_stack.indexOf(self.template_page)
        if tpl_idx >= 0:
            self.nav_buttons[tpl_idx].setChecked(True)
            self.pages_stack.setCurrentIndex(tpl_idx)
        self.statusBar().showMessage("已将当前预览截图送入素材管理画布", 3500)

    def start_dungeon_farming(self) -> None:
        """Persist current DungeonPage settings and launch DungeonTask."""
        self.dungeon_page.save_to_config()
        ok, msg = self.task_service.start_dungeon_task(
            config=self.config_manager.config,
            registry=self.template_registry,
        )
        if not ok:
            self.statusBar().showMessage(f"无法启动挂机: {msg}", 6000)
            QMessageBox.warning(self, "无法启动副本挂机", msg)
            return
        self.statusBar().showMessage(msg, 4000)

    def _update_task_controls(self, status_str: str) -> None:
        zh = TASK_STATUS_LABELS.get(status_str, status_str)
        dry_suffix = (
            " [Dry Run]"
            if self.config_manager.config.dungeon.dry_run
            and status_str in (TaskStatus.RUNNING, TaskStatus.PAUSED)
            else ""
        )
        self.task_status_badge.setText(f"当前状态：{zh}{dry_suffix}")

        badge_state = "disconnected"
        if status_str in (TaskStatus.STARTING, TaskStatus.RUNNING):
            badge_state = "running"
        elif status_str in (TaskStatus.PAUSED, TaskStatus.WAITING_USER, TaskStatus.STOPPING):
            badge_state = "paused"
        elif status_str == TaskStatus.FAILED:
            badge_state = "failed"
        elif status_str == TaskStatus.COMPLETED:
            badge_state = "connected"

        self.task_status_badge.setProperty("state", badge_state)
        self.task_status_badge.style().unpolish(self.task_status_badge)
        self.task_status_badge.style().polish(self.task_status_badge)

        active = status_str in {
            TaskStatus.STARTING,
            TaskStatus.RUNNING,
            TaskStatus.PAUSED,
            TaskStatus.WAITING_USER,
            TaskStatus.STOPPING,
        }
        self.start_task_btn.setEnabled(not active)
        self.pause_task_btn.setEnabled(status_str in {TaskStatus.RUNNING, TaskStatus.PAUSED})
        self.pause_task_btn.setText("继续" if status_str == TaskStatus.PAUSED else "暂停")
        self.stop_task_btn.setEnabled(active and status_str != TaskStatus.STOPPING)

    def _on_task_stats_updated(self, snap: dict[str, Any]) -> None:
        runs = int(snap.get("total_runs", 0))
        wins = int(snap.get("victories", 0))
        losses = int(snap.get("defeats", 0))
        hms = format_duration_hms(float(snap.get("elapsed_seconds", 0.0)))
        screen_txt = self.dashboard_page.screen_val.text()
        self.task_summary_label.setText(
            f"完成: {runs} 局 ({wins}胜/{losses}负) · 用时: {hms} · 界面: {screen_txt}"
        )

    def _on_task_screen_changed(
        self,
        _screen_id: str,
        screen_name: str,
        _conf: float,
    ) -> None:
        snap = self.task_service.last_stats
        runs = int(snap.get("total_runs", 0))
        wins = int(snap.get("victories", 0))
        losses = int(snap.get("defeats", 0))
        hms = format_duration_hms(float(snap.get("elapsed_seconds", 0.0)))
        self.task_summary_label.setText(
            f"完成: {runs} 局 ({wins}胜/{losses}负) · 用时: {hms} · 界面: {screen_name}"
        )

    def _on_task_finished(
        self,
        status_str: str,
        stop_reason: str,
        _error_dir: str,
    ) -> None:
        zh = TASK_STATUS_LABELS.get(status_str, status_str)
        self.statusBar().showMessage(f"任务结束 [{zh}]：{stop_reason}", 8000)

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
            self.task_service.shutdown()
        except Exception as exc:
            _logger.warning("停止任务服务时出错: %s", exc)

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
