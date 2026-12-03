"""Minimal Phase 0 main window for ThunderChannel."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from thunderchannel import APP_DISPLAY_NAME, __version__
from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.logger import get_logger
from thunderchannel.core.paths import get_logs_dir

_logger = get_logger("ui.main_window")

_DARK_QSS = """
QMainWindow, QWidget#centralRoot {
    background-color: #141820;
    color: #e6ebf2;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#headerBar {
    background-color: #1b2230;
    border-bottom: 1px solid #2b3447;
}
QFrame#cardPanel {
    background-color: #1a202c;
    border: 1px solid #2b3447;
    border-radius: 8px;
}
QLabel#titleLabel {
    font-size: 18px;
    font-weight: 600;
    color: #f3f6fb;
}
QLabel#sectionTitle {
    font-size: 15px;
    font-weight: 600;
    color: #7cc4ff;
}
QLabel#statusBadge {
    background-color: #243247;
    color: #8fd3ff;
    border: 1px solid #355070;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
}
QLabel#mutedText {
    color: #9aa7bd;
}
QPushButton {
    background-color: #263145;
    color: #e6ebf2;
    border: 1px solid #384863;
    border-radius: 6px;
    padding: 6px 14px;
}
QPushButton:hover {
    background-color: #30405a;
}
QPushButton:pressed {
    background-color: #1e2838;
}
QStatusBar {
    background-color: #1b2230;
    color: #9aa7bd;
    border-top: 1px solid #2b3447;
}
"""

_LIGHT_QSS = """
QMainWindow, QWidget#centralRoot {
    background-color: #f4f6fa;
    color: #1d2433;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#headerBar {
    background-color: #ffffff;
    border-bottom: 1px solid #dce2ec;
}
QFrame#cardPanel {
    background-color: #ffffff;
    border: 1px solid #dce2ec;
    border-radius: 8px;
}
QLabel#titleLabel {
    font-size: 18px;
    font-weight: 600;
    color: #111827;
}
QLabel#sectionTitle {
    font-size: 15px;
    font-weight: 600;
    color: #1d64d8;
}
QLabel#statusBadge {
    background-color: #e8f1ff;
    color: #1d64d8;
    border: 1px solid #bdd6ff;
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 12px;
}
QLabel#mutedText {
    color: #5b667a;
}
QPushButton {
    background-color: #eef2f8;
    color: #1d2433;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 14px;
}
QPushButton:hover {
    background-color: #e2e8f2;
}
QPushButton:pressed {
    background-color: #d5deec;
}
QStatusBar {
    background-color: #ffffff;
    color: #5b667a;
    border-top: 1px solid #dce2ec;
}
"""


def get_theme_stylesheet(theme: str) -> str:
    """Return the QSS stylesheet for ``dark`` or ``light`` theme."""
    return _LIGHT_QSS if theme == "light" else _DARK_QSS


class MainWindow(QMainWindow):
    """Phase 0 shell window verifying configuration, logging, and Qt lifecycle."""

    def __init__(self, config_manager: ConfigManager, log_dir: Path | None = None) -> None:
        super().__init__()
        self.config_manager = config_manager
        self.log_dir = log_dir if log_dir is not None else get_logs_dir()

        config = self.config_manager.config
        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{__version__}")
        self.setMinimumSize(800, 560)
        self.resize(config.app.window_width, config.app.window_height)

        self._build_ui()
        self._apply_theme(config.app.theme)

    def _build_ui(self) -> None:
        config = self.config_manager.config

        root = QWidget()
        root.setObjectName("centralRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("headerBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 14, 20, 14)

        title = QLabel(f"{APP_DISPLAY_NAME}  v{__version__}")
        title.setObjectName("titleLabel")
        header_layout.addWidget(title)
        header_layout.addStretch()

        badge = QLabel("Phase 0 基础框架 · 模拟器未连接")
        badge.setObjectName("statusBadge")
        header_layout.addWidget(badge)
        root_layout.addWidget(header)

        content_wrap = QWidget()
        content_layout = QVBoxLayout(content_wrap)
        content_layout.setContentsMargins(24, 24, 24, 24)
        content_layout.setSpacing(16)

        env_card = QFrame()
        env_card.setObjectName("cardPanel")
        env_layout = QVBoxLayout(env_card)
        env_layout.setContentsMargins(20, 18, 20, 18)
        env_layout.setSpacing(10)

        env_title = QLabel("工程初始化状态（Phase 0）")
        env_title.setObjectName("sectionTitle")
        env_layout.addWidget(env_title)

        res_w, res_h = config.device.reference_resolution
        info_lines = [
            f"配置文件路径：{self.config_manager.config_path}",
            f"日志目录路径：{self.log_dir}",
            f"当前日志级别：{config.logging.level}",
            f"默认参考分辨率：{res_w} × {res_h}",
            f"默认匹配阈值：{config.vision.default_threshold:.2f}    OCR 开关：{'开启' if config.vision.ocr_enabled else '关闭'}",
        ]
        if self.config_manager.last_recovery_warning:
            info_lines.append(f"配置恢复提示：{self.config_manager.last_recovery_warning}")

        info_label = QLabel("\n".join(info_lines))
        info_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_label.setWordWrap(True)
        env_layout.addWidget(info_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.theme_button = QPushButton()
        self.theme_button.clicked.connect(self._toggle_theme)
        btn_row.addWidget(self.theme_button)

        open_data_button = QPushButton("打开数据目录")
        open_data_button.clicked.connect(self._open_data_dir)
        btn_row.addWidget(open_data_button)

        btn_row.addStretch()
        env_layout.addLayout(btn_row)
        content_layout.addWidget(env_card)

        roadmap_card = QFrame()
        roadmap_card.setObjectName("cardPanel")
        roadmap_layout = QVBoxLayout(roadmap_card)
        roadmap_layout.setContentsMargins(20, 18, 20, 18)
        roadmap_layout.setSpacing(8)

        roadmap_title = QLabel("模块接入进度说明")
        roadmap_title.setObjectName("sectionTitle")
        roadmap_layout.addWidget(roadmap_title)

        roadmap_text = QLabel(
            "• Phase 0（工程结构、依赖锁定、配置持久化、日志系统、主窗口入口）：已完成\n"
            "• Phase 1（多页面导航、运行总览、模拟数据演示模式）：待开发\n"
            "• Phase 2（ADB 模拟器连接、截图获取与实时画面预览）：待开发\n"
            "• Phase 3（OpenCV 模板匹配与 GUI 素材裁剪标注工具）：待开发\n"
            "• Phase 4-6（有限状态机引擎、副本挂机、人工确认广告奖励）：待开发"
        )
        roadmap_text.setObjectName("mutedText")
        roadmap_text.setWordWrap(True)
        roadmap_layout.addWidget(roadmap_text)
        content_layout.addWidget(roadmap_card)

        content_layout.addStretch()
        root_layout.addWidget(content_wrap)
        self.setCentralWidget(root)

        status_bar = QStatusBar()
        status_bar.showMessage("就绪 · 仅包含 Phase 0 基础设施，尚未接入自动化任务")
        self.setStatusBar(status_bar)

    def _apply_theme(self, theme: str) -> None:
        self.setStyleSheet(get_theme_stylesheet(theme))
        next_label = "切换为浅色主题" if theme == "dark" else "切换为深色主题"
        self.theme_button.setText(next_label)

    def _toggle_theme(self) -> None:
        config = self.config_manager.config
        new_theme = "light" if config.app.theme == "dark" else "dark"
        config.app.theme = new_theme
        self.config_manager.save()
        self._apply_theme(new_theme)
        _logger.info("已切换界面主题为: %s", new_theme)
        self.statusBar().showMessage(f"主题已切换为 {new_theme} 并保存到配置", 4000)

    def _open_data_dir(self) -> None:
        data_dir = self.config_manager.config_path.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir)))

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt override)
        try:
            config = self.config_manager.config
            config.app.window_width = max(640, self.width())
            config.app.window_height = max(480, self.height())
            self.config_manager.save()
            _logger.info("应用窗口关闭，已保存窗口尺寸 (%dx%d)", self.width(), self.height())
        except Exception as exc:
            _logger.warning("关闭时保存配置失败: %s", exc)
        super().closeEvent(event)
