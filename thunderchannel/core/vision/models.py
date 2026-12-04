"""Data models for template specifications, match results, and screen detection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MatchMethod = Literal["TM_CCOEFF_NORMED", "TM_CCORR_NORMED", "TM_SQDIFF_NORMED"]

_TEMPLATE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_CATEGORY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class TemplateSpec(BaseModel):
    """Configuration metadata for a single visual template."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    id: str
    name: str
    category: str = "common"
    image: str
    threshold: float = Field(default=0.85, gt=0.0, le=1.0)
    roi: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    click_offset: tuple[int, int] = (0, 0)
    reference_resolution: tuple[int, int] = (720, 1280)
    method: MatchMethod = "TM_CCOEFF_NORMED"
    grayscale: bool = False
    is_mock: bool = False
    description: str = ""

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not _TEMPLATE_ID_RE.match(cleaned):
            raise ValueError(
                "模板 ID 仅允许字母、数字、下划线、点号与连字符，且须以字母或数字开头"
            )
        return cleaned

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("模板名称不能为空")
        return cleaned

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str) -> str:
        cleaned = value.strip() or "common"
        if not _CATEGORY_RE.match(cleaned):
            raise ValueError("模板分类仅允许字母、数字、下划线与连字符")
        return cleaned

    @field_validator("image")
    @classmethod
    def _validate_image(cls, value: str) -> str:
        cleaned = value.strip().replace("\\", "/")
        if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
            raise ValueError("模板图片路径必须为相对安全路径")
        return cleaned

    @field_validator("roi")
    @classmethod
    def _validate_roi(
        cls, value: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        left, top, right, bottom = (float(v) for v in value)
        if not (0.0 <= left < right <= 1.0 and 0.0 <= top < bottom <= 1.0):
            raise ValueError(
                f"ROI 必须满足 0 <= left < right <= 1 且 0 <= top < bottom <= 1，当前为 {value}"
            )
        return (round(left, 4), round(top, 4), round(right, 4), round(bottom, 4))

    @field_validator("click_offset")
    @classmethod
    def _validate_offset(cls, value: tuple[int, int]) -> tuple[int, int]:
        return (int(value[0]), int(value[1]))

    @field_validator("reference_resolution")
    @classmethod
    def _validate_resolution(cls, value: tuple[int, int]) -> tuple[int, int]:
        width, height = int(value[0]), int(value[1])
        if width <= 0 or height <= 0:
            raise ValueError("reference_resolution 宽高必须为正整数")
        return (width, height)


@dataclass(frozen=True)
class MatchResult:
    """Result of matching a single TemplateSpec against a screenshot frame."""

    matched: bool
    template_id: str
    confidence: float
    threshold: float
    rect: tuple[int, int, int, int] | None = None
    center: tuple[int, int] | None = None
    tap_point: tuple[int, int] | None = None
    roi_rect: tuple[int, int, int, int] | None = None
    reliable_mapping: bool = True
    mapping_warning: str = ""
    elapsed_ms: float = 0.0


class ScreenRule(BaseModel):
    """Priority-ordered rule combining template presence/absence conditions for a screen."""

    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    screen_id: str
    name: str = ""
    priority: int = 0
    all_of: list[str] = Field(default_factory=list)
    any_of: list[str] = Field(default_factory=list)
    none_of: list[str] = Field(default_factory=list)
    enabled: bool = True

    @field_validator("screen_id")
    @classmethod
    def _validate_screen_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("screen_id 不能为空")
        return cleaned

    @model_validator(mode="after")
    def _validate_conditions(self) -> ScreenRule:
        if not self.all_of and not self.any_of:
            raise ValueError(f"页面规则 {self.screen_id} 至少需要配置 all_of 或 any_of 模板条件")
        return self


@dataclass(frozen=True)
class ScreenDetectionResult:
    """Detected game screen state with matched template evidence."""

    screen_id: str
    screen_name: str
    confidence: float = 0.0
    matched_templates: tuple[str, ...] = ()
    matches: dict[str, MatchResult] = field(default_factory=dict)
    reliable_mapping: bool = True
    mapping_warning: str = ""
    elapsed_ms: float = 0.0
