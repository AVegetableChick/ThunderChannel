"""Global application settings and config import/export page."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thunderchannel.core.config import AppConfig, ConfigManager
from thunderchannel.core.logger import get_logger, normalize_log_level

_logger = get_logger("ui.settings_page")


class SettingsPage(QWidget):
    """Global settings editor with persistence, import/export, and reset."""

    theme_changed = Signal(str)
    log_level_changed = Signal(str)
    preview_interval_changed = Signal(float)
    config_reloaded = Signal()

    def __init__(self, config_manager: ConfigManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self._loading = False
        self._build_ui()
        self.load_from_config()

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

        # Card 1: Appearance & Logging
        app_card = QFrame()
        app_card.setObjectName("cardPanel")
        app_layout = QVBoxLayout(app_card)
        app_layout.setContentsMargins(16, 14, 16, 14)
        app_layout.setSpacing(10)

        app_title = QLabel("界面与日志设置")
        app_title.setObjectName("sectionTitle")
        app_layout.addWidget(app_title)

        form1 = QFormLayout()
        form1.setSpacing(10)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("深色主题 (Dark)", "dark")
        self.theme_combo.addItem("浅色主题 (Light)", "light")
        form1.addRow("界面主题：", self.theme_combo)

        self.log_level_combo = QComboBox()
        for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            self.log_level_combo.addItem(level, level)
        form1.addRow("日志等级：", self.log_level_combo)

        self.save_err_shot_chk = QCheckBox("任务异常时自动保存截图（Milestone 3 启用）")
        form1.addRow("异常现场：", self.save_err_shot_chk)
        app_layout.addLayout(form1)
        layout.addWidget(app_card)

        # Card 2: Preview & Vision Defaults
        dev_card = QFrame()
        dev_card.setObjectName("cardPanel")
        dev_layout = QVBoxLayout(dev_card)
        dev_layout.setContentsMargins(16, 14, 16, 14)
        dev_layout.setSpacing(10)

        dev_title = QLabel("预览与识别默认参数")
        dev_title.setObjectName("sectionTitle")
        dev_layout.addWidget(dev_title)

        form2 = QFormLayout()
        form2.setSpacing(10)

        self.interval_spin = QDoubleSpinBox()
        self.interval_spin.setRange(0.2, 30.0)
        self.interval_spin.setSingleStep(0.2)
        self.interval_spin.setSuffix(" 秒")
        form2.addRow("自动截图刷新间隔：", self.interval_spin)

        res_row = QHBoxLayout()
        self.res_w_spin = QSpinBox()
        self.res_w_spin.setRange(240, 4096)
        self.res_h_spin = QSpinBox()
        self.res_h_spin.setRange(240, 4096)
        res_row.addWidget(self.res_w_spin)
        res_row.addWidget(QLabel("×"))
        res_row.addWidget(self.res_h_spin)
        res_row.addStretch()
        form2.addRow("默认参考分辨率：", res_row)

        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.1, 1.0)
        self.threshold_spin.setSingleStep(0.05)
        form2.addRow("默认匹配阈值：", self.threshold_spin)

        dev_layout.addLayout(form2)
        layout.addWidget(dev_card)

        # Card 3: Config File Management
        cfg_card = QFrame()
        cfg_card.setObjectName("cardPanel")
        cfg_layout = QVBoxLayout(cfg_card)
        cfg_layout.setContentsMargins(16, 14, 16, 14)
        cfg_layout.setSpacing(10)

        cfg_title = QLabel("配置文件管理")
        cfg_title.setObjectName("sectionTitle")
        cfg_layout.addWidget(cfg_title)

        self.cfg_path_label = QLabel(f"当前配置文件：{self.config_manager.config_path}")
        self.cfg_path_label.setObjectName("mutedText")
        self.cfg_path_label.setWordWrap(True)
        cfg_layout.addWidget(self.cfg_path_label)

        btn_row = QHBoxLayout()
        self.apply_btn = QPushButton("保存并应用设置")
        self.apply_btn.setObjectName("primaryButton")
        self.apply_btn.clicked.connect(self.save_and_apply)
        btn_row.addWidget(self.apply_btn)

        self.open_dir_btn = QPushButton("打开配置目录")
        self.open_dir_btn.clicked.connect(self._open_data_dir)
        btn_row.addWidget(self.open_dir_btn)

        self.import_btn = QPushButton("导入配置...")
        self.import_btn.clicked.connect(self._import_config)
        btn_row.addWidget(self.import_btn)

        self.export_btn = QPushButton("导出配置...")
        self.export_btn.clicked.connect(self._export_config)
        btn_row.addWidget(self.export_btn)

        self.reset_btn = QPushButton("恢复默认")
        self.reset_btn.setObjectName("dangerButton")
        self.reset_btn.clicked.connect(self._reset_defaults)
        btn_row.addWidget(self.reset_btn)
        btn_row.addStretch()
        cfg_layout.addLayout(btn_row)

        self.status_label = QLabel("")
        self.status_label.setObjectName("mutedText")
        cfg_layout.addWidget(self.status_label)
        layout.addWidget(cfg_card)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def load_from_config(self) -> None:
        self._loading = True
        try:
            cfg = self.config_manager.config
            idx = self.theme_combo.findData(cfg.app.theme)
            self.theme_combo.setCurrentIndex(max(0, idx))

            lvl_idx = self.log_level_combo.findData(cfg.logging.level)
            self.log_level_combo.setCurrentIndex(max(0, lvl_idx))

            self.save_err_shot_chk.setChecked(cfg.logging.save_error_screenshot)
            self.interval_spin.setValue(cfg.device.screenshot_interval)
            self.res_w_spin.setValue(cfg.device.reference_resolution[0])
            self.res_h_spin.setValue(cfg.device.reference_resolution[1])
            self.threshold_spin.setValue(cfg.vision.default_threshold)
        finally:
            self._loading = False

    def save_and_apply(self) -> None:
        if self._loading:
            return
        cfg = self.config_manager.config
        new_theme = str(self.theme_combo.currentData())
        new_level = str(self.log_level_combo.currentData())
        new_interval = float(self.interval_spin.value())

        cfg.app.theme = new_theme  # type: ignore[assignment]
        cfg.logging.level = new_level  # type: ignore[assignment]
        cfg.logging.save_error_screenshot = self.save_err_shot_chk.isChecked()
        cfg.device.screenshot_interval = new_interval
        cfg.device.reference_resolution = (self.res_w_spin.value(), self.res_h_spin.value())
        cfg.vision.default_threshold = float(self.threshold_spin.value())
        self.config_manager.save()

        # Apply live log level dynamically
        import logging

        root_logger = logging.getLogger("thunderchannel")
        numeric = normalize_log_level(new_level)
        root_logger.setLevel(numeric)
        for handler in root_logger.handlers:
            handler.setLevel(numeric)

        self.theme_changed.emit(new_theme)
        self.log_level_changed.emit(new_level)
        self.preview_interval_changed.emit(new_interval)
        self.config_reloaded.emit()
        self.status_label.setText("设置已保存并生效")
        _logger.info("全局设置已更新（主题=%s, 日志级别=%s, 刷新间隔=%.1fs）", new_theme, new_level, new_interval)

    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config_manager.config_path.parent)))

    def _export_config(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出配置",
            "thunderchannel_config.yaml",
            "YAML 配置 (*.yaml *.yml)",
        )
        if not file_path:
            return
        self.config_manager.export_config(Path(file_path))
        self.status_label.setText(f"配置已导出至 {file_path}")

    def _import_config(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "导入配置",
            "",
            "YAML 配置 (*.yaml *.yml)",
        )
        if not file_path:
            return
        try:
            cfg = self.config_manager.import_config(Path(file_path))
            self.load_from_config()
            self.theme_changed.emit(cfg.app.theme)
            self.preview_interval_changed.emit(cfg.device.screenshot_interval)
            self.config_reloaded.emit()
            self.status_label.setText(f"已成功导入配置：{file_path}")
            _logger.info("已导入配置文件: %s", file_path)
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", f"配置文件无效，未覆盖当前配置：\n{exc}")

    def _reset_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "确认恢复默认设置",
            "确定将所有配置恢复为默认值吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        default_cfg = AppConfig()
        self.config_manager.save(default_cfg)
        self.load_from_config()
        self.theme_changed.emit(default_cfg.app.theme)
        self.preview_interval_changed.emit(default_cfg.device.screenshot_interval)
        self.config_reloaded.emit()
        self.status_label.setText("已恢复默认设置")
        _logger.info("配置已恢复为默认值")
