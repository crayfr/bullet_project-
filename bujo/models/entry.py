"""Abstract base model and signifiers for Bullet Journal entries."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import date, datetime
from enum import Enum
from typing import Any
from uuid import uuid4


class Signifier(Enum):
    """Enumeration of Rapid Logging signifiers."""

    PRIORITY = "*"
    IDEA = "!"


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
        self._id: str = entry_id if entry_id is not None else str(uuid4())
        self._name: str = name
        self._description: str = description
        self._created_at: datetime = (
            created_at if created_at is not None else datetime.now()
        )
        self._log_date: date = (
            log_date if log_date is not None else date.today()
        )
        self._category: str | None = category
        self._signifiers: set[Signifier] = (
            set(signifiers) if signifiers is not None else set()
        )

    @property
    def id(self) -> str:
        """Return the unique identifier of the entry."""
        return self._id

    @property
    def name(self) -> str:
        """Return the title or short name of the entry."""
        return self._name

    @property
    def description(self) -> str:
        """Return the detailed description of the entry."""
        return self._description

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
        """Attach a Rapid Logging signifier to the entry (Level 2 contract)."""
        raise NotImplementedError(
            "Signifier management will be implemented in Level 2."
        )

    def remove_signifier(self, signifier: Signifier) -> None:
        """Remove a signifier from the entry (Level 2 contract)."""
        raise NotImplementedError(
            "Signifier management will be implemented in Level 2."
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entry into a JSON-compatible dictionary."""
        raise NotImplementedError(
            "Dictionary serialization will be implemented in Level 1/3."
        )
