"""Thematic collection model for grouping Bullet Journal entries."""

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import uuid4

from bujo.exceptions import (
    EmptyNameError,
    EntryNotFoundError,
    ValidationError,
)
from bujo.models.entry import Entry
from bujo.models.task import Task, TaskStatus
from bujo.models.validators import validate_created_at


def _validate_collection_name(name: str) -> str:
    """Validate that a collection name is a non-empty string."""
    if not isinstance(name, str) or not name.strip():
        raise EmptyNameError("Collection name must be a non-empty string.")
    return name


def _validate_collection_description(description: str) -> str:
    """Validate that a collection description is a string."""
    if not isinstance(description, str):
        raise ValidationError("Collection description must be a string.")
    return description


def _validate_collection_id(collection_id: str | None) -> str:
    """Validate an optional collection ID or generate a new UUID4 string."""
    if collection_id is None:
        return str(uuid4())
    if not isinstance(collection_id, str) or not collection_id.strip():
        raise ValidationError("Collection ID must be a non-empty string.")
    return collection_id


class Collection:
    """Represent a thematic Bullet Journal page indexing entries by ID."""

    def __init__(
        self,
        name: str,
        description: str = "",
        collection_id: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        """Initialize a thematic collection with validated metadata.

        Args:
            name: Non-empty title of the collection.
            description: Optional description of the collection.
            collection_id: Optional explicit identifier (UUID4 by default).
            created_at: Optional creation timestamp (now by default).
        """
        self._id: str = _validate_collection_id(collection_id)
        self._name: str = _validate_collection_name(name)
        self._description: str = _validate_collection_description(description)
        self._created_at: datetime = validate_created_at(created_at)
        self._entries: dict[str, Entry] = {}

    @property
    def id(self) -> str:
        """Return the unique identifier of the collection."""
        return self._id

    @property
    def name(self) -> str:
        """Return the title of the collection."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Update the collection name after validating it is non-empty."""
        self._name = _validate_collection_name(value)

    @property
    def description(self) -> str:
        """Return the description of the collection."""
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        """Update the collection description after validation."""
        self._description = _validate_collection_description(value)

    @property
    def created_at(self) -> datetime:
        """Return the creation timestamp of the collection."""
        return self._created_at

    @property
    def entries(self) -> list[Entry]:
        """Return the entries in insertion order."""
        return list(self._entries.values())

    def add_entry(self, entry: Entry) -> Entry:
        """Add an entry of any date to the collection and return it.

        Args:
            entry: Entry instance to attach to the collection.

        Returns:
            The added ``Entry`` instance.

        Raises:
            ValidationError: If ``entry`` is not an ``Entry`` or its ID is
                already present in the collection.
        """
        if not isinstance(entry, Entry):
            raise ValidationError(
                f"Expected an Entry instance, got {type(entry).__name__}."
            )
        if entry.id in self._entries:
            raise ValidationError(
                f"Entry '{entry.id}' is already in collection "
                f"'{self._name}'."
            )
        self._entries[entry.id] = entry
        return entry

    def get_entry(self, entry_id: str) -> Entry:
        """Return the entry with the given ID.

        Args:
            entry_id: Unique identifier of the requested entry.

        Returns:
            The matching ``Entry`` instance.

        Raises:
            EntryNotFoundError: If no entry has this ID in the collection.
        """
        try:
            return self._entries[entry_id]
        except KeyError:
            raise EntryNotFoundError(
                f"No entry with ID '{entry_id}' in collection "
                f"'{self._name}'."
            ) from None

    def remove_entry(self, entry_id: str) -> Entry:
        """Remove the entry with the given ID and return it.

        Args:
            entry_id: Unique identifier of the entry to remove.

        Returns:
            The removed ``Entry`` instance.

        Raises:
            EntryNotFoundError: If no entry has this ID in the collection.
        """
        entry = self.get_entry(entry_id)
        del self._entries[entry_id]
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
        """Return tasks in the collection, optionally filtered by status.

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
        """Return whether an entry with ``entry_id`` is in the collection."""
        return entry_id in self._entries

    def __iter__(self) -> Iterator[Entry]:
        """Iterate over the entries in insertion order."""
        return iter(self.entries)

    def __len__(self) -> int:
        """Return the number of entries in the collection."""
        return len(self._entries)

    def __repr__(self) -> str:
        """Return a debug representation of the collection."""
        return (
            f"Collection(id={self._id!r}, name={self._name!r}, "
            f"entries={len(self)})"
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the collection into a JSON-compatible dictionary.

        Returns:
            A dictionary containing metadata and serialized entries.
        """
        return {
            "id": self._id,
            "name": self._name,
            "description": self._description,
            "created_at": self._created_at.isoformat(),
            "entries": [entry.to_dict() for entry in self._entries.values()],
        }
