"""Abstract base model and signifiers for Bullet Journal entries."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import date, datetime
from enum import Enum
from typing import Any

from bujo.exceptions import InvalidSignifierError
from bujo.models.validators import (
    validate_created_at,
    validate_identifier,
    validate_non_empty_str,
    validate_optional_non_empty_str,
    validate_str,
    validate_strict_date,
)


class Signifier(Enum):
    """Enumeration of Rapid Logging signifiers."""

    PRIORITY = "*"
    IDEA = "!"


def validate_signifier(signifier: Signifier) -> Signifier:
    """Validate that a single value is a ``Signifier`` enum member."""
    if not isinstance(signifier, Signifier):
        raise InvalidSignifierError(
            f"Expected a Signifier instance, got "
            f"{type(signifier).__name__}."
        )
    return signifier


def validate_signifiers(
    signifiers: Iterable[Signifier] | None,
) -> set[Signifier]:
    """Validate an optional iterable of ``Signifier`` enum members."""
    if signifiers is None:
        return set()
    if isinstance(signifiers, (str, bytes)) or not isinstance(
        signifiers, Iterable
    ):
        raise InvalidSignifierError(
            "signifiers must be an iterable of Signifier instances."
        )
    return {validate_signifier(item) for item in signifiers}


def _resolve_log_date(log_date: date | None) -> date:
    """Return today when ``log_date`` is ``None``, else validate strictly."""
    if log_date is None:
        return date.today()
    return validate_strict_date(log_date, "log_date")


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
        self._id: str = validate_identifier(entry_id, "Entry ID")
        self._name: str = validate_non_empty_str(name, "Entry name")
        self._description: str = validate_str(
            description, "Entry description"
        )
        self._created_at: datetime = validate_created_at(created_at)
        self._log_date: date = _resolve_log_date(log_date)
        self._category: str | None = validate_optional_non_empty_str(
            category, "Category"
        )
        self._signifiers: set[Signifier] = validate_signifiers(signifiers)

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
        self._name = validate_non_empty_str(value, "Entry name")

    @property
    def description(self) -> str:
        """Return the detailed description of the entry."""
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        """Update the entry description after validating it is a string."""
        self._description = validate_str(value, "Entry description")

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
        self._category = validate_optional_non_empty_str(value, "Category")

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
        self._signifiers.add(validate_signifier(signifier))

    def remove_signifier(self, signifier: Signifier) -> None:
        """Remove a signifier from the entry if present.

        Args:
            signifier: The signifier enum member to remove.

        Raises:
            InvalidSignifierError: If ``signifier`` is not a ``Signifier``.
        """
        self._signifiers.discard(validate_signifier(signifier))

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
