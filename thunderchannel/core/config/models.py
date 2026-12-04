"""Pydantic configuration schema for ThunderChannel."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _BaseSection(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)


class AppSettings(_BaseSection):
    theme: Literal["dark", "light"] = "dark"
    language: str = "zh_CN"
    window_width: int = Field(default=1180, ge=640, le=7680)
    window_height: int = Field(default=760, ge=480, le=4320)


class DeviceSettings(_BaseSection):
    adb_path: str = "adb"
    serial: str | None = None
    manual_endpoint: str = ""
    screenshot_interval: float = Field(default=1.0, gt=0.05, le=60.0)
    reference_resolution: tuple[int, int] = (720, 1280)

    @field_validator("reference_resolution")
    @classmethod
    def _validate_resolution(cls, value: tuple[int, int]) -> tuple[int, int]:
        width, height = value
        if width <= 0 or height <= 0:
            raise ValueError("reference_resolution dimensions must be positive")
        return (int(width), int(height))


class VisionSettings(_BaseSection):
    default_threshold: float = Field(default=0.85, gt=0.0, le=1.0)
    ocr_enabled: bool = False


class DungeonSettings(_BaseSection):
    enabled: bool = True
    mode: Literal["until_stamina_empty", "fixed_runs"] = "until_stamina_empty"
    entry_mode: Literal["manual", "auto"] = "manual"
    target_stage_template: str = "dungeon.stage_53"
    select_anchor_template: str = "dungeon.select_anchor"
    scroll_direction: Literal["down_first", "up_first"] = "down_first"
    max_scroll_steps: int = Field(default=15, ge=0, le=60)
    strategy: Literal["idle", "patrol", "custom"] = "idle"
    patrol_interval: float = Field(default=1.5, ge=0.3, le=15.0)
    patrol_swipe_duration_ms: int = Field(default=350, ge=80, le=2000)
    patrol_range: tuple[float, float] = (0.22, 0.78)
    max_runs: int | None = Field(default=None, ge=1)
    max_runtime: int | None = Field(default=None, ge=1)
    max_consecutive_failures: int = Field(default=3, ge=1, le=50)
    battle_timeout: int = Field(default=300, ge=10, le=3600)
    unknown_screen_timeout: int = Field(default=25, ge=5, le=300)
    dry_run: bool = False
    auto_buy_stamina: bool = False
    auto_revive: bool = False

    @field_validator("patrol_range")
    @classmethod
    def _validate_patrol_range(cls, value: tuple[float, float]) -> tuple[float, float]:
        left, right = float(value[0]), float(value[1])
        if not (0.05 <= left < right <= 0.95):
            raise ValueError("patrol_range must satisfy 0.05 <= left < right <= 0.95")
        return (round(left, 3), round(right, 3))


class RewardsSettings(_BaseSection):
    enabled: bool = False
    requires_user_confirmation: bool = True


class LoggingSettings(_BaseSection):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    save_error_screenshot: bool = True
    max_log_bytes: int = Field(default=5 * 1024 * 1024, ge=65536)
    backup_count: int = Field(default=5, ge=1, le=50)


class AppConfig(_BaseSection):
    config_version: int = Field(default=1, ge=1)
    app: AppSettings = Field(default_factory=AppSettings)
    device: DeviceSettings = Field(default_factory=DeviceSettings)
    vision: VisionSettings = Field(default_factory=VisionSettings)
    dungeon: DungeonSettings = Field(default_factory=DungeonSettings)
    rewards: RewardsSettings = Field(default_factory=RewardsSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
