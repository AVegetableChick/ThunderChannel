"""OpenCV template matching engine with ROI cropping, multi-resolution scaling, and caching."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np

from thunderchannel.core.vision.image_io import read_image_bgr
from thunderchannel.core.vision.models import MatchMethod, MatchResult, TemplateSpec
from thunderchannel.core.vision.resolution import map_resolution

_CV_METHODS: dict[MatchMethod, int] = {
    "TM_CCOEFF_NORMED": cv2.TM_CCOEFF_NORMED,
    "TM_CCORR_NORMED": cv2.TM_CCORR_NORMED,
    "TM_SQDIFF_NORMED": cv2.TM_SQDIFF_NORMED,
}


class TemplateMatcher:
    """Thread-safe OpenCV template matcher with template & scaled-variant caching."""

    def __init__(
        self,
        aspect_tolerance: float = 0.06,
        max_scaled_cache: int = 256,
    ) -> None:
        self.aspect_tolerance = aspect_tolerance
        self._max_scaled_cache = max(16, max_scaled_cache)
        self._lock = threading.RLock()
        # path -> (mtime_ns, base_bgr)
        self._file_cache: dict[Path, tuple[int, np.ndarray]] = {}
        # (path, mtime_ns, target_w, target_h, grayscale) -> processed_img
        self._scaled_cache: OrderedDict[tuple[Path, int, int, int, bool], np.ndarray] = (
            OrderedDict()
        )

    def clear_cache(self) -> None:
        """Clear all cached template images and scaled variants."""
        with self._lock:
            self._file_cache.clear()
            self._scaled_cache.clear()

    def _load_base_template(self, path: Path) -> tuple[int, np.ndarray]:
        resolved = path.resolve()
        stat = resolved.stat()
        mtime_ns = stat.st_mtime_ns
        with self._lock:
            cached = self._file_cache.get(resolved)
            if cached is not None and cached[0] == mtime_ns:
                return cached
            img = read_image_bgr(resolved)
            self._file_cache[resolved] = (mtime_ns, img)
            return mtime_ns, img

    def _prepare_template(
        self,
        base_bgr: np.ndarray,
        target_w: int,
        target_h: int,
        grayscale: bool,
        cache_key: tuple[Path, int, int, int, bool] | None = None,
    ) -> np.ndarray:
        if cache_key is not None:
            with self._lock:
                hit = self._scaled_cache.get(cache_key)
                if hit is not None:
                    self._scaled_cache.move_to_end(cache_key)
                    return hit

        src_h, src_w = base_bgr.shape[:2]
        if (target_w, target_h) == (src_w, src_h):
            resized = base_bgr
        else:
            interp = (
                cv2.INTER_AREA
                if (target_w < src_w or target_h < src_h)
                else cv2.INTER_LINEAR
            )
            resized = cv2.resize(base_bgr, (target_w, target_h), interpolation=interp)

        processed = (
            cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY) if grayscale else resized
        )

        if cache_key is not None:
            with self._lock:
                self._scaled_cache[cache_key] = processed
                self._scaled_cache.move_to_end(cache_key)
                while len(self._scaled_cache) > self._max_scaled_cache:
                    self._scaled_cache.popitem(last=False)

        return processed

    def match(
        self,
        frame: np.ndarray,
        spec: TemplateSpec,
        template_source: Path | np.ndarray | None = None,
        scales: tuple[float, ...] = (1.0,),
    ) -> MatchResult:
        """Match ``spec`` against ``frame`` (BGR uint8) and return ``MatchResult``.

        Parameters
        ----------
        frame:
            Screenshot image in BGR uint8 format.
        spec:
            Template metadata including threshold, normalized ROI, reference resolution, etc.
        template_source:
            Either a ``Path`` to the template image file or an in-memory BGR ``np.ndarray``.
            Required unless ``spec.image`` is directly resolvable relative to CWD.
        scales:
            Multipliers around the resolution-mapped template scale (default ``(1.0,)``).
        """
        start_time = time.perf_counter()

        if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("frame must be a 3-channel BGR numpy array")
        act_h, act_w = frame.shape[:2]
        if act_w <= 0 or act_h <= 0:
            raise ValueError("frame dimensions must be positive")

        mapping = map_resolution(
            actual_resolution=(act_w, act_h),
            reference_resolution=spec.reference_resolution,
            frame=frame,
            aspect_tolerance=self.aspect_tolerance,
        )

        if not mapping.orientation_matched:
            elapsed = (time.perf_counter() - start_time) * 1000.0
            return MatchResult(
                matched=False,
                template_id=spec.id,
                confidence=0.0,
                threshold=spec.threshold,
                reliable_mapping=False,
                mapping_warning=mapping.reason,
                elapsed_ms=elapsed,
            )

        # Load template BGR image
        cache_prefix: tuple[Path, int] | None = None
        if isinstance(template_source, np.ndarray):
            if template_source.ndim != 3 or template_source.shape[2] != 3:
                raise ValueError("template_source array must be 3-channel BGR")
            base_tpl = template_source
        else:
            tpl_path = Path(template_source) if template_source is not None else Path(spec.image)
            mtime_ns, base_tpl = self._load_base_template(tpl_path)
            cache_prefix = (tpl_path.resolve(), mtime_ns)

        roi_rect = mapping.roi_to_pixels(spec.roi)
        rx, ry, rw, rh = roi_rect
        roi_patch = frame[ry : ry + rh, rx : rx + rw]
        search_img = (
            cv2.cvtColor(roi_patch, cv2.COLOR_BGR2GRAY) if spec.grayscale else roi_patch
        )

        tpl_h, tpl_w = base_tpl.shape[:2]
        cv_method = _CV_METHODS[spec.method]

        best_conf = -1.0
        best_rect: tuple[int, int, int, int] | None = None

        for factor in scales:
            if factor <= 0:
                continue
            target_w = max(1, int(round(tpl_w * mapping.scale_x * factor)))
            target_h = max(1, int(round(tpl_h * mapping.scale_y * factor)))
            if target_w > rw or target_h > rh:
                continue

            cache_key = (
                (cache_prefix[0], cache_prefix[1], target_w, target_h, spec.grayscale)
                if cache_prefix is not None
                else None
            )
            tpl_proc = self._prepare_template(
                base_tpl,
                target_w=target_w,
                target_h=target_h,
                grayscale=spec.grayscale,
                cache_key=cache_key,
            )

            score_map = cv2.matchTemplate(search_img, tpl_proc, cv_method)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(score_map)

            if spec.method == "TM_SQDIFF_NORMED":
                conf = float(1.0 - min_val)
                loc = min_loc
            else:
                conf = float(max_val)
                loc = max_loc

            if conf > best_conf:
                best_conf = conf
                best_rect = (rx + int(loc[0]), ry + int(loc[1]), target_w, target_h)

        elapsed = (time.perf_counter() - start_time) * 1000.0

        if best_rect is None:
            warn = mapping.reason or (
                f"模板尺寸缩放后超出 ROI 搜索区域 (ROI={rw}×{rh})"
            )
            return MatchResult(
                matched=False,
                template_id=spec.id,
                confidence=0.0,
                threshold=spec.threshold,
                roi_rect=roi_rect,
                reliable_mapping=mapping.is_reliable,
                mapping_warning=warn,
                elapsed_ms=elapsed,
            )

        mx, my, mw, mh = best_rect
        center = (mx + mw // 2, my + mh // 2)
        score_clamped = max(-1.0, min(1.0, best_conf))
        is_matched = (score_clamped >= spec.threshold) and mapping.is_reliable
        tap_point = (
            mapping.compute_tap_point(center, spec.click_offset) if is_matched else None
        )

        return MatchResult(
            matched=is_matched,
            template_id=spec.id,
            confidence=score_clamped,
            threshold=spec.threshold,
            rect=best_rect,
            center=center,
            tap_point=tap_point,
            roi_rect=roi_rect,
            reliable_mapping=mapping.is_reliable,
            mapping_warning=mapping.reason,
            elapsed_ms=elapsed,
        )
