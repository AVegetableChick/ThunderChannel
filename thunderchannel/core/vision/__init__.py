"""Computer vision subsystem: OpenCV template matching, resolution mapping, and screen detection."""

from thunderchannel.core.vision.image_io import read_image_bgr, write_image_png
from thunderchannel.core.vision.matcher import TemplateMatcher
from thunderchannel.core.vision.models import (
    MatchMethod,
    MatchResult,
    ScreenDetectionResult,
    ScreenRule,
    TemplateSpec,
)
from thunderchannel.core.vision.resolution import (
    ResolutionMapping,
    UnreliableResolutionError,
    map_resolution,
)
from thunderchannel.core.vision.screen_detector import (
    ConsecutiveScreenTracker,
    ScreenDetector,
    load_screen_rules_yaml,
)
from thunderchannel.core.vision.template_registry import (
    TemplateRegistry,
    TemplateSource,
    build_default_image_relpath,
)

__all__ = [
    "ConsecutiveScreenTracker",
    "MatchMethod",
    "MatchResult",
    "ResolutionMapping",
    "ScreenDetectionResult",
    "ScreenDetector",
    "ScreenRule",
    "TemplateMatcher",
    "TemplateRegistry",
    "TemplateSource",
    "TemplateSpec",
    "UnreliableResolutionError",
    "build_default_image_relpath",
    "load_screen_rules_yaml",
    "map_resolution",
    "read_image_bgr",
    "write_image_png",
]
