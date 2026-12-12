"""Public validation helpers shared across Bullet Journal domain models."""

from datetime import date, datetime, time
from uuid import uuid4

from bujo.exceptions import (
    EmptyNameError,
    InvalidDateError,
    ValidationError,
)


def validate_non_empty_str(value: str, label: str = "Name") -> str:
    """Validate that ``value`` is a non-empty, non-blank string.

    Args:
        value: Text value to validate.
        label: Human-readable field label used in error messages.

    Returns:
        The validated string with original surrounding spacing preserved.

    Raises:
        EmptyNameError: If ``value`` is not a string or is blank.
    """
    if not isinstance(value, str) or not value.strip():
        raise EmptyNameError(f"{label} must be a non-empty string.")
    return value


def validate_optional_non_empty_str(
    value: str | None,
    label: str = "Category",
) -> str | None:
    """Validate that ``value`` is ``None`` or a non-empty string.

    Args:
        value: Optional text value to validate.
        label: Human-readable field label used in error messages.

    Returns:
        ``None`` or the validated non-empty string.

    Raises:
        EmptyNameError: If ``value`` is neither ``None`` nor non-empty text.
    """
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise EmptyNameError(
            f"{label} must be None or a non-empty string."
        )
    return value


def validate_str(value: str, label: str = "Description") -> str:
    """Validate that ``value`` is a string instance.

    Args:
        value: Text value to validate.
        label: Human-readable field label used in error messages.

    Returns:
        The validated string.

    Raises:
        ValidationError: If ``value`` is not a ``str``.
    """
    if not isinstance(value, str):
        raise ValidationError(f"{label} must be a string.")
    return value


def validate_identifier(value: str | None, label: str = "ID") -> str:
    """Validate an optional identifier or generate a fresh UUID4 string.

    Args:
        value: Explicit identifier or ``None`` to auto-generate one.
        label: Human-readable field label used in error messages.

    Returns:
        A validated non-empty string identifier.

    Raises:
        ValidationError: If an explicit ``value`` is empty or not a string.
    """
    if value is None:
        return str(uuid4())
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{label} must be a non-empty string.")
    return value


def validate_created_at(created_at: datetime | None) -> datetime:
    """Validate a creation timestamp or default to ``datetime.now()``.

    Args:
        created_at: Explicit timestamp or ``None``.

    Returns:
        A ``datetime`` instance.

    Raises:
        InvalidDateError: If ``created_at`` is neither ``None`` nor a
            ``datetime``.
    """
    if created_at is None:
        return datetime.now()
    if not isinstance(created_at, datetime):
        raise InvalidDateError(
            "created_at must be a datetime instance or None."
        )
    return created_at


def validate_strict_date(value: date, label: str = "date") -> date:
    """Validate that ``value`` is a strict ``date`` (excluding ``datetime``).

    Args:
        value: Calendar date to validate.
        label: Human-readable field label used in error messages.

    Returns:
        The validated ``date`` instance.

    Raises:
        InvalidDateError: If ``value`` is not a ``date`` or is a ``datetime``.
    """
    # En Python, datetime hérite de date : on exclut datetime explicitement.
    if not isinstance(value, date) or isinstance(value, datetime):
        raise InvalidDateError(
            f"{label} must be a date instance (not datetime)."
        )
    return value


def validate_optional_time(
    value: time | None,
    label: str = "event_time",
) -> time | None:
    """Validate that ``value`` is ``None`` or a ``time`` instance.

    Args:
        value: Optional time of day to validate.
        label: Human-readable field label used in error messages.

    Returns:
        ``None`` or the validated ``time`` instance.

    Raises:
        InvalidDateError: If ``value`` is neither ``None`` nor a ``time``.
    """
    if value is not None and not isinstance(value, time):
        raise InvalidDateError(
            f"{label} must be a time instance or None."
        )
    return value


def validate_year_month(year: int, month: int) -> tuple[int, int]:
    """Validate calendar ``(year, month)`` integers for monthly indexing.

    Args:
        year: Calendar year in ``1..9999``.
        month: Calendar month in ``1..12``.

    Returns:
        The validated ``(year, month)`` tuple.

    Raises:
        InvalidDateError: If either value is a boolean, non-integer, or out
            of valid calendar bounds.
    """
    # En Python, bool hérite de int : on refuse True/False explicitement.
    if isinstance(year, bool) or not isinstance(year, int):
        raise InvalidDateError("Year must be an integer.")
    if isinstance(month, bool) or not isinstance(month, int):
        raise InvalidDateError("Month must be an integer.")
    if not 1 <= year <= 9999:
        raise InvalidDateError("Year must be between 1 and 9999.")
    if not 1 <= month <= 12:
        raise InvalidDateError("Month must be between 1 and 12.")
    return year, month
