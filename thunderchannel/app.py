"""Application bootstrap and Qt entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from thunderchannel import APP_NAME, __version__
from thunderchannel.core.config.manager import ConfigManager
from thunderchannel.core.logger import get_logger, setup_logging, shutdown_logging
from thunderchannel.core.paths import ensure_user_directories, get_config_file_path, get_logs_dir
from thunderchannel.services.device_service import DeviceService
from thunderchannel.services.log_service import QtLogBridge
from thunderchannel.services.task_service import TaskService
from thunderchannel.ui.main_window import MainWindow


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create or reuse the QApplication instance with High-DPI scaling enabled."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    return app


def bootstrap(data_dir: Path | None = None) -> tuple[ConfigManager, Path]:
    """Initialize user directories, load config, and configure logging."""
    resolved_data_dir = ensure_user_directories(data_dir)
    config_path = get_config_file_path(resolved_data_dir)
    log_dir = get_logs_dir(resolved_data_dir)

    config_manager = ConfigManager(config_path=config_path)
    config = config_manager.load()

    setup_logging(
        level=config.logging.level,
        log_dir=log_dir,
        max_bytes=config.logging.max_log_bytes,
        backup_count=config.logging.backup_count,
    )
    logger = get_logger("app")
    logger.info("%s v%s 启动", APP_NAME, __version__)
    if config_manager.last_recovery_warning:
        logger.warning("%s", config_manager.last_recovery_warning)
    logger.info("配置文件已加载: %s", config_manager.config_path)
    return config_manager, log_dir


def main(argv: list[str] | None = None) -> int:
    """CLI / desktop entry point for ThunderChannel."""
    parser = argparse.ArgumentParser(description="ThunderChannel desktop assistant")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Start the window, process events briefly, and exit cleanly.",
    )
    args, qt_args = parser.parse_known_args(argv)

    app = create_application([sys.argv[0], *qt_args])
    config_manager, log_dir = bootstrap()

    log_bridge = QtLogBridge()
    log_bridge.attach()
    device_service = DeviceService()
    task_service = TaskService(device_service)

    window = MainWindow(
        config_manager=config_manager,
        device_service=device_service,
        task_service=task_service,
        log_bridge=log_bridge,
        log_dir=log_dir,
    )
    window.show()

    if args.smoke_test:
        QTimer.singleShot(200, window.close)

    exit_code = app.exec()
    task_service.shutdown()
    device_service.shutdown()
    log_bridge.detach()
    get_logger("app").info("%s 退出 (code=%d)", APP_NAME, exit_code)
    shutdown_logging()
    return exit_code
