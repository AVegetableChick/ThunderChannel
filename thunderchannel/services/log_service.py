"""Qt-safe logging bridge forwarding Python log records to UI widgets."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Signal

from thunderchannel.core.logger import ROOT_LOGGER_NAME


class _SignalLogHandler(logging.Handler):
    def __init__(self, emitter: QtLogBridge) -> None:
        super().__init__()
        self._emitter = emitter
        self.setFormatter(
            logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            formatted = self.format(record)
            self._emitter.log_received.emit(record.levelname, formatted)
        except RuntimeError:
            # Qt object already deleted during shutdown
            pass


class QtLogBridge(QObject):
    """Thread-safe bridge from ``thunderchannel`` logger to Qt signals."""

    log_received = Signal(str, str)  # level_name, formatted_message

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._handler = _SignalLogHandler(self)
        self._attached = False

    def attach(self) -> None:
        """Attach the Qt handler to the root ``thunderchannel`` logger."""
        if self._attached:
            return
        logger = logging.getLogger(ROOT_LOGGER_NAME)
        logger.addHandler(self._handler)
        self._attached = True

    def detach(self) -> None:
        """Detach and close the Qt handler cleanly."""
        if not self._attached:
            return
        logger = logging.getLogger(ROOT_LOGGER_NAME)
        logger.removeHandler(self._handler)
        self._handler.close()
        self._attached = False
