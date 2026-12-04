"""Material management page: screenshot capture/load, crop, ROI config, and live match testing."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.logger import get_logger
from thunderchannel.core.vision import (
    TemplateMatcher,
    TemplateRegistry,
    TemplateSpec,
    build_default_image_relpath,
    map_resolution,
    read_image_bgr,
)
from thunderchannel.game import create_game_screen_detector
from thunderchannel.services.device_service import DeviceService
from thunderchannel.ui.widgets.preview_panel import bgr_to_qimage
from thunderchannel.ui.widgets.template_canvas import MatchOverlayItem, TemplateCanvas

_logger = get_logger("ui.template_page")


class TemplatePage(QWidget):
    """Visual template editor, cropper, and OpenCV matching / screen detection workbench."""

    def __init__(
        self,
        config_manager: ConfigManager,
        device_service: DeviceService,
        registry: TemplateRegistry | None = None,
        matcher: TemplateMatcher | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self.device_service = device_service
        self.registry = registry if registry is not None else TemplateRegistry()
        self.matcher = matcher if matcher is not None else TemplateMatcher()

        self._awaiting_device_frame = False
        self._cropped_patch: np.ndarray | None = None
        self._selected_template_id: str | None = None
        self._updating_roi_controls = False

        self._build_ui()
        self._bind_signals()
        self.refresh_template_table()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(10)

        # Top toolbar card: image source + canvas drag mode
        top_bar = QFrame()
        top_bar.setObjectName("cardPanel")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(12, 8, 12, 8)
        top_layout.setSpacing(8)

        self.capture_device_btn = QPushButton("抓取设备画面")
        self.capture_device_btn.setObjectName("primaryButton")
        self.capture_device_btn.clicked.connect(self.capture_from_device)
        top_layout.addWidget(self.capture_device_btn)

        self.load_file_btn = QPushButton("加载本地图片...")
        self.load_file_btn.clicked.connect(self._on_load_file_clicked)
        top_layout.addWidget(self.load_file_btn)

        top_layout.addSpacing(10)
        self.mode_crop_radio = QRadioButton("框选裁剪模板")
        self.mode_crop_radio.setChecked(True)
        self.mode_roi_radio = QRadioButton("框选搜索 ROI")
        self.mode_crop_radio.toggled.connect(self._on_drag_mode_changed)
        top_layout.addWidget(self.mode_crop_radio)
        top_layout.addWidget(self.mode_roi_radio)

        self.clear_overlay_btn = QPushButton("清除标记")
        self.clear_overlay_btn.clicked.connect(self._clear_canvas_overlays)
        top_layout.addWidget(self.clear_overlay_btn)

        top_layout.addStretch()
        self.source_info_label = QLabel("未加载画面")
        self.source_info_label.setObjectName("mutedText")
        top_layout.addWidget(self.source_info_label)
        outer.addWidget(top_bar)

        # Main horizontal splitter: Left = TemplateCanvas, Right = Editor + Table + Tester
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left side: canvas + hover coordinate footer
        canvas_container = QWidget()
        canvas_layout = QVBoxLayout(canvas_container)
        canvas_layout.setContentsMargins(0, 0, 4, 0)
        canvas_layout.setSpacing(6)

        self.canvas = TemplateCanvas()
        canvas_layout.addWidget(self.canvas, 1)

        self.canvas_status_label = QLabel("像素坐标: -  |  提示：加载画面后按住左键拖拽框选目标按钮")
        self.canvas_status_label.setObjectName("mutedText")
        canvas_layout.addWidget(self.canvas_status_label)
        splitter.addWidget(canvas_container)

        # Right side: scrollable inspector cards
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setMinimumWidth(330)

        right_content = QWidget()
        right_layout = QVBoxLayout(right_content)
        right_layout.setContentsMargins(4, 0, 4, 0)
        right_layout.setSpacing(10)

        # Card 1: Registered Templates Table
        list_card = QFrame()
        list_card.setObjectName("cardPanel")
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(12, 10, 12, 10)
        list_layout.setSpacing(8)

        list_hdr = QHBoxLayout()
        list_title = QLabel("模板库")
        list_title.setObjectName("sectionTitle")
        list_hdr.addWidget(list_title)
        list_hdr.addStretch()

        list_hdr.addWidget(QLabel("分类:"))
        self.filter_cat_combo = QComboBox()
        self.filter_cat_combo.addItem("全部", "all")
        for cat in ("common", "dungeon", "rewards", "mock"):
            self.filter_cat_combo.addItem(cat, cat)
        self.filter_cat_combo.currentIndexChanged.connect(self.refresh_template_table)
        list_hdr.addWidget(self.filter_cat_combo)

        self.new_btn = QPushButton("新建")
        self.new_btn.clicked.connect(self.prepare_new_template)
        list_hdr.addWidget(self.new_btn)
        list_layout.addLayout(list_hdr)

        self.template_table = QTableWidget(0, 4)
        self.template_table.setHorizontalHeaderLabels(["模板 ID", "名称", "分类", "阈值"])
        self.template_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.template_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.template_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.template_table.setAlternatingRowColors(True)
        self.template_table.verticalHeader().setVisible(False)
        self.template_table.setMinimumHeight(135)
        self.template_table.setMaximumHeight(185)
        hdr = self.template_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.template_table.itemSelectionChanged.connect(self._on_table_selection_changed)
        list_layout.addWidget(self.template_table)

        pack_row = QHBoxLayout()
        self.import_pack_btn = QPushButton("导入素材包...")
        self.import_pack_btn.clicked.connect(self._on_import_bundle)
        pack_row.addWidget(self.import_pack_btn)

        self.export_pack_btn = QPushButton("导出素材包...")
        self.export_pack_btn.clicked.connect(self._on_export_bundle)
        pack_row.addWidget(self.export_pack_btn)

        self.open_tpl_dir_btn = QPushButton("打开目录")
        self.open_tpl_dir_btn.clicked.connect(self._open_templates_dir)
        pack_row.addWidget(self.open_tpl_dir_btn)
        pack_row.addStretch()
        list_layout.addLayout(pack_row)
        right_layout.addWidget(list_card)

        # Card 2: Template Metadata & Crop Patch Editor
        edit_card = QFrame()
        edit_card.setObjectName("cardPanel")
        edit_layout = QVBoxLayout(edit_card)
        edit_layout.setContentsMargins(12, 10, 12, 10)
        edit_layout.setSpacing(8)

        edit_title = QLabel("模板配置与裁剪预览")
        edit_title.setObjectName("sectionTitle")
        edit_layout.addWidget(edit_title)

        thumb_row = QHBoxLayout()
        self.patch_preview = QLabel("未裁剪")
        self.patch_preview.setObjectName("previewCanvas")
        self.patch_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.patch_preview.setFixedSize(130, 72)
        thumb_row.addWidget(self.patch_preview)

        self.patch_info_label = QLabel("在左侧画面拖拽即可截取模板图像，\n或从上方列表选择已有模板编辑。")
        self.patch_info_label.setObjectName("mutedText")
        self.patch_info_label.setWordWrap(True)
        thumb_row.addWidget(self.patch_info_label, 1)
        edit_layout.addLayout(thumb_row)

        form = QFormLayout()
        form.setSpacing(7)

        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("如 dungeon.start_button")
        form.addRow("模板 ID：", self.id_edit)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("如 开始战斗按钮")
        form.addRow("显示名称：", self.name_edit)

        cat_thresh_row = QHBoxLayout()
        self.category_combo = QComboBox()
        self.category_combo.setEditable(True)
        for cat in ("common", "dungeon", "rewards", "mock"):
            self.category_combo.addItem(cat)
        cat_thresh_row.addWidget(self.category_combo, 1)

        cat_thresh_row.addWidget(QLabel("阈值:"))
        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.10, 1.00)
        self.threshold_spin.setSingleStep(0.02)
        self.threshold_spin.setDecimals(2)
        self.threshold_spin.setValue(self.config_manager.config.vision.default_threshold)
        cat_thresh_row.addWidget(self.threshold_spin)
        form.addRow("分类 / 阈值：", cat_thresh_row)

        method_row = QHBoxLayout()
        self.method_combo = QComboBox()
        for m in ("TM_CCOEFF_NORMED", "TM_CCORR_NORMED", "TM_SQDIFF_NORMED"):
            self.method_combo.addItem(m, m)
        method_row.addWidget(self.method_combo, 1)

        self.grayscale_chk = QCheckBox("灰度")
        method_row.addWidget(self.grayscale_chk)

        self.mock_chk = QCheckBox("测试素材")
        self.mock_chk.setToolTip("标记为模拟/调试测试素材，与真实游戏截图素材区分")
        method_row.addWidget(self.mock_chk)
        form.addRow("算法选项：", method_row)

        # Normalized ROI [left, top, right, bottom]
        roi_spins_row = QHBoxLayout()
        roi_spins_row.setSpacing(4)
        self.roi_left_spin = self._make_roi_spin(0.0)
        self.roi_top_spin = self._make_roi_spin(0.0)
        self.roi_right_spin = self._make_roi_spin(1.0)
        self.roi_bottom_spin = self._make_roi_spin(1.0)
        for spin in (
            self.roi_left_spin,
            self.roi_top_spin,
            self.roi_right_spin,
            self.roi_bottom_spin,
        ):
            spin.valueChanged.connect(self._sync_roi_spin_to_canvas)
            roi_spins_row.addWidget(spin)
        form.addRow("ROI(左上右下)：", roi_spins_row)

        roi_helper_row = QHBoxLayout()
        self.roi_around_crop_btn = QPushButton("按裁剪区外扩 10%")
        self.roi_around_crop_btn.clicked.connect(self._set_roi_around_crop)
        roi_helper_row.addWidget(self.roi_around_crop_btn)

        self.roi_full_btn = QPushButton("全屏 [0,0,1,1]")
        self.roi_full_btn.clicked.connect(self._reset_full_roi)
        roi_helper_row.addWidget(self.roi_full_btn)
        roi_helper_row.addStretch()
        form.addRow("", roi_helper_row)

        offset_row = QHBoxLayout()
        offset_row.addWidget(QLabel("X:"))
        self.offset_x_spin = QSpinBox()
        self.offset_x_spin.setRange(-2000, 2000)
        offset_row.addWidget(self.offset_x_spin)
        offset_row.addWidget(QLabel("Y:"))
        self.offset_y_spin = QSpinBox()
        self.offset_y_spin.setRange(-2000, 2000)
        offset_row.addWidget(self.offset_y_spin)
        offset_row.addStretch()
        form.addRow("点击偏移(px)：", offset_row)

        ref_row = QHBoxLayout()
        ref_w, ref_h = self.config_manager.config.device.reference_resolution
        self.ref_w_spin = QSpinBox()
        self.ref_w_spin.setRange(100, 4096)
        self.ref_w_spin.setValue(ref_w)
        self.ref_h_spin = QSpinBox()
        self.ref_h_spin.setRange(100, 4096)
        self.ref_h_spin.setValue(ref_h)
        ref_row.addWidget(self.ref_w_spin)
        ref_row.addWidget(QLabel("×"))
        ref_row.addWidget(self.ref_h_spin)
        self.use_frame_res_btn = QPushButton("取当前画面")
        self.use_frame_res_btn.clicked.connect(self._use_current_frame_resolution)
        ref_row.addWidget(self.use_frame_res_btn)
        ref_row.addStretch()
        form.addRow("参考分辨率：", ref_row)

        edit_layout.addLayout(form)

        save_row = QHBoxLayout()
        self.save_btn = QPushButton("保存模板")
        self.save_btn.setObjectName("primaryButton")
        self.save_btn.clicked.connect(self.save_current_template)
        save_row.addWidget(self.save_btn)

        self.delete_btn = QPushButton("删除模板")
        self.delete_btn.setObjectName("dangerButton")
        self.delete_btn.setEnabled(False)
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        save_row.addWidget(self.delete_btn)
        save_row.addStretch()
        edit_layout.addLayout(save_row)

        self.editor_feedback_label = QLabel("")
        self.editor_feedback_label.setObjectName("mutedText")
        self.editor_feedback_label.setWordWrap(True)
        edit_layout.addWidget(self.editor_feedback_label)
        right_layout.addWidget(edit_card)

        # Card 3: Matching & Screen Identification Workbench
        test_card = QFrame()
        test_card.setObjectName("cardPanel")
        test_layout = QVBoxLayout(test_card)
        test_layout.setContentsMargins(12, 10, 12, 10)
        test_layout.setSpacing(8)

        test_title = QLabel("即时匹配与页面识别测试")
        test_title.setObjectName("sectionTitle")
        test_layout.addWidget(test_title)

        test_btn_row = QHBoxLayout()
        self.test_single_btn = QPushButton("测试当前模板匹配")
        self.test_single_btn.setObjectName("primaryButton")
        self.test_single_btn.clicked.connect(self.run_single_match_test)
        test_btn_row.addWidget(self.test_single_btn)

        self.test_screen_btn = QPushButton("识别当前页面与全部模板")
        self.test_screen_btn.clicked.connect(self.run_full_screen_test)
        test_btn_row.addWidget(self.test_screen_btn)
        test_btn_row.addStretch()
        test_layout.addLayout(test_btn_row)

        self.match_result_label = QLabel("尚未执行匹配测试")
        self.match_result_label.setObjectName("mutedText")
        self.match_result_label.setWordWrap(True)
        test_layout.addWidget(self.match_result_label)
        right_layout.addWidget(test_card)

        right_layout.addStretch()
        right_scroll.setWidget(right_content)
        splitter.addWidget(right_scroll)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 6)
        splitter.setSizes([380, 420])
        outer.addWidget(splitter, 1)

    @staticmethod
    def _make_roi_spin(default: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(0.0, 1.0)
        spin.setSingleStep(0.05)
        spin.setDecimals(3)
        spin.setValue(default)
        return spin

    def _bind_signals(self) -> None:
        self.device_service.screenshot_ready.connect(self._on_device_screenshot_ready)
        self.canvas.crop_selected.connect(self._on_canvas_crop_selected)
        self.canvas.roi_selected.connect(self._on_canvas_roi_selected)
        self.canvas.pixel_hovered.connect(self._on_canvas_hovered)
        self.canvas.hover_left.connect(
            lambda: self.canvas_status_label.setText("像素坐标: -")
        )

    def reload_defaults_from_config(self) -> None:
        """Sync default threshold and reference resolution when global settings change."""
        if self._selected_template_id is None and self._cropped_patch is None:
            cfg = self.config_manager.config
            self.threshold_spin.setValue(cfg.vision.default_threshold)
            self.ref_w_spin.setValue(cfg.device.reference_resolution[0])
            self.ref_h_spin.setValue(cfg.device.reference_resolution[1])

    # ---- Image Loading ----

    def load_working_frame(self, frame: np.ndarray, source_desc: str, is_mock: bool = False) -> None:
        """Load a BGR screenshot into the canvas for cropping and testing."""
        self.canvas.set_frame(frame)
        self._cropped_patch = None
        h, w = frame.shape[:2]
        self.source_info_label.setText(f"{source_desc} ({w}×{h})")
        if self._selected_template_id is None:
            self.ref_w_spin.setValue(w)
            self.ref_h_spin.setValue(h)
            self.mock_chk.setChecked(is_mock)
        self._sync_roi_spin_to_canvas()

    def capture_from_device(self) -> None:
        """Grab the latest or fresh screenshot from the connected emulator / MockDevice."""
        if not self.device_service.is_connected:
            if self.device_service.last_frame is not None:
                self.load_working_frame(self.device_service.last_frame, "最近缓存画面")
                return
            self.editor_feedback_label.setText("尚未连接模拟器或 Mock 设备，也可点击「加载本地图片」")
            return

        is_mock = self.device_service.current_mode == "mock"
        if self.device_service.last_frame is not None:
            self.load_working_frame(
                self.device_service.last_frame,
                f"设备 {self.device_service.current_serial}",
                is_mock=is_mock,
            )
        self._awaiting_device_frame = True
        self.device_service.refresh_screenshot()

    def _on_device_screenshot_ready(
        self,
        frame: object,
        _latency_ms: float,
        source_label: str,
    ) -> None:
        if not isinstance(frame, np.ndarray):
            return
        # Update canvas only when explicitly requested or when canvas has no image yet
        if self._awaiting_device_frame or self.canvas.frame is None:
            self._awaiting_device_frame = False
            is_mock = self.device_service.current_mode == "mock"
            self.load_working_frame(frame, source_label, is_mock=is_mock)

    def load_local_image(self, path: Path | str) -> None:
        """Load a local screenshot file (Unicode path safe) into the canvas."""
        img = read_image_bgr(path)
        p = Path(path)
        self.load_working_frame(img, f"本地: {p.name}", is_mock=False)
        _logger.info("素材管理已加载本地图片: %s (%dx%d)", p, img.shape[1], img.shape[0])

    def _on_load_file_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "加载本地游戏截图",
            "",
            "图片文件 (*.png *.jpg *.jpeg *.bmp);;所有文件 (*)",
        )
        if not file_path:
            return
        try:
            self.load_local_image(file_path)
        except Exception as exc:
            QMessageBox.warning(self, "加载图片失败", f"无法读取所选图片：\n{exc}")

    # ---- Canvas Interactions ----

    def _on_drag_mode_changed(self) -> None:
        mode = "crop" if self.mode_crop_radio.isChecked() else "roi"
        self.canvas.set_drag_mode(mode)

    def _clear_canvas_overlays(self) -> None:
        self._cropped_patch = None
        self.canvas.clear_overlays()
        if self._selected_template_id is None:
            self._set_patch_thumbnail(None, "已清除裁剪选区")

    def _on_canvas_hovered(self, x: int, y: int) -> None:
        crop = self.canvas.crop_rect
        crop_txt = f"  |  当前裁剪: ({crop[0]}, {crop[1]}, {crop[2]}×{crop[3]})" if crop else ""
        self.canvas_status_label.setText(f"像素坐标: ({x}, {y}){crop_txt}")

    def _on_canvas_crop_selected(self, x: int, y: int, w: int, h: int) -> None:
        patch = self.canvas.extract_cropped_patch()
        if patch is None:
            return
        self._cropped_patch = patch
        self._set_patch_thumbnail(patch, f"新裁剪区域：{w}×{h} px  位置 ({x}, {y})")
        if self.canvas.image_size is not None and self._selected_template_id is None:
            iw, ih = self.canvas.image_size
            self.ref_w_spin.setValue(iw)
            self.ref_h_spin.setValue(ih)

    def _on_canvas_roi_selected(self, x: int, y: int, w: int, h: int) -> None:
        if self.canvas.image_size is None:
            return
        iw, ih = self.canvas.image_size
        mapping = map_resolution((iw, ih), (iw, ih))
        left, top, right, bottom = mapping.pixels_to_roi(x, y, w, h)
        self._set_roi_spins((left, top, right, bottom))
        self._sync_roi_spin_to_canvas()

    def _set_roi_spins(self, roi: tuple[float, float, float, float]) -> None:
        self._updating_roi_controls = True
        try:
            self.roi_left_spin.setValue(roi[0])
            self.roi_top_spin.setValue(roi[1])
            self.roi_right_spin.setValue(roi[2])
            self.roi_bottom_spin.setValue(roi[3])
        finally:
            self._updating_roi_controls = False

    def _current_roi_tuple(self) -> tuple[float, float, float, float]:
        return (
            round(self.roi_left_spin.value(), 4),
            round(self.roi_top_spin.value(), 4),
            round(self.roi_right_spin.value(), 4),
            round(self.roi_bottom_spin.value(), 4),
        )

    def _sync_roi_spin_to_canvas(self) -> None:
        if self._updating_roi_controls or self.canvas.image_size is None:
            return
        roi = self._current_roi_tuple()
        if not (0.0 <= roi[0] < roi[2] <= 1.0 and 0.0 <= roi[1] < roi[3] <= 1.0):
            return
        iw, ih = self.canvas.image_size
        ref = (self.ref_w_spin.value(), self.ref_h_spin.value())
        mapping = map_resolution((iw, ih), ref, frame=self.canvas.frame)
        self.canvas.set_roi_rect(mapping.roi_to_pixels(roi))

    def _set_roi_around_crop(self) -> None:
        crop = self.canvas.crop_rect
        img_size = self.canvas.image_size
        if crop is None or img_size is None:
            self.editor_feedback_label.setText("请先在画面上拖拽框选裁剪区域")
            return
        iw, ih = img_size
        cx, cy, cw, ch = crop
        pad_x = int(round(iw * 0.10))
        pad_y = int(round(ih * 0.10))
        x1 = max(0, cx - pad_x)
        y1 = max(0, cy - pad_y)
        x2 = min(iw, cx + cw + pad_x)
        y2 = min(ih, cy + ch + pad_y)
        mapping = map_resolution((iw, ih), (iw, ih))
        roi = mapping.pixels_to_roi(x1, y1, x2 - x1, y2 - y1)
        self._set_roi_spins(roi)
        self._sync_roi_spin_to_canvas()

    def _reset_full_roi(self) -> None:
        self._set_roi_spins((0.0, 0.0, 1.0, 1.0))
        self._sync_roi_spin_to_canvas()

    def _use_current_frame_resolution(self) -> None:
        if self.canvas.image_size is not None:
            self.ref_w_spin.setValue(self.canvas.image_size[0])
            self.ref_h_spin.setValue(self.canvas.image_size[1])

    def _set_patch_thumbnail(self, patch_bgr: np.ndarray | None, info_text: str) -> None:
        self.patch_info_label.setText(info_text)
        if patch_bgr is None or patch_bgr.size == 0:
            self.patch_preview.setPixmap(QPixmap())
            self.patch_preview.setText("未裁剪")
            return
        qimg = bgr_to_qimage(patch_bgr)
        pix = QPixmap.fromImage(qimg).scaled(
            self.patch_preview.width() - 6,
            self.patch_preview.height() - 6,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.patch_preview.setPixmap(pix)

    # ---- Registry Table & Form CRUD ----

    def refresh_template_table(self, select_id: str | None = None) -> None:
        """Refresh the registered template table, preserving or selecting ``select_id``."""
        cat_filter = str(self.filter_cat_combo.currentData() or "all")
        # Refresh dynamic categories into filter & category combos
        known_cats = self.registry.list_categories()
        existing_filter_cats = {
            str(self.filter_cat_combo.itemData(i))
            for i in range(self.filter_cat_combo.count())
        }
        for cat in known_cats:
            if cat not in existing_filter_cats:
                self.filter_cat_combo.addItem(cat, cat)
            if self.category_combo.findText(cat) < 0:
                self.category_combo.addItem(cat)

        specs = self.registry.list_templates(category=cat_filter)
        self.template_table.blockSignals(True)
        self.template_table.setRowCount(len(specs))
        target_row = -1

        for row, spec in enumerate(specs):
            id_item = QTableWidgetItem(spec.id)
            id_item.setData(Qt.ItemDataRole.UserRole, spec.id)
            name_label = f"[Mock] {spec.name}" if spec.is_mock else spec.name
            name_item = QTableWidgetItem(name_label)
            cat_item = QTableWidgetItem(spec.category)
            thr_item = QTableWidgetItem(f"{spec.threshold:.2f}")

            self.template_table.setItem(row, 0, id_item)
            self.template_table.setItem(row, 1, name_item)
            self.template_table.setItem(row, 2, cat_item)
            self.template_table.setItem(row, 3, thr_item)
            if select_id and spec.id == select_id:
                target_row = row

        self.template_table.blockSignals(False)
        if target_row >= 0:
            self.template_table.selectRow(target_row)

    def prepare_new_template(self) -> None:
        """Clear selection to start configuring a new template."""
        self.template_table.clearSelection()
        self._selected_template_id = None
        self.delete_btn.setEnabled(False)
        self.id_edit.clear()
        self.name_edit.clear()
        self.threshold_spin.setValue(self.config_manager.config.vision.default_threshold)
        self._set_roi_spins((0.0, 0.0, 1.0, 1.0))
        self.offset_x_spin.setValue(0)
        self.offset_y_spin.setValue(0)
        self.grayscale_chk.setChecked(False)
        self.mock_chk.setChecked(self.device_service.current_mode == "mock")
        if self.canvas.image_size is not None:
            self.ref_w_spin.setValue(self.canvas.image_size[0])
            self.ref_h_spin.setValue(self.canvas.image_size[1])
        self._sync_roi_spin_to_canvas()
        if self._cropped_patch is None:
            self._set_patch_thumbnail(None, "新建模式：请在左侧画面拖拽框选目标区域")
        self.editor_feedback_label.setText("已切换至新建模板模式")

    def _on_table_selection_changed(self) -> None:
        items = self.template_table.selectedItems()
        if not items:
            self._selected_template_id = None
            self.delete_btn.setEnabled(False)
            return

        tpl_id = str(self.template_table.item(items[0].row(), 0).data(Qt.ItemDataRole.UserRole))
        spec = self.registry.get(tpl_id)
        if spec is None:
            return

        self._selected_template_id = spec.id
        self._cropped_patch = None
        self.canvas.set_crop_rect(None)
        source = self.registry.get_source(spec.id)
        self.delete_btn.setEnabled(source == "user")

        self.id_edit.setText(spec.id)
        self.name_edit.setText(spec.name)
        self.category_combo.setCurrentText(spec.category)
        self.threshold_spin.setValue(spec.threshold)
        m_idx = self.method_combo.findData(spec.method)
        self.method_combo.setCurrentIndex(max(0, m_idx))
        self.grayscale_chk.setChecked(spec.grayscale)
        self.mock_chk.setChecked(spec.is_mock)
        self._set_roi_spins(spec.roi)
        self.offset_x_spin.setValue(spec.click_offset[0])
        self.offset_y_spin.setValue(spec.click_offset[1])
        self.ref_w_spin.setValue(spec.reference_resolution[0])
        self.ref_h_spin.setValue(spec.reference_resolution[1])
        self._sync_roi_spin_to_canvas()

        try:
            tpl_img = self.registry.load_template_image(spec.id)
            th, tw = tpl_img.shape[:2]
            src_txt = "用户自定义" if source == "user" else "内置只读"
            self._set_patch_thumbnail(
                tpl_img,
                f"已加载 [{spec.id}] ({src_txt})\n图像尺寸：{tw}×{th} px（重新框选可替换图像）",
            )
        except Exception as exc:
            self._set_patch_thumbnail(None, f"读取模板图像失败: {exc}")

    def _build_spec_from_form(self, fallback_id: str | None = None) -> TemplateSpec:
        tpl_id = self.id_edit.text().strip() or (fallback_id or "")
        name = self.name_edit.text().strip() or tpl_id
        category = self.category_combo.currentText().strip() or "common"

        existing = self.registry.get(tpl_id) if tpl_id else None
        if existing is not None and self._cropped_patch is None and existing.category == category:
            rel_image = existing.image
        else:
            rel_image = build_default_image_relpath(tpl_id or "temp", category)

        return TemplateSpec(
            id=tpl_id,
            name=name,
            category=category,
            image=rel_image,
            threshold=float(self.threshold_spin.value()),
            roi=self._current_roi_tuple(),
            click_offset=(self.offset_x_spin.value(), self.offset_y_spin.value()),
            reference_resolution=(self.ref_w_spin.value(), self.ref_h_spin.value()),
            method=str(self.method_combo.currentData()),  # type: ignore[arg-type]
            grayscale=self.grayscale_chk.isChecked(),
            is_mock=self.mock_chk.isChecked(),
        )

    def save_current_template(self) -> bool:
        """Validate form fields and persist the template (and cropped image if present)."""
        try:
            spec = self._build_spec_from_form()
        except Exception as exc:
            self.editor_feedback_label.setText(f"参数校验失败：{exc}")
            return False

        if self._cropped_patch is None and self.registry.get(spec.id) is None:
            self.editor_feedback_label.setText("请先在左侧画面按住鼠标左键拖拽框选模板区域")
            return False

        try:
            saved = self.registry.save_user_template(spec, image_bgr=self._cropped_patch)
            self.matcher.clear_cache()
            self._selected_template_id = saved.id
            self._cropped_patch = None
            self.refresh_template_table(select_id=saved.id)
            self.editor_feedback_label.setText(f"已保存模板：{saved.id} ({saved.image})")
            return True
        except Exception as exc:
            _logger.error("保存模板失败: %s", exc)
            self.editor_feedback_label.setText(f"保存失败：{exc}")
            return False

    def delete_template_by_id(self, template_id: str) -> bool:
        """Delete a user template programmatically and refresh the UI."""
        removed = self.registry.delete_user_template(template_id)
        if removed:
            self.matcher.clear_cache()
            if self._selected_template_id == template_id:
                self._selected_template_id = None
            self.refresh_template_table()
            self.prepare_new_template()
            self.editor_feedback_label.setText(f"已删除模板：{template_id}")
        return removed

    def _on_delete_clicked(self) -> None:
        if not self._selected_template_id:
            return
        tpl_id = self._selected_template_id
        reply = QMessageBox.question(
            self,
            "确认删除模板",
            f"确定删除用户模板 [{tpl_id}] 及其图片文件吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.delete_template_by_id(tpl_id)

    # ---- Match & Screen Detection Testing ----

    def run_single_match_test(self):
        """Match the active cropped patch or selected template against the canvas frame."""
        frame = self.canvas.frame
        if frame is None:
            self.match_result_label.setText("请先抓取设备画面或加载本地图片")
            return None

        try:
            spec = self._build_spec_from_form(fallback_id="preview.unsaved")
        except Exception as exc:
            self.match_result_label.setText(f"参数无效：{exc}")
            return None

        source: Path | np.ndarray | None = None
        if self._cropped_patch is not None:
            source = self._cropped_patch
        elif self.registry.get(spec.id) is not None:
            source = self.registry.resolve_image_path(spec.id)
        else:
            self.match_result_label.setText("请先框选裁剪区域或从模板库选择一个已有模板")
            return None

        result = self.matcher.match(frame, spec, template_source=source)
        if result.roi_rect is not None:
            self.canvas.set_roi_rect(result.roi_rect)

        overlays: list[MatchOverlayItem] = []
        if result.rect is not None:
            tag = "命中" if result.matched else "未达阈值"
            overlays.append(
                MatchOverlayItem(
                    label=f"{spec.id} [{tag} {result.confidence:.3f}]",
                    rect=result.rect,
                    matched=result.matched,
                    tap_point=result.tap_point,
                )
            )
        self.canvas.set_match_overlays(overlays)

        if not result.reliable_mapping:
            self.match_result_label.setText(
                f"拒绝点击（分辨率不兼容）：{result.mapping_warning}\n"
                f"参考最佳相似度：{result.confidence:.3f} · 耗时 {result.elapsed_ms:.1f} ms"
            )
        elif result.matched:
            self.match_result_label.setText(
                f"匹配成功 [{spec.id}]  置信度: {result.confidence:.3f} (阈值 {result.threshold:.2f})\n"
                f"匹配框: {result.rect}  推荐点击坐标: {result.tap_point}  耗时: {result.elapsed_ms:.1f} ms"
            )
        else:
            extra = f" ({result.mapping_warning})" if result.mapping_warning else ""
            self.match_result_label.setText(
                f"未匹配 [{spec.id}]  最高置信度: {result.confidence:.3f} < 阈值 {result.threshold:.2f}{extra}\n"
                f"最近候选框: {result.rect}  耗时: {result.elapsed_ms:.1f} ms"
            )
        return result

    def run_full_screen_test(self):
        """Evaluate ScreenDetector and all registered templates on the canvas frame."""
        frame = self.canvas.frame
        if frame is None:
            self.match_result_label.setText("请先抓取设备画面或加载本地图片")
            return None

        detector = create_game_screen_detector(self.registry, matcher=self.matcher)
        screen_res = detector.detect(frame)

        overlays: list[MatchOverlayItem] = []
        matched_ids: list[str] = []
        for spec in self.registry.list_templates():
            try:
                img_path = self.registry.resolve_image_path(spec.id)
                if not img_path.is_file():
                    continue
                res = self.matcher.match(frame, spec, template_source=img_path)
            except Exception:
                continue
            if res.matched and res.rect is not None:
                matched_ids.append(f"{spec.id}({res.confidence:.2f})")
                overlays.append(
                    MatchOverlayItem(
                        label=f"{spec.id} ({res.confidence:.2f})",
                        rect=res.rect,
                        matched=True,
                        tap_point=res.tap_point,
                    )
                )

        self.canvas.set_match_overlays(overlays)
        hits_summary = "、".join(matched_ids) if matched_ids else "无命中模板"
        warn_txt = f"\n警告：{screen_res.mapping_warning}" if screen_res.mapping_warning else ""
        self.match_result_label.setText(
            f"页面识别结果：{screen_res.screen_name} ({screen_res.screen_id}) · {screen_res.elapsed_ms:.1f} ms\n"
            f"已存模板命中（共 {len(matched_ids)} 个）：{hits_summary}{warn_txt}"
        )
        return screen_res

    # ---- Import / Export Bundles ----

    def _on_export_bundle(self) -> None:
        if not self.registry.list_templates():
            QMessageBox.information(self, "导出素材包", "当前尚无已保存的模板可导出。")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出素材配置包",
            "thunderchannel_templates.zip",
            "ZIP 素材包 (*.zip)",
        )
        if not file_path:
            return
        try:
            count = self.registry.export_bundle(Path(file_path), include_bundled=True)
            self.editor_feedback_label.setText(f"已导出 {count} 个模板至 {file_path}")
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", f"导出素材包失败：\n{exc}")

    def _on_import_bundle(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "导入素材配置包",
            "",
            "ZIP 素材包 (*.zip)",
        )
        if not file_path:
            return
        try:
            count = self.registry.import_bundle(Path(file_path), overwrite=True)
            self.matcher.clear_cache()
            self.refresh_template_table()
            self.editor_feedback_label.setText(f"成功导入 {count} 个模板")
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", f"导入素材包失败：\n{exc}")

    def _open_templates_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.registry.user_templates_dir)))
