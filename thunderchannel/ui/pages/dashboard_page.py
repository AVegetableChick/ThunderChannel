"""Runtime overview dashboard displaying live device, screen, and battle statistics."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from thunderchannel.core.engine import TASK_STATUS_LABELS, TaskStatus
from thunderchannel.core.paths import get_error_captures_dir
from thunderchannel.services.device_service import DeviceService
from thunderchannel.services.task_service import TaskService


def format_duration_hms(seconds: float) -> str:
    """Format elapsed seconds as ``HH:MM:SS``."""
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


class DashboardPage(QWidget):
    """Live overview of emulator status, screen identification, and farming metrics."""

    def __init__(
        self,
        device_service: DeviceService,
        task_service: TaskService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.device_service = device_service
        self.task_service = task_service
        self._last_error_dir: str = ""
        self._build_ui()
        self._bind_signals()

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

        # Card 1: Current Runtime Status
        status_card = QFrame()
        status_card.setObjectName("cardPanel")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(16, 14, 16, 14)
        status_layout.setSpacing(10)

        status_title = QLabel("实时运行状态")
        status_title.setObjectName("sectionTitle")
        status_layout.addWidget(status_title)

        g1 = QGridLayout()
        g1.setHorizontalSpacing(20)
        g1.setVerticalSpacing(8)

        self.device_val = QLabel("未连接")
        self.task_val = QLabel("无")
        self.state_val = QLabel("待机 (IDLE)")
        self.screen_val = QLabel("未知")
        self.runtime_val = QLabel("00:00:00")
        self.strategy_val = QLabel("-")

        g1.addWidget(QLabel("当前连接设备："), 0, 0)
        g1.addWidget(self.device_val, 0, 1)
        g1.addWidget(QLabel("当前执行任务："), 0, 2)
        g1.addWidget(self.task_val, 0, 3)

        g1.addWidget(QLabel("当前任务状态："), 1, 0)
        g1.addWidget(self.state_val, 1, 1)
        g1.addWidget(QLabel("当前游戏界面："), 1, 2)
        g1.addWidget(self.screen_val, 1, 3)

        g1.addWidget(QLabel("累计运行时间："), 2, 0)
        g1.addWidget(self.runtime_val, 2, 1)
        g1.addWidget(QLabel("当前战斗策略："), 2, 2)
        g1.addWidget(self.strategy_val, 2, 3)

        g1.setColumnStretch(1, 1)
        g1.setColumnStretch(3, 1)
        status_layout.addLayout(g1)
        layout.addWidget(status_card)

        # Card 2: Battle & Resource Statistics
        stats_card = QFrame()
        stats_card.setObjectName("cardPanel")
        stats_layout = QVBoxLayout(stats_card)
        stats_layout.setContentsMargins(16, 14, 16, 14)
        stats_layout.setSpacing(10)

        stats_title = QLabel("挂机统计数据")
        stats_title.setObjectName("sectionTitle")
        stats_layout.addWidget(stats_title)

        g2 = QGridLayout()
        g2.setHorizontalSpacing(20)
        g2.setVerticalSpacing(8)

        self.runs_val = QLabel("0 次")
        self.wins_val = QLabel("0 次")
        self.losses_val = QLabel("0 次（连败 0）")
        self.winrate_val = QLabel("未知（尚无完成场次）")
        self.avg_time_val = QLabel("未知")
        self.consumed_stamina_val = QLabel("未知（未启用 OCR）")
        self.remaining_stamina_val = QLabel("未知（未启用 OCR）")
        self.rewards_done_val = QLabel("0 个（Milestone 4 接入）")

        g2.addWidget(QLabel("已完成副本次数："), 0, 0)
        g2.addWidget(self.runs_val, 0, 1)
        g2.addWidget(QLabel("战斗成功次数："), 0, 2)
        g2.addWidget(self.wins_val, 0, 3)

        g2.addWidget(QLabel("战斗失败次数："), 1, 0)
        g2.addWidget(self.losses_val, 1, 1)
        g2.addWidget(QLabel("战斗成功率："), 1, 2)
        g2.addWidget(self.winrate_val, 1, 3)

        g2.addWidget(QLabel("平均单局耗时："), 2, 0)
        g2.addWidget(self.avg_time_val, 2, 1)
        g2.addWidget(QLabel("已完成奖励任务："), 2, 2)
        g2.addWidget(self.rewards_done_val, 2, 3)

        g2.addWidget(QLabel("已消耗体力："), 3, 0)
        g2.addWidget(self.consumed_stamina_val, 3, 1)
        g2.addWidget(QLabel("当前剩余体力："), 3, 2)
        g2.addWidget(self.remaining_stamina_val, 3, 3)

        g2.setColumnStretch(1, 1)
        g2.setColumnStretch(3, 1)
        stats_layout.addLayout(g2)
        layout.addWidget(stats_card)

        # Card 3: Recent Stop Reason / Error Capture Diagnostics
        diag_card = QFrame()
        diag_card.setObjectName("cardPanel")
        diag_layout = QVBoxLayout(diag_card)
        diag_layout.setContentsMargins(16, 14, 16, 14)
        diag_layout.setSpacing(8)

        diag_title = QLabel("最近状态与异常诊断")
        diag_title.setObjectName("sectionTitle")
        diag_layout.addWidget(diag_title)

        self.reason_label = QLabel("最近事件：尚未执行挂机任务")
        self.reason_label.setWordWrap(True)
        diag_layout.addWidget(self.reason_label)

        btn_row = QHBoxLayout()
        self.open_err_dir_btn = QPushButton("打开异常诊断截图目录")
        self.open_err_dir_btn.clicked.connect(self._open_error_captures_dir)
        btn_row.addWidget(self.open_err_dir_btn)
        btn_row.addStretch()
        diag_layout.addLayout(btn_row)

        note = QLabel(
            "安全提示：默认严禁自动消耗钻石购买体力或自动复活；"
            "遇到未知界面超过安全时限时将自动留存现场截图并停机。"
        )
        note.setObjectName("mutedText")
        note.setWordWrap(True)
        diag_layout.addWidget(note)
        layout.addWidget(diag_card)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _bind_signals(self) -> None:
        self.device_service.connection_changed.connect(self._on_connection_changed)
        self.task_service.status_changed.connect(self._on_status_changed)
        self.task_service.screen_changed.connect(self._on_screen_changed)
        self.task_service.stats_updated.connect(self._on_stats_updated)
        self.task_service.task_finished.connect(self._on_task_finished)

    def _on_connection_changed(
        self,
        connected: bool,
        serial: str,
        resolution: object,
        mode: str,
    ) -> None:
        if not connected:
            self.device_val.setText("未连接")
            return
        res_txt = (
            f" ({resolution[0]}×{resolution[1]})"
            if isinstance(resolution, tuple) and len(resolution) == 2
            else ""
        )
        prefix = "Mock" if mode == "mock" else "ADB"
        self.device_val.setText(f"{prefix}: {serial}{res_txt}")

    def _on_status_changed(self, status_str: str) -> None:
        zh = TASK_STATUS_LABELS.get(status_str, status_str)
        self.state_val.setText(f"{zh} ({status_str})")
        if self.task_service.is_running_or_active:
            self.task_val.setText(self.task_service.active_task_name)

    def _on_screen_changed(
        self,
        screen_id: str,
        screen_name: str,
        confidence: float,
    ) -> None:
        if screen_id == "UNKNOWN":
            self.screen_val.setText("未知界面 (UNKNOWN)")
        else:
            self.screen_val.setText(f"{screen_name} ({screen_id} · {confidence:.2f})")

    def _on_stats_updated(self, snap: dict[str, Any]) -> None:
        target = snap.get("target_stage", "")
        if target:
            self.task_val.setText(f"指定副本持续挂机 [{target}]")
        strategy = snap.get("strategy_label", "")
        if strategy:
            self.strategy_val.setText(str(strategy))

        elapsed = float(snap.get("elapsed_seconds", 0.0))
        self.runtime_val.setText(format_duration_hms(elapsed))

        runs = int(snap.get("total_runs", 0))
        wins = int(snap.get("victories", 0))
        losses = int(snap.get("defeats", 0))
        consec = int(snap.get("consecutive_failures", 0))
        win_rate = snap.get("win_rate")
        avg_sec = float(snap.get("avg_battle_seconds", 0.0))

        self.runs_val.setText(f"{runs} 次")
        self.wins_val.setText(f"{wins} 次")
        self.losses_val.setText(f"{losses} 次（连败 {consec}）")
        if win_rate is not None and runs > 0:
            self.winrate_val.setText(f"{win_rate:.1f}%")
            self.avg_time_val.setText(f"{avg_sec:.1f} 秒")
        else:
            self.winrate_val.setText("未知（尚无完成场次）")
            self.avg_time_val.setText("未知")

        reason = str(snap.get("stop_reason") or "").strip()
        if reason:
            self.reason_label.setText(f"最近状态：{reason}")

    def _on_task_finished(
        self,
        status_str: str,
        stop_reason: str,
        error_capture_dir: str,
    ) -> None:
        zh = TASK_STATUS_LABELS.get(status_str, status_str)
        extra = f"\n异常现场已保存至：{error_capture_dir}" if error_capture_dir else ""
        self._last_error_dir = error_capture_dir
        self.reason_label.setText(f"结束状态 [{zh}]：{stop_reason}{extra}")
        if status_str == TaskStatus.IDLE:
            self.task_val.setText("无")

    def _open_error_captures_dir(self) -> None:
        target = get_error_captures_dir()
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
