"""Live emulator screenshot preview widget with accurate device coordinate mapping."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QImage, QMouseEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)


def bgr_to_qimage(frame: np.ndarray) -> QImage:
    """Convert an OpenCV BGR uint8 image array to an owned RGB QImage."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    height, width, channels = rgb.shape
    bytes_per_line = channels * width
    return QImage(rgb.data, width, height, bytes_per_line, QImage.Format.Format_RGB888).copy()


class _ScreenCanvas(QLabel):
    """Aspect-ratio preserving screenshot surface mapping mouse events to device coords."""

    device_hovered = Signal(int, int)
    hover_left = Signal()
    device_clicked = Signal(int, int)

    def __init__(self, parent: QFrame | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("previewCanvas")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(260, 380)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setText("尚未获取画面\n请先连接模拟器或启用 Mock 演示")

        self._pixmap_src: QPixmap | None = None
        self._device_size: tuple[int, int] | None = None
        self._drawn_rect = QRect()

    def set_frame(self, frame: np.ndarray) -> None:
        qimg = bgr_to_qimage(frame)
        self._pixmap_src = QPixmap.fromImage(qimg)
        h, w = frame.shape[:2]
        self._device_size = (w, h)
        self._render_scaled()

    def clear_frame(self) -> None:
        self._pixmap_src = None
        self._device_size = None
        self._drawn_rect = QRect()
        self.setPixmap(QPixmap())
        self.setText("尚未获取画面\n请先连接模拟器或启用 Mock 演示")

    def _render_scaled(self) -> None:
        if self._pixmap_src is None or self.width() <= 4 or self.height() <= 4:
            return
        scaled = self._pixmap_src.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        self._drawn_rect = QRect(x, y, scaled.width(), scaled.height())

    def _map_to_device(self, pos: QPoint) -> tuple[int, int] | None:
        if (
            self._device_size is None
            or self._drawn_rect.isEmpty()
            or not self._drawn_rect.contains(pos)
        ):
            return None
        dev_w, dev_h = self._device_size
        rel_x = (pos.x() - self._drawn_rect.x()) / max(1, self._drawn_rect.width())
        rel_y = (pos.y() - self._drawn_rect.y()) / max(1, self._drawn_rect.height())
        dx = min(dev_w - 1, max(0, int(rel_x * dev_w)))
        dy = min(dev_h - 1, max(0, int(rel_y * dev_h)))
        return (dx, dy)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._render_scaled()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        mapped = self._map_to_device(event.position().toPoint())
        if mapped is None:
            self.hover_left.emit()
        else:
            self.device_hovered.emit(mapped[0], mapped[1])
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.hover_left.emit()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            mapped = self._map_to_device(event.position().toPoint())
            if mapped is not None:
                self.device_clicked.emit(mapped[0], mapped[1])
        super().mousePressEvent(event)


class PreviewPanel(QFrame):
    """Right-side live emulator screenshot preview and coordinate inspector."""

    refresh_requested = Signal()
    auto_refresh_toggled = Signal(bool)
    preview_tap_requested = Signal(int, int)
    send_to_crop_requested = Signal(object)

    def __init__(self, parent: QFrame | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("previewPanel")
        self._last_frame: np.ndarray | None = None
        self._connected = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        title = QLabel("模拟器画面预览")
        title.setObjectName("sectionTitle")
        header_row.addWidget(title)
        header_row.addStretch()

        self.meta_label = QLabel("未连接")
        self.meta_label.setObjectName("mutedText")
        header_row.addWidget(self.meta_label)
        layout.addLayout(header_row)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.refresh_btn = QPushButton("刷新截图")
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.clicked.connect(self.refresh_requested)
        toolbar.addWidget(self.refresh_btn)

        self.auto_checkbox = QCheckBox("自动刷新")
        self.auto_checkbox.setEnabled(False)
        self.auto_checkbox.toggled.connect(self.auto_refresh_toggled)
        toolbar.addWidget(self.auto_checkbox)

        self.save_btn = QPushButton("保存截图")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save_current_screenshot)
        toolbar.addWidget(self.save_btn)

        self.crop_btn = QPushButton("送至裁剪")
        self.crop_btn.setEnabled(False)
        self.crop_btn.clicked.connect(self._send_to_crop)
        toolbar.addWidget(self.crop_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self.canvas = _ScreenCanvas(self)
        self.canvas.device_hovered.connect(self._on_canvas_hovered)
        self.canvas.hover_left.connect(self._on_canvas_hover_left)
        self.canvas.device_clicked.connect(self._on_canvas_clicked)
        layout.addWidget(self.canvas, 1)

        footer = QHBoxLayout()
        self.coord_label = QLabel("鼠标坐标: -")
        self.coord_label.setObjectName("mutedText")
        footer.addWidget(self.coord_label)
        footer.addStretch()

        self.click_through_checkbox = QCheckBox("允许点击画面直接测试")
        self.click_through_checkbox.setChecked(False)
        self.click_through_checkbox.setEnabled(False)
        footer.addWidget(self.click_through_checkbox)
        layout.addLayout(footer)

    def set_connected(self, connected: bool, source_text: str = "") -> None:
        self._connected = connected
        self.refresh_btn.setEnabled(connected)
        self.auto_checkbox.setEnabled(connected)
        self.click_through_checkbox.setEnabled(connected)
        if not connected:
            self.auto_checkbox.setChecked(False)
            self.click_through_checkbox.setChecked(False)
            self.save_btn.setEnabled(False)
            self.crop_btn.setEnabled(False)
            self._last_frame = None
            self.canvas.clear_frame()
            self.meta_label.setText("未连接")
            self.coord_label.setText("鼠标坐标: -")
        elif source_text:
            self.meta_label.setText(source_text)

    def update_frame(self, frame: np.ndarray, latency_ms: float, source_label: str) -> None:
        self._last_frame = frame
        self.canvas.set_frame(frame)
        self.save_btn.setEnabled(True)
        self.crop_btn.setEnabled(True)
        h, w = frame.shape[:2]
        self.meta_label.setText(f"{source_label} · {w}×{h} · {latency_ms:.0f} ms")

    def _send_to_crop(self) -> None:
        if self._last_frame is not None:
            self.send_to_crop_requested.emit(self._last_frame.copy())

    def _on_canvas_hovered(self, x: int, y: int) -> None:
        self.coord_label.setText(f"设备坐标: ({x}, {y})")

    def _on_canvas_hover_left(self) -> None:
        self.coord_label.setText("鼠标坐标: -")

    def _on_canvas_clicked(self, x: int, y: int) -> None:
        if self._connected and self.click_through_checkbox.isChecked():
            self.preview_tap_requested.emit(x, y)

    def _save_current_screenshot(self) -> None:
        if self._last_frame is None:
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"screenshot_{stamp}.png"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存当前截图",
            default_name,
            "PNG 图片 (*.png)",
        )
        if not file_path:
            return
        target = Path(file_path)
        ok, encoded = cv2.imencode(".png", self._last_frame)
        if ok:
            encoded.tofile(str(target))
