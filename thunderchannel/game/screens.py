"""Game-specific screen identifiers and rule loader for Thunder Fighter."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from thunderchannel.core.paths import get_bundled_screens_config_path, get_user_data_dir
from thunderchannel.core.vision import (
    ScreenDetector,
    ScreenRule,
    TemplateMatcher,
    TemplateRegistry,
    load_screen_rules_yaml,
)


class ScreenId(StrEnum):
    """Canonical game screen identifiers defined in STARTUP.md Section 11."""

    HOME = "HOME"
    DUNGEON_SELECT = "DUNGEON_SELECT"
    DUNGEON_READY = "DUNGEON_READY"
    BATTLE_RUNNING = "BATTLE_RUNNING"
    REVIVE_PROMPT = "REVIVE_PROMPT"
    BATTLE_SUCCESS = "BATTLE_SUCCESS"
    BATTLE_FAILED = "BATTLE_FAILED"
    BATTLE_SETTLEMENT = "BATTLE_SETTLEMENT"
    STAMINA_INSUFFICIENT = "STAMINA_INSUFFICIENT"
    REWARD_PAGE = "REWARD_PAGE"
    AD_PLAYING = "AD_PLAYING"
    AD_FINISHED = "AD_FINISHED"
    NETWORK_ERROR = "NETWORK_ERROR"
    CONFIRM_DIALOG = "CONFIRM_DIALOG"
    UNKNOWN = "UNKNOWN"


SCREEN_LABELS: dict[str, str] = {
    ScreenId.HOME: "游戏主界面",
    ScreenId.DUNGEON_SELECT: "副本选择界面",
    ScreenId.DUNGEON_READY: "副本准备界面",
    ScreenId.BATTLE_RUNNING: "战斗进行中",
    ScreenId.REVIVE_PROMPT: "阵亡复活弹窗",
    ScreenId.BATTLE_SUCCESS: "战斗胜利",
    ScreenId.BATTLE_FAILED: "战斗失败",
    ScreenId.BATTLE_SETTLEMENT: "战斗结算界面",
    ScreenId.STAMINA_INSUFFICIENT: "体力不足弹窗",
    ScreenId.REWARD_PAGE: "奖励页面",
    ScreenId.AD_PLAYING: "广告播放界面",
    ScreenId.AD_FINISHED: "广告结束界面",
    ScreenId.NETWORK_ERROR: "网络异常弹窗",
    ScreenId.CONFIRM_DIALOG: "确认弹窗",
    ScreenId.UNKNOWN: "未知界面",
}


def create_game_screen_detector(
    registry: TemplateRegistry,
    matcher: TemplateMatcher | None = None,
    bundled_screens_path: Path | None = None,
    user_screens_path: Path | None = None,
) -> ScreenDetector:
    """Build a ``ScreenDetector`` loaded with bundled + user game screen rules."""
    b_path = (
        Path(bundled_screens_path)
        if bundled_screens_path is not None
        else get_bundled_screens_config_path()
    )
    u_path = (
        Path(user_screens_path)
        if user_screens_path is not None
        else (get_user_data_dir() / "screens.yaml")
    )

    names = dict(SCREEN_LABELS)
    b_names, b_rules = load_screen_rules_yaml(b_path)
    u_names, u_rules = load_screen_rules_yaml(u_path)
    names.update(b_names)
    names.update(u_names)

    # User rules override bundled rules with the same screen_id
    merged_by_id: dict[str, ScreenRule] = {r.screen_id: r for r in b_rules}
    for u_rule in u_rules:
        merged_by_id[u_rule.screen_id] = u_rule

    return ScreenDetector(
        registry=registry,
        matcher=matcher,
        rules=list(merged_by_id.values()),
        screen_names=names,
        unknown_screen_id=ScreenId.UNKNOWN,
        unknown_screen_name=SCREEN_LABELS[ScreenId.UNKNOWN],
    )
