"""Abstract container base class for ID-indexed Bullet Journal entries."""

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterator

from bujo.exceptions import EntryNotFoundError, ValidationError
from bujo.models.entry import Entry
from bujo.models.task import Task, TaskStatus

logger = logging.getLogger(__name__)


# Choix recommandé : EntryContainer factorise le stockage par ID pour les
# pages libres du Pôle A (Collection) tout en laissant bujo/logs/BaseLog
# (logs liés à une période calendaire, Pôle B) intact sans conflit Git.
class EntryContainer(ABC):
    """Abstract base class storing ``Entry`` objects indexed by ID."""

    def __init__(self) -> None:
        """Initialize an empty ordered entry container."""
        self._entries: dict[str, Entry] = {}

    @property
    @abstractmethod
    def container_label(self) -> str:
        """Return a readable label describing this container in logs/errors."""

    @property
    def entries(self) -> list[Entry]:
        """Return the entries in insertion order."""
        return list(self._entries.values())

    @property
    def entry_ids(self) -> list[str]:
        """Return the ordered list of entry IDs stored in this container."""
        return list(self._entries.keys())

    def add_entry(self, entry: Entry) -> Entry:
        """Add an entry to the container and return it.

        Args:
            entry: Entry instance to store.

        Returns:
            The added ``Entry`` instance.

        Raises:
            ValidationError: If ``entry`` is not an ``Entry`` or its ID is
                already present.
        """
        if not isinstance(entry, Entry):
            raise ValidationError(
                f"Expected an Entry instance, got {type(entry).__name__}."
            )
        if entry.id in self._entries:
            raise ValidationError(
                f"Entry '{entry.id}' is already in {self.container_label}."
            )
        self._entries[entry.id] = entry
        # Traces DEBUG uniquement : errors.log reste réservé à BulletJournal.
        logger.debug(
            "Added %s '%s' (%s) to %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            self.container_label,
        )
        return entry

    def get_entry(self, entry_id: str) -> Entry:
        """Return the entry with the given ID.

        Args:
            entry_id: Unique identifier of the requested entry.

        Returns:
            The matching ``Entry`` instance.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        try:
            return self._entries[entry_id]
        except KeyError:
            raise EntryNotFoundError(
                f"No entry with ID '{entry_id}' in {self.container_label}."
            ) from None

    def remove_entry(self, entry_id: str) -> Entry:
        """Remove the entry with the given ID and return it.

        Args:
            entry_id: Unique identifier of the entry to remove.

        Returns:
            The removed ``Entry`` instance.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        entry = self.get_entry(entry_id)
        del self._entries[entry_id]
        logger.debug(
            "Removed %s '%s' (%s) from %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            self.container_label,
        )
        return entry

    def find_by_name(self, name: str) -> list[Entry]:
        """Return entries whose name matches ``name`` (case-insensitive).

        Args:
            name: Entry name to look up.

        Returns:
            List of matching entries in insertion order.

        Raises:
            ValidationError: If ``name`` is not a string.
        """
        if not isinstance(name, str):
            raise ValidationError("Search name must be a string.")
        wanted = name.strip().casefold()
        return [
            entry
            for entry in self._entries.values()
            if entry.name.strip().casefold() == wanted
        ]

    def get_tasks(self, status: TaskStatus | None = None) -> list[Task]:
        """Return tasks in the container, optionally filtered by status.

        Args:
            status: Optional ``TaskStatus`` filter.

        Returns:
            List of matching ``Task`` instances.

        Raises:
            ValidationError: If ``status`` is neither ``None`` nor a
                ``TaskStatus``.
        """
        if status is not None and not isinstance(status, TaskStatus):
            raise ValidationError(
                f"Expected a TaskStatus or None, got {type(status).__name__}."
            )
        return [
            entry
            for entry in self._entries.values()
            if isinstance(entry, Task)
            and (status is None or entry.status is status)
        ]

    def __contains__(self, entry_id: object) -> bool:
        """Return whether an entry with ``entry_id`` is stored."""
        return entry_id in self._entries

    def __iter__(self) -> Iterator[Entry]:
        """Iterate over stored entries in insertion order."""
        return iter(self.entries)

    def __len__(self) -> int:
        """Return the number of stored entries."""
        return len(self._entries)
