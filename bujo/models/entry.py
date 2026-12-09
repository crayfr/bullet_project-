"""Abstract base model and signifiers for Bullet Journal entries."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import date, datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from bujo.exceptions import (
    EmptyNameError,
    InvalidDateError,
    InvalidSignifierError,
    ValidationError,
)


class Signifier(Enum):
    """Enumeration of Rapid Logging signifiers."""

    PRIORITY = "*"
    IDEA = "!"


def _validate_name(name: str) -> str:
    """Validate that an entry name is a non-empty string."""
    if not isinstance(name, str) or not name.strip():
        raise EmptyNameError("Entry name must be a non-empty string.")
    return name


def _validate_description(description: str) -> str:
    """Validate that an entry description is a string."""
    if not isinstance(description, str):
        raise ValidationError("Entry description must be a string.")
    return description


def _validate_category(category: str | None) -> str | None:
    """Validate that an optional category is None or a non-empty string."""
    if category is None:
        return None
    if not isinstance(category, str) or not category.strip():
        raise EmptyNameError("Category must be None or a non-empty string.")
    return category


def _validate_entry_id(entry_id: str | None) -> str:
    """Validate an optional entry ID or generate a new UUID4 string."""
    if entry_id is None:
        return str(uuid4())
    if not isinstance(entry_id, str) or not entry_id.strip():
        raise ValidationError("Entry ID must be a non-empty string.")
    return entry_id


def _validate_created_at(created_at: datetime | None) -> datetime:
    """Validate a creation timestamp or default to the current time."""
    if created_at is None:
        return datetime.now()
    if not isinstance(created_at, datetime):
        raise InvalidDateError(
            "created_at must be a datetime instance or None."
        )
    return created_at


def _validate_log_date(log_date: date | None) -> date:
    """Validate a log date (excluding datetime) or default to today."""
    if log_date is None:
        return date.today()
    # datetime subclasses date in Python, so reject datetime explicitly.
    if not isinstance(log_date, date) or isinstance(log_date, datetime):
        raise InvalidDateError(
            "log_date must be a date instance (not datetime) or None."
        )
    return log_date


def _validate_signifier(signifier: Signifier) -> Signifier:
    """Validate that a single value is a Signifier enum member."""
    if not isinstance(signifier, Signifier):
        raise InvalidSignifierError(
            f"Expected a Signifier instance, got "
            f"{type(signifier).__name__}."
        )
    return signifier


def _validate_signifiers(
    signifiers: Iterable[Signifier] | None,
) -> set[Signifier]:
    """Validate an optional iterable of Signifier enum members."""
    if signifiers is None:
        return set()
    if isinstance(signifiers, (str, bytes)) or not isinstance(
        signifiers, Iterable
    ):
        raise InvalidSignifierError(
            "signifiers must be an iterable of Signifier instances."
        )
    return {_validate_signifier(item) for item in signifiers}


class Entry(ABC):
    """Abstract base class shared by all Bullet Journal entries."""

    def __init__(
        self,
        name: str,
        description: str = "",
        log_date: date | None = None,
        category: str | None = None,
        signifiers: Iterable[Signifier] | None = None,
        entry_id: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        """Initialize the common attributes of a Bullet Journal entry."""
        self._id: str = _validate_entry_id(entry_id)
        self._name: str = _validate_name(name)
        self._description: str = _validate_description(description)
        self._created_at: datetime = _validate_created_at(created_at)
        self._log_date: date = _validate_log_date(log_date)
        self._category: str | None = _validate_category(category)
        self._signifiers: set[Signifier] = _validate_signifiers(signifiers)

    @property
    def id(self) -> str:
        """Return the unique identifier of the entry."""
        return self._id

    @property
    def name(self) -> str:
        """Return the title or short name of the entry."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Update the entry name after validating it is non-empty."""
        self._name = _validate_name(value)

    @property
    def description(self) -> str:
        """Return the detailed description of the entry."""
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        """Update the entry description after validating it is a string."""
        self._description = _validate_description(value)

    @property
    def created_at(self) -> datetime:
        """Return the creation timestamp of the entry."""
        return self._created_at

    @property
    def log_date(self) -> date:
        """Return the date of the log to which the entry belongs."""
        return self._log_date

    @property
    def category(self) -> str | None:
        """Return the optional category or collection name of the entry."""
        return self._category

    @category.setter
    def category(self, value: str | None) -> None:
        """Update the optional category after validating its value."""
        self._category = _validate_category(value)

    @property
    def signifiers(self) -> frozenset[Signifier]:
        """Return an immutable view of the entry signifiers."""
        return frozenset(self._signifiers)

    @property
    @abstractmethod
    def symbol(self) -> str:
        """Return the Rapid Logging symbol representing the entry."""

    @property
    @abstractmethod
    def entry_type(self) -> str:
        """Return the canonical type identifier of the entry."""

    def add_signifier(self, signifier: Signifier) -> None:
        """Attach a Rapid Logging signifier to the entry.

        Args:
            signifier: The signifier enum member to attach.

        Raises:
            InvalidSignifierError: If ``signifier`` is not a ``Signifier``.
        """
        self._signifiers.add(_validate_signifier(signifier))

    def remove_signifier(self, signifier: Signifier) -> None:
        """Remove a signifier from the entry if present.

        Args:
            signifier: The signifier enum member to remove.

        Raises:
            InvalidSignifierError: If ``signifier`` is not a ``Signifier``.
        """
        self._signifiers.discard(_validate_signifier(signifier))

    def to_dict(self) -> dict[str, Any]:
        """Serialize common entry attributes into a JSON-ready dictionary.

        Returns:
            A dictionary matching the inter-pole JSON persistence contract.
        """
        ordered_signifiers = sorted(item.value for item in self._signifiers)
        return {
            "id": self._id,
            "entry_type": self.entry_type,
            "name": self._name,
            "description": self._description,
            "created_at": self._created_at.isoformat(),
            "log_date": self._log_date.isoformat(),
            "category": self._category,
            "signifiers": ordered_signifiers,
        }
