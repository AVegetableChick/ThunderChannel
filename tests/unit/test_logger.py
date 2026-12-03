"""Unit tests for centralized logging setup."""

from __future__ import annotations

import logging
from pathlib import Path

from thunderchannel.core.logger import (
    LOG_FILE_NAME,
    get_logger,
    normalize_log_level,
    setup_logging,
    shutdown_logging,
)


def test_normalize_log_level_handles_valid_and_unknown() -> None:
    assert normalize_log_level("debug") == logging.DEBUG
    assert normalize_log_level("WARNING") == logging.WARNING
    assert normalize_log_level("invalid_level") == logging.INFO


def test_setup_logging_writes_to_file_and_cleans_up(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    try:
        setup_logging(level="INFO", log_dir=log_dir, console=False)
        logger = get_logger("test_module")
        logger.debug("debug message filtered out")
        logger.info("info message written")
    finally:
        shutdown_logging()

    log_file = log_dir / LOG_FILE_NAME
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "info message written" in content
    assert "debug message filtered out" not in content
