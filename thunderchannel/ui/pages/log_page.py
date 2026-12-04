"""Full application log viewer page with level and keyword filtering."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LogPage(QWidget):
    """Inspect, filter, and export live application logs."""

    _LEVEL_ORDER = ["ALL", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

    def __init__(self, log_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.log_dir = log_dir
        self._records: list[tuple[str, str]] = []
        self._max_records = 2000
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        card = QFrame()
        card.setObjectName("cardPanel")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("运行日志")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch()

        self.open_dir_btn = QPushButton("打开日志目录")
        self.open_dir_btn.clicked.connect(self._open_log_dir)
        header.addWidget(self.open_dir_btn)

        self.export_btn = QPushButton("导出视图日志...")
        self.export_btn.clicked.connect(self._export_logs)
        header.addWidget(self.export_btn)

        self.clear_btn = QPushButton("清空")
        self.clear_btn.clicked.connect(self.clear)
        header.addWidget(self.clear_btn)
        card_layout.addLayout(header)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("等级筛选："))
        self.level_combo = QComboBox()
        self.level_combo.addItems(self._LEVEL_ORDER)
        self.level_combo.currentTextChanged.connect(self._refresh_view)
        filter_row.addWidget(self.level_combo)

        filter_row.addSpacing(10)
        filter_row.addWidget(QLabel("关键字："))
        self.keyword_edit = QLineEdit()
        self.keyword_edit.setPlaceholderText("输入关键字实时筛选...")
        self.keyword_edit.textChanged.connect(self._refresh_view)
        filter_row.addWidget(self.keyword_edit, 1)
        card_layout.addLayout(filter_row)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setObjectName("logView")
        self.text_edit.setReadOnly(True)
        card_layout.addWidget(self.text_edit, 1)

        layout.addWidget(card, 1)

    def append_log(self, level_name: str, formatted_line: str) -> None:
        self._records.append((level_name, formatted_line))
        if len(self._records) > self._max_records:
            self._records = self._records[-self._max_records :]
        if self._matches_filter(level_name, formatted_line):
            self.text_edit.appendPlainText(formatted_line)

    def _matches_filter(self, level_name: str, formatted_line: str) -> bool:
        selected_level = self.level_combo.currentText()
        if selected_level != "ALL" and level_name.upper() != selected_level:
            return False
        keyword = self.keyword_edit.text().strip().lower()
        if keyword and keyword not in formatted_line.lower():
            return False
        return True

    def _refresh_view(self) -> None:
        lines = [
            line for lvl, line in self._records if self._matches_filter(lvl, line)
        ]
        self.text_edit.setPlainText("\n".join(lines))

    def clear(self) -> None:
        self._records.clear()
        self.text_edit.clear()

    def _open_log_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.log_dir)))

    def _export_logs(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出运行日志",
            f"thunderchannel_{stamp}.log",
            "日志文件 (*.log *.txt)",
        )
        if not file_path:
            return
        Path(file_path).write_text(self.text_edit.toPlainText(), encoding="utf-8")
