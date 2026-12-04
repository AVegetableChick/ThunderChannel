"""Priority-ordered multi-template screen state detector and consecutive frame filter."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

from thunderchannel.core.logger import get_logger
from thunderchannel.core.vision.matcher import TemplateMatcher
from thunderchannel.core.vision.models import (
    MatchResult,
    ScreenDetectionResult,
    ScreenRule,
)
from thunderchannel.core.vision.template_registry import TemplateRegistry

_logger = get_logger("vision.screen_detector")


def load_screen_rules_yaml(path: Path | str) -> tuple[dict[str, str], list[ScreenRule]]:
    """Parse ``screens`` names mapping and ``rules`` list from a YAML file."""
    file_path = Path(path)
    if not file_path.is_file():
        return {}, []

    raw_text = file_path.read_text(encoding="utf-8")
    if not raw_text.strip():
        return {}, []

    data = yaml.safe_load(raw_text)
    if not isinstance(data, dict):
        return {}, []

    screen_names: dict[str, str] = {}
    raw_screens = data.get("screens", {})
    if isinstance(raw_screens, dict):
        for sid, label in raw_screens.items():
            if isinstance(sid, str) and isinstance(label, str):
                screen_names[sid.strip()] = label.strip()

    rules: list[ScreenRule] = []
    raw_rules = data.get("rules", [])
    if isinstance(raw_rules, list):
        for idx, item in enumerate(raw_rules):
            if not isinstance(item, dict):
                continue
            try:
                rules.append(ScreenRule.model_validate(item))
            except ValidationError as exc:
                _logger.warning("跳过无效页面规则 (%s #%d): %s", file_path, idx, exc)

    return screen_names, rules


class ScreenDetector:
    """Generic rule-based screen detector using priority and multi-template logic."""

    def __init__(
        self,
        registry: TemplateRegistry,
        matcher: TemplateMatcher | None = None,
        rules: list[ScreenRule] | None = None,
        screen_names: dict[str, str] | None = None,
        unknown_screen_id: str = "UNKNOWN",
        unknown_screen_name: str = "未知界面",
    ) -> None:
        self.registry = registry
        self.matcher = matcher if matcher is not None else TemplateMatcher()
        self.unknown_screen_id = unknown_screen_id
        self.unknown_screen_name = unknown_screen_name
        self._screen_names: dict[str, str] = dict(screen_names or {})
        self._rules: list[ScreenRule] = []
        if rules:
            self.set_rules(rules)

    @property
    def rules(self) -> list[ScreenRule]:
        """Return active rules sorted by descending priority."""
        return list(self._rules)

    def set_rules(self, rules: list[ScreenRule]) -> None:
        """Replace and sort rules by descending ``priority``."""
        self._rules = sorted(rules, key=lambda r: r.priority, reverse=True)

    def get_screen_name(self, screen_id: str) -> str:
        if screen_id == self.unknown_screen_id:
            return self.unknown_screen_name
        return self._screen_names.get(screen_id, screen_id)

    def detect(self, frame: np.ndarray) -> ScreenDetectionResult:
        """Evaluate rules on ``frame`` with single-frame template match memoization."""
        start_time = time.perf_counter()
        memo: dict[str, MatchResult | None] = {}
        mapping_reliable = True
        mapping_warning = ""

        def _eval_template(tpl_id: str) -> MatchResult | None:
            nonlocal mapping_reliable, mapping_warning
            if tpl_id in memo:
                return memo[tpl_id]

            spec = self.registry.get(tpl_id)
            if spec is None:
                memo[tpl_id] = None
                return None

            try:
                img_path = self.registry.resolve_image_path(tpl_id)
                if not img_path.is_file():
                    memo[tpl_id] = None
                    return None
                res = self.matcher.match(frame, spec, template_source=img_path)
            except Exception as exc:
                _logger.warning("匹配模板 [%s] 异常: %s", tpl_id, exc)
                memo[tpl_id] = None
                return None

            if not res.reliable_mapping:
                mapping_reliable = False
                if not mapping_warning and res.mapping_warning:
                    mapping_warning = res.mapping_warning

            memo[tpl_id] = res
            return res

        for rule in self._rules:
            if not rule.enabled:
                continue

            # 1. Forbidden templates (none_of): if any matches, rule is disqualified
            forbidden_hit = False
            for neg_id in rule.none_of:
                neg_res = _eval_template(neg_id)
                if neg_res is not None and neg_res.matched:
                    forbidden_hit = True
                    break
            if forbidden_hit:
                continue

            # 2. Required templates (all_of): every template must exist and match
            positive_hits: list[MatchResult] = []
            all_ok = True
            for req_id in rule.all_of:
                req_res = _eval_template(req_id)
                if req_res is None or not req_res.matched:
                    all_ok = False
                    break
                positive_hits.append(req_res)
            if not all_ok:
                continue

            # 3. Candidate templates (any_of): if specified, at least one must match
            if rule.any_of:
                any_hits: list[MatchResult] = []
                for cand_id in rule.any_of:
                    cand_res = _eval_template(cand_id)
                    if cand_res is not None and cand_res.matched:
                        any_hits.append(cand_res)
                if not any_hits:
                    continue
                # Pick highest-confidence candidate among any_of hits
                best_any = max(any_hits, key=lambda r: r.confidence)
                positive_hits.append(best_any)

            if not positive_hits:
                continue

            elapsed = (time.perf_counter() - start_time) * 1000.0
            avg_conf = sum(r.confidence for r in positive_hits) / len(positive_hits)
            label = rule.name or self.get_screen_name(rule.screen_id)
            evaluated_matches = {k: v for k, v in memo.items() if v is not None}

            return ScreenDetectionResult(
                screen_id=rule.screen_id,
                screen_name=label,
                confidence=avg_conf,
                matched_templates=tuple(r.template_id for r in positive_hits),
                matches=evaluated_matches,
                reliable_mapping=mapping_reliable,
                mapping_warning=mapping_warning,
                elapsed_ms=elapsed,
            )

        elapsed = (time.perf_counter() - start_time) * 1000.0
        evaluated_matches = {k: v for k, v in memo.items() if v is not None}
        return ScreenDetectionResult(
            screen_id=self.unknown_screen_id,
            screen_name=self.unknown_screen_name,
            confidence=0.0,
            matched_templates=(),
            matches=evaluated_matches,
            reliable_mapping=mapping_reliable,
            mapping_warning=mapping_warning,
            elapsed_ms=elapsed,
        )


class ConsecutiveScreenTracker:
    """Require N consecutive matching detections before confirming a screen change."""

    def __init__(
        self,
        confirm_frames: int = 2,
        initial_screen: str = "UNKNOWN",
    ) -> None:
        if confirm_frames < 1:
            raise ValueError("confirm_frames must be >= 1")
        self.confirm_frames = confirm_frames
        self._confirmed_screen = initial_screen
        self._candidate_screen: str | None = None
        self._candidate_streak = 0

    @property
    def confirmed_screen(self) -> str:
        return self._confirmed_screen

    def reset(self, screen_id: str = "UNKNOWN") -> None:
        self._confirmed_screen = screen_id
        self._candidate_screen = None
        self._candidate_streak = 0

    def update(self, detected_screen_id: str) -> str:
        """Feed a single-frame detection and return the currently confirmed screen ID."""
        if self.confirm_frames == 1:
            self._confirmed_screen = detected_screen_id
            return self._confirmed_screen

        if detected_screen_id == self._candidate_screen:
            self._candidate_streak += 1
        else:
            self._candidate_screen = detected_screen_id
            self._candidate_streak = 1

        if self._candidate_streak >= self.confirm_frames:
            self._confirmed_screen = detected_screen_id

        return self._confirmed_screen
