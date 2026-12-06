"""Daily log storing the entries of a single day by unique identifier."""

import logging
from collections.abc import Iterator
from datetime import date

from bujo.exceptions import (
    EntryNotFoundError,
    InvalidDateError,
    ValidationError,
)
from bujo.models import Entry, Task, TaskStatus

logger = logging.getLogger(__name__)


class DailyLog:
    """Represent the log of one day, indexing its entries by ID."""

    def __init__(self, log_date: date | None = None) -> None:
        """Initialize an empty daily log for ``log_date`` (default: today)."""
        self._date: date = log_date if log_date is not None else date.today()
        # dict id -> Entry : accès O(1) par ID et ordre d'insertion conservé.
        self._entries: dict[str, Entry] = {}

    @property
    def log_date(self) -> date:
        """Return the day covered by this log."""
        return self._date

    @property
    def entries(self) -> list[Entry]:
        """Return the entries of the day in insertion order."""
        return list(self._entries.values())

    def add_entry(self, entry: Entry) -> Entry:
        """Add an entry to the log and return it.

        Raises:
            InvalidDateError: If ``entry.log_date`` is not this log's date.
            ValidationError: If an entry with the same ID is already there.
        """
        if entry.log_date != self._date:
            raise InvalidDateError(
                f"Entry dated {entry.log_date} cannot be added to the "
                f"daily log of {self._date}."
            )
        if entry.id in self._entries:
            raise ValidationError(
                f"Entry '{entry.id}' is already in the daily log."
            )
        self._entries[entry.id] = entry
        logger.debug(
            "Added %s '%s' (%s) to daily log %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            self._date,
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
                f"No entry with ID '{entry_id}' in daily log {self._date}."
            ) from None

    def remove_entry(self, entry_id: str) -> Entry:
        """Remove the entry with the given ID and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        entry = self.get_entry(entry_id)
        del self._entries[entry_id]
        logger.debug(
            "Removed %s '%s' (%s) from daily log %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            self._date,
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
        """Return the tasks of the day, optionally filtered by status."""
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

    def __repr__(self) -> str:
        """Return a debug representation of the log."""
        return f"DailyLog(log_date={self._date!r}, entries={len(self)})"
