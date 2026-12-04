"""Unicode-safe OpenCV image file I/O helpers (supports Chinese paths on Windows)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import cv2
import numpy as np


def read_image_bgr(path: Path | str) -> np.ndarray:
    """Read an image file into a 3-channel BGR uint8 array (Unicode path safe)."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Image file not found: {file_path}")

    raw_bytes = np.fromfile(str(file_path), dtype=np.uint8)
    if raw_bytes.size == 0:
        raise ValueError(f"Image file is empty: {file_path}")

    decoded = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
    if decoded is None or decoded.ndim != 3 or decoded.shape[2] != 3:
        raise ValueError(f"Failed to decode valid BGR image from: {file_path}")
    return decoded


def write_image_png(path: Path | str, image_bgr: np.ndarray) -> Path:
    """Atomically write a BGR uint8 image array to ``path`` as PNG (Unicode path safe)."""
    if not isinstance(image_bgr, np.ndarray) or image_bgr.size == 0:
        raise ValueError("image_bgr must be a non-empty numpy array")
    if image_bgr.dtype != np.uint8:
        raise ValueError(f"image_bgr must have uint8 dtype, got {image_bgr.dtype}")

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    ok, encoded = cv2.imencode(".png", image_bgr)
    if not ok:
        raise ValueError(f"OpenCV failed to encode PNG for: {target}")

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}.",
        suffix=".png.tmp",
        dir=str(target.parent),
    )
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        encoded.tofile(str(tmp_path))
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return target
