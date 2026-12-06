"""Opt-in file logging configuration for the ``bujo`` package."""

import logging
from pathlib import Path

LOGGER_NAME: str = "bujo"
DEBUG_LOG_FILENAME: str = "debug.log"
ERROR_LOG_FILENAME: str = "errors.log"
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

# Noms donnés à nos handlers pour les retrouver (idempotence).
_DEBUG_HANDLER_NAME: str = "bujo-debug-file"
_ERROR_HANDLER_NAME: str = "bujo-error-file"
_OWN_HANDLER_NAMES: frozenset[str] = frozenset(
    {_DEBUG_HANDLER_NAME, _ERROR_HANDLER_NAME}
)


def _build_file_handler(
    path: Path,
    level: int,
    name: str,
    formatter: logging.Formatter,
) -> logging.FileHandler:
    """Create a named UTF-8 file handler with the given level."""
    # UTF-8 obligatoire : les symboles du Rapid Logging ne sont pas ASCII.
    handler = logging.FileHandler(path, mode="a", encoding="utf-8")
    handler.setLevel(level)
    handler.set_name(name)
    handler.setFormatter(formatter)
    return handler


def reset_logging() -> None:
    """Detach and close the handlers installed by ``setup_logging``."""
    logger = logging.getLogger(LOGGER_NAME)
    # Copie de la liste : removeHandler() la modifie pendant la boucle.
    for handler in list(logger.handlers):
        if handler.get_name() in _OWN_HANDLER_NAMES:
            logger.removeHandler(handler)
            handler.close()


def setup_logging(
    log_dir: str | Path = "logs",
    level: int = logging.DEBUG,
    debug_filename: str = DEBUG_LOG_FILENAME,
    error_filename: str = ERROR_LOG_FILENAME,
) -> logging.Logger:
    """Attach the debug and error file handlers to the ``bujo`` logger.

    Idempotent: a second call replaces the previous handlers instead of
    adding duplicates. ``log_dir`` is created if it does not exist.

    Args:
        log_dir: Directory where the log files are written.
        level: Level of the ``bujo`` logger and of the debug file.
        debug_filename: Name of the debug log file.
        error_filename: Name of the ERROR/CRITICAL log file.

    Returns:
        The configured ``bujo`` logger.
    """
    directory = Path(log_dir)
    directory.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(LOGGER_NAME)
    reset_logging()
    logger.setLevel(level)

    formatter = logging.Formatter(LOG_FORMAT)
    logger.addHandler(
        _build_file_handler(
            directory / debug_filename, level, _DEBUG_HANDLER_NAME, formatter
        )
    )
    # Seuil ERROR : garde ERROR et CRITICAL uniquement.
    logger.addHandler(
        _build_file_handler(
            directory / error_filename,
            logging.ERROR,
            _ERROR_HANDLER_NAME,
            formatter,
        )
    )
    logger.debug("Logging configured in '%s'.", directory)
    return logger
