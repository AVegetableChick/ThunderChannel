"""Multi-resolution coordinate mapping, letterbox detection, and normalized ROI conversion."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


class UnreliableResolutionError(RuntimeError):
    """Raised when attempting to map click coordinates on an incompatible screen geometry."""


@dataclass(frozen=True)
class ResolutionMapping:
    """Mapping between a template's reference resolution and an actual screenshot frame."""

    actual_resolution: tuple[int, int]
    reference_resolution: tuple[int, int]
    viewport: tuple[int, int, int, int]
    scale_x: float
    scale_y: float
    orientation_matched: bool
    aspect_ratio_diff: float
    is_reliable: bool
    reason: str = ""

    def roi_to_pixels(self, roi: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        """Convert normalized ``[left, top, right, bottom]`` to pixel ``(x, y, w, h)``."""
        left, top, right, bottom = roi
        if not (0.0 <= left < right <= 1.0 and 0.0 <= top < bottom <= 1.0):
            raise ValueError(f"Invalid normalized ROI: {roi}")

        vp_x, vp_y, vp_w, vp_h = self.viewport
        act_w, act_h = self.actual_resolution

        x1 = max(0, min(act_w - 1, vp_x + int(round(left * vp_w))))
        y1 = max(0, min(act_h - 1, vp_y + int(round(top * vp_h))))
        x2 = max(x1 + 1, min(act_w, vp_x + int(round(right * vp_w))))
        y2 = max(y1 + 1, min(act_h, vp_y + int(round(bottom * vp_h))))
        return (x1, y1, x2 - x1, y2 - y1)

    def pixels_to_roi(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
    ) -> tuple[float, float, float, float]:
        """Convert pixel ``(x, y, width, height)`` inside viewport to normalized ROI."""
        vp_x, vp_y, vp_w, vp_h = self.viewport
        if vp_w <= 0 or vp_h <= 0 or width <= 0 or height <= 0:
            raise ValueError("Viewport and rectangle dimensions must be positive")

        left = max(0.0, min(1.0, (x - vp_x) / vp_w))
        top = max(0.0, min(1.0, (y - vp_y) / vp_h))
        right = max(0.0, min(1.0, (x + width - vp_x) / vp_w))
        bottom = max(0.0, min(1.0, (y + height - vp_y) / vp_h))

        if right <= left:
            right = min(1.0, left + 0.01)
            left = max(0.0, right - 0.01)
        if bottom <= top:
            bottom = min(1.0, top + 0.01)
            top = max(0.0, bottom - 0.01)

        return (round(left, 4), round(top, 4), round(right, 4), round(bottom, 4))

    def ref_to_actual_point(self, ref_x: int, ref_y: int) -> tuple[int, int]:
        """Map a point in reference coordinates to actual device coordinates.

        Raises ``UnreliableResolutionError`` if ``is_reliable`` is False.
        """
        if not self.is_reliable:
            raise UnreliableResolutionError(
                self.reason or "当前分辨率与参考分辨率不兼容，拒绝映射点击坐标"
            )
        vp_x, vp_y, _vp_w, _vp_h = self.viewport
        act_w, act_h = self.actual_resolution
        ax = max(0, min(act_w - 1, vp_x + int(round(ref_x * self.scale_x))))
        ay = max(0, min(act_h - 1, vp_y + int(round(ref_y * self.scale_y))))
        return (ax, ay)

    def actual_to_ref_point(self, actual_x: int, actual_y: int) -> tuple[int, int]:
        """Map an actual device pixel coordinate back to reference resolution coordinates."""
        vp_x, vp_y, _vp_w, _vp_h = self.viewport
        ref_w, ref_h = self.reference_resolution
        rx = int(round((actual_x - vp_x) / max(1e-6, self.scale_x)))
        ry = int(round((actual_y - vp_y) / max(1e-6, self.scale_y)))
        return (max(0, min(ref_w - 1, rx)), max(0, min(ref_h - 1, ry)))

    def scale_offset(self, click_offset: tuple[int, int]) -> tuple[int, int]:
        """Scale a click offset defined in reference pixels to actual pixels."""
        dx, dy = click_offset
        return (int(round(dx * self.scale_x)), int(round(dy * self.scale_y)))

    def compute_tap_point(
        self,
        center: tuple[int, int],
        click_offset: tuple[int, int] = (0, 0),
    ) -> tuple[int, int] | None:
        """Compute safe device tap coordinates from match center + reference offset.

        Returns ``None`` if the resolution mapping is not reliable.
        """
        if not self.is_reliable:
            return None
        act_w, act_h = self.actual_resolution
        dx, dy = self.scale_offset(click_offset)
        tx = max(0, min(act_w - 1, center[0] + dx))
        ty = max(0, min(act_h - 1, center[1] + dy))
        return (tx, ty)


def _detect_letterbox_viewport(
    frame: np.ndarray,
    ref_aspect: float,
    black_threshold: int = 8,
) -> tuple[int, int, int, int] | None:
    """Detect uniform outer black bars when frame aspect ratio differs from ``ref_aspect``."""
    if frame.ndim < 2 or frame.size == 0:
        return None
    height, width = frame.shape[:2]
    if width < 32 or height < 32:
        return None

    gray_max = frame.max(axis=2) if frame.ndim == 3 else frame
    actual_aspect = width / height

    if actual_aspect < ref_aspect:
        # Frame is taller than reference: look for top and bottom black bars
        row_peaks = gray_max.max(axis=1)
        non_black = np.flatnonzero(row_peaks > black_threshold)
        if non_black.size == 0:
            return None
        top = int(non_black[0])
        bottom = int(non_black[-1]) + 1
        vp_h = bottom - top
        if vp_h >= int(height * 0.5):
            return (0, top, width, vp_h)
    else:
        # Frame is wider than reference: look for left and right black bars
        col_peaks = gray_max.max(axis=0)
        non_black = np.flatnonzero(col_peaks > black_threshold)
        if non_black.size == 0:
            return None
        left = int(non_black[0])
        right = int(non_black[-1]) + 1
        vp_w = right - left
        if vp_w >= int(width * 0.5):
            return (left, 0, vp_w, height)

    return None


def map_resolution(
    actual_resolution: tuple[int, int],
    reference_resolution: tuple[int, int] = (720, 1280),
    frame: np.ndarray | None = None,
    aspect_tolerance: float = 0.06,
) -> ResolutionMapping:
    """Analyze resolution compatibility, optional letterboxing, and coordinate scale."""
    act_w, act_h = int(actual_resolution[0]), int(actual_resolution[1])
    ref_w, ref_h = int(reference_resolution[0]), int(reference_resolution[1])
    if act_w <= 0 or act_h <= 0 or ref_w <= 0 or ref_h <= 0:
        raise ValueError("Actual and reference resolutions must be positive")

    actual_is_portrait = act_w <= act_h
    ref_is_portrait = ref_w <= ref_h
    if actual_is_portrait != ref_is_portrait:
        ref_dir = "竖屏" if ref_is_portrait else "横屏"
        act_dir = "竖屏" if actual_is_portrait else "横屏"
        return ResolutionMapping(
            actual_resolution=(act_w, act_h),
            reference_resolution=(ref_w, ref_h),
            viewport=(0, 0, act_w, act_h),
            scale_x=act_w / ref_w,
            scale_y=act_h / ref_h,
            orientation_matched=False,
            aspect_ratio_diff=abs((act_w / act_h) - (ref_w / ref_h)) / (ref_w / ref_h),
            is_reliable=False,
            reason=(
                f"屏幕方向不匹配：参考分辨率为{ref_dir} ({ref_w}×{ref_h})，"
                f"当前画面为{act_dir} ({act_w}×{act_h})"
            ),
        )

    ref_aspect = ref_w / ref_h
    raw_aspect = act_w / act_h
    raw_diff = abs(raw_aspect - ref_aspect) / ref_aspect

    viewport = (0, 0, act_w, act_h)
    effective_diff = raw_diff

    if raw_diff > aspect_tolerance and frame is not None:
        candidate_vp = _detect_letterbox_viewport(frame, ref_aspect=ref_aspect)
        if candidate_vp is not None:
            _vx, _vy, vw, vh = candidate_vp
            cand_diff = abs((vw / vh) - ref_aspect) / ref_aspect
            if cand_diff <= aspect_tolerance:
                viewport = candidate_vp
                effective_diff = cand_diff

    vp_x, vp_y, vp_w, vp_h = viewport
    scale_x = vp_w / ref_w
    scale_y = vp_h / ref_h

    if effective_diff > aspect_tolerance:
        return ResolutionMapping(
            actual_resolution=(act_w, act_h),
            reference_resolution=(ref_w, ref_h),
            viewport=viewport,
            scale_x=scale_x,
            scale_y=scale_y,
            orientation_matched=True,
            aspect_ratio_diff=effective_diff,
            is_reliable=False,
            reason=(
                f"宽高比不兼容：参考 {ref_w}×{ref_h}，当前 {act_w}×{act_h} "
                f"（偏差 {effective_diff * 100:.1f}% > 允许阈值 {aspect_tolerance * 100:.1f}%）"
            ),
        )

    return ResolutionMapping(
        actual_resolution=(act_w, act_h),
        reference_resolution=(ref_w, ref_h),
        viewport=viewport,
        scale_x=scale_x,
        scale_y=scale_y,
        orientation_matched=True,
        aspect_ratio_diff=effective_diff,
        is_reliable=True,
        reason="",
    )
