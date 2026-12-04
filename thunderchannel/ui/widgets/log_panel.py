"""Compact real-time bottom log panel."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout


class LogPanel(QFrame):
    """Bottom real-time log viewer showing recent application log lines."""

    def __init__(self, parent: QFrame | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("logPanel")
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("实时运行日志")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch()

        clear_btn = QPushButton("清空")
        clear_btn.clicked.connect(self.clear)
        header.addWidget(clear_btn)
        layout.addLayout(header)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setObjectName("logView")
        self.text_edit.setReadOnly(True)
        self.text_edit.setMaximumBlockCount(500)
        self.text_edit.setMinimumHeight(105)
        layout.addWidget(self.text_edit)

    def append_log(self, formatted_line: str) -> None:
        self.text_edit.appendPlainText(formatted_line)

    def clear(self) -> None:
        self.text_edit.clear()
