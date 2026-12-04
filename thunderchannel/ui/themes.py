"""Application QSS themes (dark and light)."""

from __future__ import annotations

_DARK_QSS = """
QMainWindow, QWidget#centralRoot {
    background-color: #12161f;
    color: #e6ebf2;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#headerBar {
    background-color: #19202d;
    border-bottom: 1px solid #283246;
}
QFrame#controlBar {
    background-color: #171e2b;
    border-top: 1px solid #283246;
}
QFrame#navSidebar {
    background-color: #161c27;
    border-right: 1px solid #283246;
}
QFrame#cardPanel, QFrame#previewPanel, QFrame#logPanel {
    background-color: #181f2b;
    border: 1px solid #283246;
    border-radius: 8px;
}
QLabel#titleLabel {
    font-size: 17px;
    font-weight: 600;
    color: #f4f7fb;
}
QLabel#sectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #7cc4ff;
}
QLabel#mutedText {
    color: #93a1b8;
    font-size: 12px;
}
QLabel#statusBadge {
    background-color: #232c3d;
    color: #9aa7bd;
    border: 1px solid #354259;
    border-radius: 10px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 500;
}
QLabel#statusBadge[state="connected"] {
    background-color: #143628;
    color: #6ee7b7;
    border: 1px solid #236549;
}
QLabel#statusBadge[state="mock"] {
    background-color: #1b314d;
    color: #7dd3fc;
    border: 1px solid #2e5685;
}
QLabel#statusBadge[state="running"] {
    background-color: #143628;
    color: #6ee7b7;
    border: 1px solid #236549;
}
QLabel#statusBadge[state="paused"] {
    background-color: #3b2f13;
    color: #fcd34d;
    border: 1px solid #785c1a;
}
QLabel#statusBadge[state="failed"] {
    background-color: #3f1a1e;
    color: #fca5a5;
    border: 1px solid #7f1d1d;
}
QLabel#previewCanvas, QWidget#templateCanvas {
    background-color: #0d1017;
    border: 1px solid #263042;
    border-radius: 6px;
    color: #7d8aa1;
}
QTableWidget {
    background-color: #10151e;
    alternate-background-color: #141b26;
    color: #e6ebf2;
    border: 1px solid #2d384d;
    border-radius: 5px;
    gridline-color: #222c3d;
    selection-background-color: #213757;
    selection-color: #f4f7fb;
}
QHeaderView::section {
    background-color: #192130;
    color: #9fb0c9;
    border: none;
    border-bottom: 1px solid #2d384d;
    border-right: 1px solid #222c3d;
    padding: 5px 8px;
    font-weight: 600;
}
QPushButton {
    background-color: #243044;
    color: #e6ebf2;
    border: 1px solid #364763;
    border-radius: 6px;
    padding: 6px 12px;
}
QPushButton:hover {
    background-color: #2f3e57;
}
QPushButton:pressed {
    background-color: #1c2536;
}
QPushButton:disabled {
    background-color: #1b222e;
    color: #637085;
    border-color: #283244;
}
QPushButton#primaryButton {
    background-color: #1d64d8;
    border-color: #2d76ed;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#primaryButton:hover {
    background-color: #2672ec;
}
QPushButton#primaryButton:disabled {
    background-color: #1a335c;
    border-color: #224173;
    color: #8499bd;
}
QPushButton#dangerButton {
    background-color: #7f1d1d;
    border-color: #991b1b;
    color: #fee2e2;
}
QPushButton#dangerButton:hover {
    background-color: #991b1b;
}
QPushButton#dangerButton:disabled {
    background-color: #3d1d22;
    border-color: #4f252b;
    color: #8b6a6f;
}
QPushButton#navButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 9px 14px;
    text-align: left;
    color: #b7c2d4;
    font-weight: 500;
}
QPushButton#navButton:hover {
    background-color: #212a3a;
    color: #f1f5f9;
}
QPushButton#navButton:checked {
    background-color: #213757;
    border: 1px solid #2f5487;
    color: #8fd3ff;
    font-weight: 600;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    background-color: #10151e;
    color: #e6ebf2;
    border: 1px solid #2d384d;
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: #2563eb;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #3b82f6;
}
QPlainTextEdit#logView {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
}
QSplitter::handle {
    background-color: #202938;
}
QStatusBar {
    background-color: #19202d;
    color: #9aa7bd;
    border-top: 1px solid #283246;
}
"""

_LIGHT_QSS = """
QMainWindow, QWidget#centralRoot {
    background-color: #f3f6fa;
    color: #1e293b;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#headerBar {
    background-color: #ffffff;
    border-bottom: 1px solid #dbe2ec;
}
QFrame#controlBar {
    background-color: #ffffff;
    border-top: 1px solid #dbe2ec;
}
QFrame#navSidebar {
    background-color: #f8fafc;
    border-right: 1px solid #dbe2ec;
}
QFrame#cardPanel, QFrame#previewPanel, QFrame#logPanel {
    background-color: #ffffff;
    border: 1px solid #dbe2ec;
    border-radius: 8px;
}
QLabel#titleLabel {
    font-size: 17px;
    font-weight: 600;
    color: #0f172a;
}
QLabel#sectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #1d4ed8;
}
QLabel#mutedText {
    color: #64748b;
    font-size: 12px;
}
QLabel#statusBadge {
    background-color: #f1f5f9;
    color: #475569;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 500;
}
QLabel#statusBadge[state="connected"] {
    background-color: #dcfce7;
    color: #166534;
    border: 1px solid #86efac;
}
QLabel#statusBadge[state="mock"] {
    background-color: #dbeafe;
    color: #1e40af;
    border: 1px solid #93c5fd;
}
QLabel#statusBadge[state="running"] {
    background-color: #dcfce7;
    color: #166534;
    border: 1px solid #86efac;
}
QLabel#statusBadge[state="paused"] {
    background-color: #fef3c7;
    color: #92400e;
    border: 1px solid #fcd34d;
}
QLabel#statusBadge[state="failed"] {
    background-color: #fee2e2;
    color: #991b1b;
    border: 1px solid #fca5a5;
}
QLabel#previewCanvas, QWidget#templateCanvas {
    background-color: #eef2f7;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    color: #64748b;
}
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    gridline-color: #e2e8f0;
    selection-background-color: #dbeafe;
    selection-color: #1e3a8a;
}
QHeaderView::section {
    background-color: #f1f5f9;
    color: #334155;
    border: none;
    border-bottom: 1px solid #cbd5e1;
    border-right: 1px solid #e2e8f0;
    padding: 5px 8px;
    font-weight: 600;
}
QPushButton {
    background-color: #eef2f7;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 12px;
}
QPushButton:hover {
    background-color: #e2e8f0;
}
QPushButton:pressed {
    background-color: #cbd5e1;
}
QPushButton:disabled {
    background-color: #f1f5f9;
    color: #94a3b8;
    border-color: #e2e8f0;
}
QPushButton#primaryButton {
    background-color: #2563eb;
    border-color: #1d4ed8;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#primaryButton:hover {
    background-color: #1d4ed8;
}
QPushButton#primaryButton:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #f8fafc;
}
QPushButton#dangerButton {
    background-color: #dc2626;
    border-color: #b91c1c;
    color: #ffffff;
}
QPushButton#dangerButton:hover {
    background-color: #b91c1c;
}
QPushButton#dangerButton:disabled {
    background-color: #fca5a5;
    border-color: #fca5a5;
    color: #fef2f2;
}
QPushButton#navButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 9px 14px;
    text-align: left;
    color: #475569;
    font-weight: 500;
}
QPushButton#navButton:hover {
    background-color: #e2e8f0;
    color: #0f172a;
}
QPushButton#navButton:checked {
    background-color: #dbeafe;
    border: 1px solid #93c5fd;
    color: #1d4ed8;
    font-weight: 600;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: #2563eb;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #2563eb;
}
QPlainTextEdit#logView {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
}
QSplitter::handle {
    background-color: #e2e8f0;
}
QStatusBar {
    background-color: #ffffff;
    color: #475569;
    border-top: 1px solid #dbe2ec;
}
"""


def get_theme_stylesheet(theme: str) -> str:
    """Return the application stylesheet for ``dark`` or ``light``."""
    return _LIGHT_QSS if theme == "light" else _DARK_QSS
