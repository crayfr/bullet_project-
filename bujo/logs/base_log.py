"""Abstract base class shared by the logs of the Bullet Journal."""

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterator
from datetime import date

from bujo.exceptions import (
    EntryNotFoundError,
    InvalidDateError,
    ValidationError,
)
from bujo.models import Entry, Task, TaskStatus

logger = logging.getLogger(__name__)


class BaseLog(ABC):
    """Store the entries of a period, indexed by unique identifier."""

    def __init__(self) -> None:
        """Initialize an empty log."""
        # dict id -> Entry : accès O(1) par ID et ordre d'insertion conservé.
        self._entries: dict[str, Entry] = {}

    @property
    @abstractmethod
    def kind(self) -> str:
        """Return the kind of log, such as ``daily``."""

    @property
    @abstractmethod
    def label(self) -> str:
        """Return the text identifying the period, such as a date."""

    @property
    @abstractmethod
    def start_date(self) -> date:
        """Return the first day covered by the log."""

    @abstractmethod
    def covers(self, day: date) -> bool:
        """Return whether ``day`` belongs to the period of the log."""

    @property
    def title(self) -> str:
        """Return a readable title, such as ``Daily Log — 2026-12-07``."""
        return f"{self.kind.capitalize()} Log — {self.label}"

    @property
    def entries(self) -> list[Entry]:
        """Return the entries of the log in insertion order."""
        return list(self._entries.values())

    def add_entry(self, entry: Entry) -> Entry:
        """Add an entry to the log and return it.

        Raises:
            InvalidDateError: If ``entry.log_date`` is outside the log.
            ValidationError: If an entry with the same ID is already there.
        """
        if not self.covers(entry.log_date):
            raise InvalidDateError(
                f"Entry dated {entry.log_date} cannot be added to the "
                f"{self.kind} log of {self.label}."
            )
        if entry.id in self._entries:
            raise ValidationError(
                f"Entry '{entry.id}' is already in the {self.kind} log."
            )
        self._entries[entry.id] = entry
        logger.debug(
            "Added %s '%s' (%s) to %s log %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            self.kind,
            self.label,
        )
        return entry

    def get_entry(self, entry_id: str) -> Entry:
        """Return the entry with the given ID.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        try:
            return self._entries[entry_id]
        except KeyError:
            raise EntryNotFoundError(
                f"No entry with ID '{entry_id}' in {self.kind} log "
                f"{self.label}."
            ) from None

    def remove_entry(self, entry_id: str) -> Entry:
        """Remove the entry with the given ID and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        entry = self.get_entry(entry_id)
        del self._entries[entry_id]
        logger.debug(
            "Removed %s '%s' (%s) from %s log %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            self.kind,
            self.label,
        )
        return entry

    def find_by_name(self, name: str) -> list[Entry]:
        """Return the entries whose name matches ``name`` (case-insensitive).

        Several entries may share a name, hence the list.
        """
        wanted = name.strip().casefold()
        return [
            entry
            for entry in self._entries.values()
            if entry.name.strip().casefold() == wanted
        ]

    def get_tasks(self, status: TaskStatus | None = None) -> list[Task]:
        """Return the tasks of the log, optionally filtered by status."""
        return [
            entry
            for entry in self._entries.values()
            if isinstance(entry, Task)
            and (status is None or entry.status is status)
        ]

    def pending_tasks(self) -> list[Task]:
        """Return the tasks still to do (status ``TODO``)."""
        return self.get_tasks(TaskStatus.TODO)

    def __contains__(self, entry_id: object) -> bool:
        """Return whether an entry with this ID is in the log."""
        return entry_id in self._entries

    def __iter__(self) -> Iterator[Entry]:
        """Iterate over the entries in insertion order."""
        return iter(self.entries)

    def __len__(self) -> int:
        """Return the number of entries in the log."""
        return len(self._entries)
