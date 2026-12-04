"""Dungeon / stage continuous farming configuration page."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.logger import get_logger
from thunderchannel.core.vision import TemplateRegistry

_logger = get_logger("ui.dungeon_page")


class DungeonPage(QWidget):
    """Configuration panel for target stage, scrolling search, stop limits, and strategy."""

    start_requested = Signal()

    def __init__(
        self,
        config_manager: ConfigManager,
        registry: TemplateRegistry,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self.registry = registry
        self._loading = False
        self._build_ui()
        self.refresh_template_choices()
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

        # Card 1: Stage Selection & Constellation Scrolling Search
        stage_card = QFrame()
        stage_card.setObjectName("cardPanel")
        stage_layout = QVBoxLayout(stage_card)
        stage_layout.setContentsMargins(16, 14, 16, 14)
        stage_layout.setSpacing(10)

        stage_title = QLabel("关卡定位与星图寻关设置")
        stage_title.setObjectName("sectionTitle")
        stage_layout.addWidget(stage_title)

        form1 = QFormLayout()
        form1.setSpacing(10)

        self.entry_mode_combo = QComboBox()
        self.entry_mode_combo.addItem("在选关星图 / 准备弹窗接管 (推荐)", "manual")
        self.entry_mode_combo.addItem("支持从游戏主界面自动点进闯关模式", "auto")
        form1.addRow("副本进入方式：", self.entry_mode_combo)

        stage_row = QHBoxLayout()
        self.target_stage_combo = QComboBox()
        self.target_stage_combo.setEditable(True)
        self.target_stage_combo.setMinimumWidth(240)
        stage_row.addWidget(self.target_stage_combo, 1)

        self.refresh_tpls_btn = QPushButton("刷新模板")
        self.refresh_tpls_btn.clicked.connect(self.refresh_template_choices)
        stage_row.addWidget(self.refresh_tpls_btn)
        form1.addRow("目标关卡模板：", stage_row)

        self.select_anchor_combo = QComboBox()
        self.select_anchor_combo.setEditable(True)
        form1.addRow("选关星图校验模板：", self.select_anchor_combo)

        scroll_row = QHBoxLayout()
        self.scroll_dir_combo = QComboBox()
        self.scroll_dir_combo.addItem("优先向下找旧关（手指上滑，推荐）", "down_first")
        self.scroll_dir_combo.addItem("优先向上找新关（手指下滑）", "up_first")
        scroll_row.addWidget(self.scroll_dir_combo, 1)

        scroll_row.addWidget(QLabel("单向最大步数:"))
        self.max_scroll_spin = QSpinBox()
        self.max_scroll_spin.setRange(0, 60)
        self.max_scroll_spin.setValue(15)
        scroll_row.addWidget(self.max_scroll_spin)
        form1.addRow("星图滑动寻关：", scroll_row)

        stage_layout.addLayout(form1)
        layout.addWidget(stage_card)

        # Card 2: Run Mode & Stop Conditions
        stop_card = QFrame()
        stop_card.setObjectName("cardPanel")
        stop_layout = QVBoxLayout(stop_card)
        stop_layout.setContentsMargins(16, 14, 16, 14)
        stop_layout.setSpacing(10)

        stop_title = QLabel("运行模式与停止条件")
        stop_title.setObjectName("sectionTitle")
        stop_layout.addWidget(stop_title)

        form2 = QFormLayout()
        form2.setSpacing(10)

        self.run_mode_combo = QComboBox()
        self.run_mode_combo.addItem("刷至体力不足自动停止", "until_stamina_empty")
        self.run_mode_combo.addItem("达到指定挑战次数后停止", "fixed_runs")
        self.run_mode_combo.currentIndexChanged.connect(self._on_run_mode_changed)
        form2.addRow("运行模式：", self.run_mode_combo)

        runs_row = QHBoxLayout()
        self.limit_runs_chk = QCheckBox("启用次数上限：")
        self.max_runs_spin = QSpinBox()
        self.max_runs_spin.setRange(1, 9999)
        self.max_runs_spin.setValue(10)
        self.max_runs_spin.setSuffix(" 次")
        self.limit_runs_chk.toggled.connect(self.max_runs_spin.setEnabled)
        runs_row.addWidget(self.limit_runs_chk)
        runs_row.addWidget(self.max_runs_spin)
        runs_row.addStretch()
        form2.addRow("最大挑战次数：", runs_row)

        time_row = QHBoxLayout()
        self.limit_time_chk = QCheckBox("启用时长上限：")
        self.max_minutes_spin = QSpinBox()
        self.max_minutes_spin.setRange(1, 1440)
        self.max_minutes_spin.setValue(60)
        self.max_minutes_spin.setSuffix(" 分钟")
        self.limit_time_chk.toggled.connect(self.max_minutes_spin.setEnabled)
        time_row.addWidget(self.limit_time_chk)
        time_row.addWidget(self.max_minutes_spin)
        time_row.addStretch()
        form2.addRow("最长运行时间：", time_row)

        limits_row = QHBoxLayout()
        self.max_fail_spin = QSpinBox()
        self.max_fail_spin.setRange(1, 50)
        self.max_fail_spin.setValue(3)
        self.max_fail_spin.setSuffix(" 次")
        limits_row.addWidget(self.max_fail_spin)

        limits_row.addSpacing(14)
        limits_row.addWidget(QLabel("单局战斗超时:"))
        self.battle_timeout_spin = QSpinBox()
        self.battle_timeout_spin.setRange(10, 3600)
        self.battle_timeout_spin.setValue(300)
        self.battle_timeout_spin.setSuffix(" 秒")
        limits_row.addWidget(self.battle_timeout_spin)

        limits_row.addSpacing(14)
        limits_row.addWidget(QLabel("未知画面保护:"))
        self.unknown_timeout_spin = QSpinBox()
        self.unknown_timeout_spin.setRange(5, 300)
        self.unknown_timeout_spin.setValue(25)
        self.unknown_timeout_spin.setSuffix(" 秒")
        limits_row.addWidget(self.unknown_timeout_spin)
        limits_row.addStretch()
        form2.addRow("连续失败上限：", limits_row)

        stop_layout.addLayout(form2)
        layout.addWidget(stop_card)

        # Card 3: Battle Strategy & Safety Controls
        strat_card = QFrame()
        strat_card.setObjectName("cardPanel")
        strat_layout = QVBoxLayout(strat_card)
        strat_layout.setContentsMargins(16, 14, 16, 14)
        strat_layout.setSpacing(10)

        strat_title = QLabel("战斗策略与安全开关")
        strat_title.setObjectName("sectionTitle")
        strat_layout.addWidget(strat_title)

        form3 = QFormLayout()
        form3.setSpacing(10)

        self.strategy_combo = QComboBox()
        self.strategy_combo.addItem("原地挂机 (Idle — 战力碾压推荐)", "idle")
        self.strategy_combo.addItem("左右往复移动 (Patrol — 规律巡航)", "patrol")
        self.strategy_combo.addItem("自定义预留策略 (Custom)", "custom")
        self.strategy_combo.currentIndexChanged.connect(self._on_strategy_changed)
        form3.addRow("战斗策略：", self.strategy_combo)

        patrol_row = QHBoxLayout()
        patrol_row.addWidget(QLabel("间隔:"))
        self.patrol_interval_spin = QDoubleSpinBox()
        self.patrol_interval_spin.setRange(0.3, 15.0)
        self.patrol_interval_spin.setSingleStep(0.2)
        self.patrol_interval_spin.setValue(1.5)
        self.patrol_interval_spin.setSuffix(" 秒")
        patrol_row.addWidget(self.patrol_interval_spin)

        patrol_row.addSpacing(8)
        patrol_row.addWidget(QLabel("左边界:"))
        self.patrol_left_spin = QDoubleSpinBox()
        self.patrol_left_spin.setRange(0.05, 0.85)
        self.patrol_left_spin.setSingleStep(0.05)
        self.patrol_left_spin.setValue(0.22)
        patrol_row.addWidget(self.patrol_left_spin)

        patrol_row.addWidget(QLabel("右边界:"))
        self.patrol_right_spin = QDoubleSpinBox()
        self.patrol_right_spin.setRange(0.15, 0.95)
        self.patrol_right_spin.setSingleStep(0.05)
        self.patrol_right_spin.setValue(0.78)
        patrol_row.addWidget(self.patrol_right_spin)
        patrol_row.addStretch()
        form3.addRow("巡航移动参数：", patrol_row)

        self.dry_run_chk = QCheckBox("启用 Dry Run 空跑演练（只截图识别并输出拟点击日志，不真实触控模拟器）")
        form3.addRow("调试演练：", self.dry_run_chk)

        self.auto_buy_stamina_chk = QCheckBox("自动购买体力（当前阶段安全锁定关闭，弹出体力购买窗立即停机）")
        self.auto_buy_stamina_chk.setChecked(False)
        self.auto_buy_stamina_chk.setEnabled(False)
        form3.addRow("付费保护 1：", self.auto_buy_stamina_chk)

        self.auto_revive_chk = QCheckBox("自动消耗钻石复活（当前阶段安全锁定关闭，阵亡自动点击右上角关闭）")
        self.auto_revive_chk.setChecked(False)
        self.auto_revive_chk.setEnabled(False)
        form3.addRow("付费保护 2：", self.auto_revive_chk)

        strat_layout.addLayout(form3)

        action_row = QHBoxLayout()
        self.save_cfg_btn = QPushButton("保存挂机配置")
        self.save_cfg_btn.clicked.connect(self.save_to_config)
        action_row.addWidget(self.save_cfg_btn)

        self.save_and_start_btn = QPushButton("保存并开始挂机")
        self.save_and_start_btn.setObjectName("primaryButton")
        self.save_and_start_btn.clicked.connect(self._on_save_and_start)
        action_row.addWidget(self.save_and_start_btn)
        action_row.addStretch()
        strat_layout.addLayout(action_row)

        self.feedback_label = QLabel("")
        self.feedback_label.setObjectName("mutedText")
        strat_layout.addWidget(self.feedback_label)
        layout.addWidget(strat_card)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def refresh_template_choices(self) -> None:
        """Populate stage and anchor dropdowns from ``TemplateRegistry``."""
        cur_stage = self._extract_template_id(self.target_stage_combo.currentText()) or (
            self.config_manager.config.dungeon.target_stage_template
        )
        cur_anchor = self._extract_template_id(self.select_anchor_combo.currentText()) or (
            self.config_manager.config.dungeon.select_anchor_template
        )

        self.registry.reload()
        specs = self.registry.list_templates()

        # Prioritize dungeon.stage_* in target_stage_combo
        stage_specs = sorted(
            specs,
            key=lambda s: (
                0 if s.id.startswith("dungeon.stage") else (1 if s.category == "dungeon" else 2),
                s.id,
            ),
        )

        self.target_stage_combo.blockSignals(True)
        self.target_stage_combo.clear()
        for s in stage_specs:
            self.target_stage_combo.addItem(f"{s.id} ({s.name})", s.id)
        self._select_or_set_combo_id(self.target_stage_combo, cur_stage)
        self.target_stage_combo.blockSignals(False)

        self.select_anchor_combo.blockSignals(True)
        self.select_anchor_combo.clear()
        for s in specs:
            self.select_anchor_combo.addItem(f"{s.id} ({s.name})", s.id)
        self._select_or_set_combo_id(self.select_anchor_combo, cur_anchor)
        self.select_anchor_combo.blockSignals(False)

    @staticmethod
    def _extract_template_id(raw_text: str) -> str:
        # Handle "dungeon.stage_53 (第53关)" or bare "dungeon.stage_53"
        cleaned = raw_text.strip()
        if " (" in cleaned:
            cleaned = cleaned.split(" (", 1)[0].strip()
        return cleaned

    @staticmethod
    def _select_or_set_combo_id(combo: QComboBox, tpl_id: str) -> None:
        if not tpl_id:
            return
        idx = combo.findData(tpl_id)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        else:
            combo.setCurrentText(tpl_id)

    def _on_run_mode_changed(self) -> None:
        is_fixed = self.run_mode_combo.currentData() == "fixed_runs"
        if is_fixed:
            self.limit_runs_chk.setChecked(True)
            self.limit_runs_chk.setEnabled(False)
            self.max_runs_spin.setEnabled(True)
        else:
            self.limit_runs_chk.setEnabled(True)
            self.max_runs_spin.setEnabled(self.limit_runs_chk.isChecked())

    def _on_strategy_changed(self) -> None:
        is_patrol = self.strategy_combo.currentData() == "patrol"
        for w in (self.patrol_interval_spin, self.patrol_left_spin, self.patrol_right_spin):
            w.setEnabled(is_patrol)

    def load_from_config(self) -> None:
        """Load DungeonSettings into UI widgets."""
        self._loading = True
        try:
            d = self.config_manager.config.dungeon
            e_idx = self.entry_mode_combo.findData(d.entry_mode)
            self.entry_mode_combo.setCurrentIndex(max(0, e_idx))

            self._select_or_set_combo_id(self.target_stage_combo, d.target_stage_template)
            self._select_or_set_combo_id(self.select_anchor_combo, d.select_anchor_template)

            s_idx = self.scroll_dir_combo.findData(d.scroll_direction)
            self.scroll_dir_combo.setCurrentIndex(max(0, s_idx))
            self.max_scroll_spin.setValue(d.max_scroll_steps)

            m_idx = self.run_mode_combo.findData(d.mode)
            self.run_mode_combo.setCurrentIndex(max(0, m_idx))

            if d.max_runs is not None:
                self.limit_runs_chk.setChecked(True)
                self.max_runs_spin.setValue(d.max_runs)
            else:
                self.limit_runs_chk.setChecked(d.mode == "fixed_runs")
            self._on_run_mode_changed()

            if d.max_runtime is not None:
                self.limit_time_chk.setChecked(True)
                self.max_minutes_spin.setValue(max(1, d.max_runtime // 60))
            else:
                self.limit_time_chk.setChecked(False)
                self.max_minutes_spin.setEnabled(False)

            self.max_fail_spin.setValue(d.max_consecutive_failures)
            self.battle_timeout_spin.setValue(d.battle_timeout)
            self.unknown_timeout_spin.setValue(d.unknown_screen_timeout)

            st_idx = self.strategy_combo.findData(d.strategy)
            self.strategy_combo.setCurrentIndex(max(0, st_idx))
            self.patrol_interval_spin.setValue(d.patrol_interval)
            self.patrol_left_spin.setValue(d.patrol_range[0])
            self.patrol_right_spin.setValue(d.patrol_range[1])
            self._on_strategy_changed()

            self.dry_run_chk.setChecked(d.dry_run)
        finally:
            self._loading = False

    def save_to_config(self) -> bool:
        """Validate and persist form parameters into ``config_manager``."""
        if self._loading:
            return False
        cfg = self.config_manager.config
        d = cfg.dungeon

        left = float(self.patrol_left_spin.value())
        right = float(self.patrol_right_spin.value())
        if left >= right:
            self.feedback_label.setText("参数错误：巡航左边界必须小于右边界")
            return False

        target_tpl = self._extract_template_id(self.target_stage_combo.currentText())
        if not target_tpl:
            self.feedback_label.setText("参数错误：目标关卡模板不能为空")
            return False

        anchor_tpl = (
            self._extract_template_id(self.select_anchor_combo.currentText())
            or "dungeon.select_anchor"
        )

        d.entry_mode = str(self.entry_mode_combo.currentData())  # type: ignore[assignment]
        d.target_stage_template = target_tpl
        d.select_anchor_template = anchor_tpl
        d.scroll_direction = str(self.scroll_dir_combo.currentData())  # type: ignore[assignment]
        d.max_scroll_steps = self.max_scroll_spin.value()

        mode = str(self.run_mode_combo.currentData())
        d.mode = mode  # type: ignore[assignment]
        if mode == "fixed_runs" or self.limit_runs_chk.isChecked():
            d.max_runs = self.max_runs_spin.value()
        else:
            d.max_runs = None

        if self.limit_time_chk.isChecked():
            d.max_runtime = self.max_minutes_spin.value() * 60
        else:
            d.max_runtime = None

        d.max_consecutive_failures = self.max_fail_spin.value()
        d.battle_timeout = self.battle_timeout_spin.value()
        d.unknown_screen_timeout = self.unknown_timeout_spin.value()

        d.strategy = str(self.strategy_combo.currentData())  # type: ignore[assignment]
        d.patrol_interval = float(self.patrol_interval_spin.value())
        d.patrol_range = (left, right)
        d.dry_run = self.dry_run_chk.isChecked()
        d.auto_buy_stamina = False
        d.auto_revive = False

        self.config_manager.save()
        self.feedback_label.setText(f"挂机配置已保存（目标关卡：{target_tpl}）")
        _logger.info(
            "副本挂机配置已保存: stage=%s, mode=%s, strategy=%s, dry_run=%s",
            target_tpl,
            d.mode,
            d.strategy,
            d.dry_run,
        )
        return True

    def _on_save_and_start(self) -> None:
        if self.save_to_config():
            self.start_requested.emit()
