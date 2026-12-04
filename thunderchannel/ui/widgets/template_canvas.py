"""Interactive screenshot canvas supporting crop selection, ROI drag, and match overlays."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from thunderchannel.ui.widgets.preview_panel import bgr_to_qimage

DragMode = Literal["crop", "roi"]


@dataclass(frozen=True)
class MatchOverlayItem:
    """Visual overlay annotation for a template match candidate on the canvas."""

    label: str
    rect: tuple[int, int, int, int]
    matched: bool
    tap_point: tuple[int, int] | None = None


class TemplateCanvas(QWidget):
    """Custom-painted screenshot canvas with pixel-accurate drag selection and overlays."""

    crop_selected = Signal(int, int, int, int)  # x, y, w, h in image pixels
    roi_selected = Signal(int, int, int, int)  # x, y, w, h in image pixels
    pixel_hovered = Signal(int, int)
    hover_left = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("templateCanvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumSize(280, 380)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._frame: np.ndarray | None = None
        self._pixmap: QPixmap | None = None
        self._img_size: tuple[int, int] | None = None

        self._drag_mode: DragMode = "crop"
        self._dragging = False
        self._drag_start_px: tuple[int, int] | None = None
        self._drag_current_px: tuple[int, int] | None = None

        self._crop_rect: tuple[int, int, int, int] | None = None
        self._roi_rect: tuple[int, int, int, int] | None = None
        self._match_overlays: list[MatchOverlayItem] = []

    @property
    def frame(self) -> np.ndarray | None:
        return self._frame

    @property
    def image_size(self) -> tuple[int, int] | None:
        return self._img_size

    @property
    def crop_rect(self) -> tuple[int, int, int, int] | None:
        return self._crop_rect

    def set_drag_mode(self, mode: DragMode) -> None:
        self._drag_mode = mode

    def set_frame(self, frame: np.ndarray, preserve_crop: bool = False) -> None:
        """Load a BGR uint8 screenshot into the canvas."""
        self._frame = frame.copy()
        qimg = bgr_to_qimage(self._frame)
        self._pixmap = QPixmap.fromImage(qimg)
        h, w = self._frame.shape[:2]
        self._img_size = (w, h)
        if not preserve_crop:
            self._crop_rect = None
        self._match_overlays.clear()
        self.update()

    def clear_overlays(self) -> None:
        """Clear active crop selection and match test overlays."""
        self._crop_rect = None
        self._match_overlays.clear()
        self.update()

    def set_crop_rect(self, rect: tuple[int, int, int, int] | None) -> None:
        self._crop_rect = rect
        self.update()

    def set_roi_rect(self, rect: tuple[int, int, int, int] | None) -> None:
        self._roi_rect = rect
        self.update()

    def set_match_overlays(self, overlays: list[MatchOverlayItem]) -> None:
        self._match_overlays = list(overlays)
        self.update()

    def extract_cropped_patch(self) -> np.ndarray | None:
        """Return a BGR copy of the currently selected ``crop_rect``, or ``None``."""
        if self._frame is None or self._crop_rect is None:
            return None
        x, y, w, h = self._crop_rect
        fh, fw = self._frame.shape[:2]
        x1 = max(0, min(fw - 1, x))
        y1 = max(0, min(fh - 1, y))
        x2 = max(x1 + 1, min(fw, x + w))
        y2 = max(y1 + 1, min(fh, y + h))
        return self._frame[y1:y2, x1:x2].copy()

    def _compute_drawn_rect(self) -> QRectF:
        if self._img_size is None:
            return QRectF()
        iw, ih = self._img_size
        cw = max(1, self.width() - 16)
        ch = max(1, self.height() - 16)
        scale = min(cw / iw, ch / ih)
        dw = iw * scale
        dh = ih * scale
        dx = (self.width() - dw) / 2.0
        dy = (self.height() - dh) / 2.0
        return QRectF(dx, dy, dw, dh)

    def _widget_to_image(self, pos: QPoint, clamp: bool = False) -> tuple[int, int] | None:
        if self._img_size is None:
            return None
        drawn = self._compute_drawn_rect()
        if drawn.isEmpty():
            return None
        if not clamp and not drawn.contains(pos.x(), pos.y()):
            return None
        iw, ih = self._img_size
        rel_x = (pos.x() - drawn.x()) / max(1.0, drawn.width())
        rel_y = (pos.y() - drawn.y()) / max(1.0, drawn.height())
        rel_x = max(0.0, min(1.0, rel_x))
        rel_y = max(0.0, min(1.0, rel_y))
        ix = min(iw - 1, max(0, int(rel_x * iw)))
        iy = min(ih - 1, max(0, int(rel_y * ih)))
        return (ix, iy)

    def _image_rect_to_widget(self, rect: tuple[int, int, int, int], drawn: QRectF) -> QRectF:
        assert self._img_size is not None
        iw, ih = self._img_size
        x, y, w, h = rect
        sx = drawn.width() / iw
        sy = drawn.height() / ih
        return QRectF(drawn.x() + x * sx, drawn.y() + y * sy, w * sx, h * sy)

    def _image_point_to_widget(self, pt: tuple[int, int], drawn: QRectF) -> QPoint:
        assert self._img_size is not None
        iw, ih = self._img_size
        sx = drawn.width() / iw
        sy = drawn.height() / ih
        return QPoint(
            int(round(drawn.x() + pt[0] * sx)),
            int(round(drawn.y() + pt[1] * sy)),
        )

    @staticmethod
    def _normalize_drag_box(
        p1: tuple[int, int],
        p2: tuple[int, int],
        img_size: tuple[int, int],
    ) -> tuple[int, int, int, int]:
        iw, ih = img_size
        x1 = max(0, min(p1[0], p2[0]))
        y1 = max(0, min(p1[1], p2[1]))
        x2 = min(iw, max(p1[0], p2[0]) + 1)
        y2 = min(ih, max(p1[1], p2[1]) + 1)
        return (x1, y1, max(1, x2 - x1), max(1, y2 - y1))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._img_size is not None:
            pt = self._widget_to_image(event.position().toPoint(), clamp=False)
            if pt is not None:
                self._dragging = True
                self._drag_start_px = pt
                self._drag_current_px = pt
                self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position().toPoint()
        hovered = self._widget_to_image(pos, clamp=False)
        if hovered is None:
            self.hover_left.emit()
        else:
            self.pixel_hovered.emit(hovered[0], hovered[1])

        if self._dragging and self._img_size is not None and self._drag_start_px is not None:
            clamped = self._widget_to_image(pos, clamp=True)
            if clamped is not None:
                self._drag_current_px = clamped
                self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._dragging
            and self._img_size is not None
            and self._drag_start_px is not None
        ):
            end_pt = self._widget_to_image(event.position().toPoint(), clamp=True)
            if end_pt is not None:
                box = self._normalize_drag_box(self._drag_start_px, end_pt, self._img_size)
                if box[2] >= 4 and box[3] >= 4:
                    if self._drag_mode == "crop":
                        self._crop_rect = box
                        self.crop_selected.emit(*box)
                    else:
                        self._roi_rect = box
                        self.roi_selected.emit(*box)
            self._dragging = False
            self._drag_start_px = None
            self._drag_current_px = None
            self.update()
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.hover_left.emit()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self._pixmap is None or self._img_size is None:
            painter.setPen(QColor("#7d8aa1"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "尚未加载工作画面\n点击上方「从当前设备抓取画面」或「加载本地图片」\n随后可在画面上拖拽框选按钮模板或搜索 ROI",
            )
            return

        drawn = self._compute_drawn_rect()
        painter.drawPixmap(drawn.toRect(), self._pixmap)

        # 1. Draw configured ROI rectangle (skip when full-screen [0, 0, iw, ih])
        if self._roi_rect is not None and self._roi_rect != (
            0,
            0,
            self._img_size[0],
            self._img_size[1],
        ):
            roi_wrect = self._image_rect_to_widget(self._roi_rect, drawn)
            roi_pen = QPen(QColor("#f59e0b"), 1.8, Qt.PenStyle.DashLine)
            painter.setPen(roi_pen)
            painter.setBrush(QColor(245, 158, 11, 22))
            painter.drawRect(roi_wrect)
            self._draw_badge(painter, roi_wrect.topLeft(), "ROI 搜索区", QColor("#b45309"))

        # 2. Draw active crop rectangle (or live drag box)
        active_crop = self._crop_rect
        active_mode = "crop"
        if (
            self._dragging
            and self._drag_start_px is not None
            and self._drag_current_px is not None
        ):
            active_crop = self._normalize_drag_box(
                self._drag_start_px, self._drag_current_px, self._img_size
            )
            active_mode = self._drag_mode
            if active_mode == "roi":
                drag_roi_wrect = self._image_rect_to_widget(active_crop, drawn)
                painter.setPen(QPen(QColor("#fbbf24"), 2.0, Qt.PenStyle.DashDotLine))
                painter.setBrush(QColor(251, 191, 36, 35))
                painter.drawRect(drag_roi_wrect)

        if active_crop is not None and active_mode == "crop":
            crop_wrect = self._image_rect_to_widget(active_crop, drawn)
            painter.setPen(QPen(QColor("#38bdf8"), 2.0, Qt.PenStyle.SolidLine))
            painter.setBrush(QColor(56, 189, 248, 32))
            painter.drawRect(crop_wrect)
            cx, cy, cw, ch = active_crop
            self._draw_badge(
                painter,
                crop_wrect.bottomLeft(),
                f"裁剪 {cw}×{ch} @({cx},{cy})",
                QColor("#0369a1"),
                above=False,
            )

        # 3. Draw match result overlays and recommended tap points
        for item in self._match_overlays:
            m_wrect = self._image_rect_to_widget(item.rect, drawn)
            color = QColor("#22c55e") if item.matched else QColor("#ef4444")
            badge_bg = QColor("#15803d") if item.matched else QColor("#b91c1c")
            pen_style = Qt.PenStyle.SolidLine if item.matched else Qt.PenStyle.DashLine
            painter.setPen(QPen(color, 2.4, pen_style))
            painter.setBrush(
                QColor(34, 197, 94, 36) if item.matched else QColor(239, 68, 68, 28)
            )
            painter.drawRect(m_wrect)
            self._draw_badge(painter, m_wrect.topLeft(), item.label, badge_bg)

            if item.tap_point is not None:
                wpt = self._image_point_to_widget(item.tap_point, drawn)
                painter.setPen(QPen(QColor("#f43f5e"), 2.2))
                painter.setBrush(QColor("#ffffff"))
                painter.drawLine(wpt.x() - 9, wpt.y(), wpt.x() + 9, wpt.y())
                painter.drawLine(wpt.x(), wpt.y() - 9, wpt.x(), wpt.y() + 9)
                painter.drawEllipse(wpt, 4, 4)

    @staticmethod
    def _draw_badge(
        painter: QPainter,
        anchor,
        text: str,
        bg_color: QColor,
        above: bool = True,
    ) -> None:
        font = QFont("Microsoft YaHei UI", 8)
        font.setBold(True)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        tw = metrics.horizontalAdvance(text) + 10
        th = metrics.height() + 4
        bx = max(2, int(anchor.x()))
        by = int(anchor.y()) - th if above else int(anchor.y()) + 2
        by = max(2, by)
        rect = QRect(bx, by, tw, th)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_color)
        painter.drawRoundedRect(rect, 3, 3)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
