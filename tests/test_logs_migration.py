"""Unit tests for logging configuration, daily logs and the journal."""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    LOGGER_NAME,
    reset_logging,
    setup_logging,
)


@pytest.fixture
def log_dir(tmp_path: Path) -> Iterator[Path]:
    """Provide a temporary log directory and clean handlers afterwards."""
    directory = tmp_path / "logs"
    yield directory
    reset_logging()


def _read(path: Path) -> str:
    """Return the UTF-8 content of a log file."""
    return path.read_text(encoding="utf-8")


def _own_handlers() -> list[logging.Handler]:
    """Return the file handlers currently attached to the bujo logger."""
    return [
        handler
        for handler in logging.getLogger(LOGGER_NAME).handlers
        if isinstance(handler, logging.FileHandler)
    ]


class TestSetupLogging:
    """Tests for ``setup_logging`` and ``reset_logging``."""

    def test_creates_directory_and_files(self, log_dir: Path) -> None:
        """The directory and both log files are created."""
        setup_logging(log_dir)
        assert (log_dir / DEBUG_LOG_FILENAME).is_file()
        assert (log_dir / ERROR_LOG_FILENAME).is_file()

    def test_returns_bujo_logger(self, log_dir: Path) -> None:
        """The returned logger is the package root logger."""
        logger = setup_logging(log_dir)
        assert logger.name == LOGGER_NAME
        assert logger.level == logging.DEBUG

    def test_debug_and_info_only_in_debug_log(self, log_dir: Path) -> None:
        """DEBUG and INFO records go to debug.log but not errors.log."""
        logger = setup_logging(log_dir)
        logger.debug("debug-message")
        logger.info("info-message")
        debug_content = _read(log_dir / DEBUG_LOG_FILENAME)
        error_content = _read(log_dir / ERROR_LOG_FILENAME)
        assert "debug-message" in debug_content
        assert "info-message" in debug_content
        assert "info-message" not in error_content
        assert "debug-message" not in error_content

    def test_warning_not_in_error_log(self, log_dir: Path) -> None:
        """WARNING is below the error handler threshold."""
        logger = setup_logging(log_dir)
        logger.warning("warning-message")
        assert "warning-message" in _read(log_dir / DEBUG_LOG_FILENAME)
        assert "warning-message" not in _read(log_dir / ERROR_LOG_FILENAME)

    @pytest.mark.parametrize("level", [logging.ERROR, logging.CRITICAL])
    def test_error_and_critical_in_both(
        self, log_dir: Path, level: int
    ) -> None:
        """ERROR and CRITICAL records are written to both files."""
        logger = setup_logging(log_dir)
        logger.log(level, "serious-message")
        assert "serious-message" in _read(log_dir / DEBUG_LOG_FILENAME)
        assert "serious-message" in _read(log_dir / ERROR_LOG_FILENAME)

    def test_child_module_logger_propagates(self, log_dir: Path) -> None:
        """A module logger such as ``bujo.journal`` reaches the files."""
        setup_logging(log_dir)
        logging.getLogger("bujo.journal").error("child-message")
        assert "bujo.journal" in _read(log_dir / ERROR_LOG_FILENAME)

    def test_is_idempotent(self, log_dir: Path) -> None:
        """Calling setup twice keeps two handlers and writes once."""
        setup_logging(log_dir)
        logger = setup_logging(log_dir)
        assert len(_own_handlers()) == 2
        logger.error("unique-message")
        for filename in (DEBUG_LOG_FILENAME, ERROR_LOG_FILENAME):
            assert _read(log_dir / filename).count("unique-message") == 1

    def test_second_call_redirects(
        self, log_dir: Path, tmp_path: Path
    ) -> None:
        """A second call with another directory redirects the logs."""
        setup_logging(log_dir)
        other_dir = tmp_path / "other"
        logger = setup_logging(other_dir)
        logger.info("redirected-message")
        assert len(_own_handlers()) == 2
        assert "redirected-message" in _read(other_dir / DEBUG_LOG_FILENAME)
        assert "redirected-message" not in _read(log_dir / DEBUG_LOG_FILENAME)

    def test_accepts_string_path(self, log_dir: Path) -> None:
        """The log directory can be given as a string."""
        setup_logging(str(log_dir))
        assert (log_dir / DEBUG_LOG_FILENAME).is_file()

    def test_reset_removes_only_own_handlers(self, log_dir: Path) -> None:
        """Handlers added by the application are kept by reset."""
        logger = setup_logging(log_dir)
        foreign = logging.NullHandler()
        logger.addHandler(foreign)
        try:
            reset_logging()
            assert _own_handlers() == []
            assert foreign in logger.handlers
        finally:
            logger.removeHandler(foreign)

    def test_reset_without_setup_is_noop(self) -> None:
        """Resetting when nothing is configured does not fail."""
        reset_logging()
        assert _own_handlers() == []
