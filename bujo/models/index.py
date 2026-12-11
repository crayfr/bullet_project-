"""Journal index model referencing daily, monthly, future logs and pages."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Any

from bujo.exceptions import EntryNotFoundError, ValidationError
from bujo.models.collection import Collection
from bujo.models.validators import (
    validate_non_empty_str,
    validate_strict_date,
    validate_year_month,
)

# Traces DEBUG uniquement : errors.log reste réservé à la façade BulletJournal.
logger = logging.getLogger(__name__)


class IndexKind(Enum):
    """Enumeration of sections referenced in the Bullet Journal index."""

    FUTURE = "future"
    MONTHLY = "monthly"
    DAILY = "daily"
    COLLECTION = "collection"


_KIND_ORDER: dict[IndexKind, int] = {
    IndexKind.FUTURE: 0,
    IndexKind.MONTHLY: 1,
    IndexKind.DAILY: 2,
    IndexKind.COLLECTION: 3,
}


@dataclass(frozen=True)
class IndexItem:
    """Immutable reference to a log or collection in the journal index."""

    kind: IndexKind
    key: str
    title: str

    def to_dict(self) -> dict[str, str]:
        """Serialize the index item into a JSON-compatible dictionary."""
        return {
            "kind": self.kind.value,
            "key": self.key,
            "title": self.title,
        }


def _validate_kind(kind: IndexKind) -> IndexKind:
    """Validate that a value is an IndexKind enum member."""
    if not isinstance(kind, IndexKind):
        raise ValidationError(
            f"Expected an IndexKind instance, got {type(kind).__name__}."
        )
    return kind


def _sort_key(item: IndexItem) -> tuple[int, str, str, str]:
    """Return the canonical sort tuple for an index item."""
    # Choix recommandé (revue PR #8) : les collections ont un UUID aléatoire
    # en clé ; on les trie donc par titre lisible, tandis que les logs restent
    # triés chronologiquement par leur clé ISO (YYYY / YYYY-MM / YYYY-MM-DD).
    if item.kind is IndexKind.COLLECTION:
        return (
            _KIND_ORDER[item.kind],
            item.title.casefold(),
            item.title,
            item.key,
        )
    return (_KIND_ORDER[item.kind], "", "", item.key)


class Index:
    """Table of contents referencing every journal log and collection."""

    def __init__(self) -> None:
        """Initialize an empty Bullet Journal index."""
        self._items: dict[tuple[IndexKind, str], IndexItem] = {}
        # Références directes aux Collection ajoutées via add_collection() :
        # permet de refléter un renommage (collection.name = "...") sans
        # laisser un titre obsolète dans l'index.
        self._collections: dict[str, Collection] = {}

    def register(
        self,
        kind: IndexKind,
        key: str,
        title: str,
    ) -> IndexItem:
        """Register or update an index entry for ``(kind, key)``.

        Args:
            kind: Section category (future, monthly, daily, collection).
            key: Canonical unique key within ``kind``.
            title: Human-readable title displayed in the index.

        Returns:
            The created or updated ``IndexItem``.

        Raises:
            ValidationError: If ``kind`` is not an ``IndexKind``.
            EmptyNameError: If ``key`` or ``title`` is empty or blank.
        """
        validated_kind = _validate_kind(kind)
        validated_key = validate_non_empty_str(key, "Index key")
        validated_title = validate_non_empty_str(title, "Index title")
        if validated_kind is IndexKind.COLLECTION:
            self._collections.pop(validated_key, None)
        item = IndexItem(
            kind=validated_kind,
            key=validated_key,
            title=validated_title,
        )
        self._items[(validated_kind, validated_key)] = item
        logger.debug(
            "Registered index item (%s, %s) -> '%s'.",
            validated_kind.value,
            validated_key,
            validated_title,
        )
        return item

    def add_daily_log(
        self,
        log_date: date,
        title: str | None = None,
    ) -> IndexItem:
        """Add a daily log reference to the index by date.

        Args:
            log_date: Date covered by the daily log.
            title: Optional custom title (defaults to ISO date label).

        Returns:
            The registered ``IndexItem``.

        Raises:
            InvalidDateError: If ``log_date`` is not a strict ``date``.
            EmptyNameError: If an explicit ``title`` is empty or blank.
        """
        validated_date = validate_strict_date(log_date, "log_date")
        key = validated_date.isoformat()
        resolved_title = (
            f"Daily Log — {key}" if title is None else title
        )
        return self.register(IndexKind.DAILY, key, resolved_title)

    def add_monthly_log(
        self,
        year: int,
        month: int,
        title: str | None = None,
    ) -> IndexItem:
        """Add a monthly log reference to the index by year and month.

        Args:
            year: Calendar year between 1 and 9999.
            month: Calendar month between 1 and 12.
            title: Optional custom title (defaults to ``YYYY-MM`` label).

        Returns:
            The registered ``IndexItem``.

        Raises:
            InvalidDateError: If ``year`` or ``month`` is invalid.
            EmptyNameError: If an explicit ``title`` is empty or blank.
        """
        validated_year, validated_month = validate_year_month(year, month)
        key = f"{validated_year:04d}-{validated_month:02d}"
        resolved_title = (
            f"Monthly Log — {key}" if title is None else title
        )
        return self.register(IndexKind.MONTHLY, key, resolved_title)

    def add_future_log(self, title: str = "Future Log") -> IndexItem:
        """Add the Future Log section reference to the index.

        Args:
            title: Display title for the Future Log section.

        Returns:
            The registered ``IndexItem``.

        Raises:
            EmptyNameError: If ``title`` is empty or blank.
        """
        return self.register(IndexKind.FUTURE, "future", title)

    def add_collection(self, collection: Collection) -> IndexItem:
        """Add a thematic ``Collection`` reference to the index.

        Args:
            collection: Collection instance to register by ID and name.

        Returns:
            The registered ``IndexItem``.

        Raises:
            ValidationError: If ``collection`` is not a ``Collection``.
        """
        if not isinstance(collection, Collection):
            raise ValidationError(
                f"Expected a Collection instance, got "
                f"{type(collection).__name__}."
            )
        item = self.register(
            IndexKind.COLLECTION,
            collection.id,
            collection.name,
        )
        self._collections[collection.id] = collection
        return item

    def _resolve_item(self, item: IndexItem) -> IndexItem:
        """Sync a collection index item with its live ``Collection.name``."""
        if item.kind is IndexKind.COLLECTION and item.key in self._collections:
            live_name = self._collections[item.key].name
            if item.title != live_name:
                item = IndexItem(
                    kind=item.kind,
                    key=item.key,
                    title=live_name,
                )
                self._items[(item.kind, item.key)] = item
        return item

    def get(self, kind: IndexKind, key: str) -> IndexItem:
        """Return the index item matching ``(kind, key)``.

        Args:
            kind: Section kind of the item.
            key: Canonical key within ``kind``.

        Returns:
            The matching ``IndexItem``.

        Raises:
            ValidationError: If ``kind`` is not an ``IndexKind``.
            EntryNotFoundError: If no matching item exists in the index.
        """
        validated_kind = _validate_kind(kind)
        try:
            item = self._items[(validated_kind, key)]
        except KeyError:
            raise EntryNotFoundError(
                f"No index item for ({validated_kind.value}, {key!r})."
            ) from None
        return self._resolve_item(item)

    def remove(self, kind: IndexKind, key: str) -> IndexItem:
        """Remove and return the index item matching ``(kind, key)``.

        Args:
            kind: Section kind of the item.
            key: Canonical key within ``kind``.

        Returns:
            The removed ``IndexItem``.

        Raises:
            ValidationError: If ``kind`` is not an ``IndexKind``.
            EntryNotFoundError: If no matching item exists in the index.
        """
        item = self.get(kind, key)
        del self._items[(item.kind, item.key)]
        if item.kind is IndexKind.COLLECTION:
            self._collections.pop(item.key, None)
        logger.debug(
            "Removed index item (%s, %s).",
            item.kind.value,
            item.key,
        )
        return item

    def items(self, kind: IndexKind | None = None) -> list[IndexItem]:
        """Return sorted index items, optionally filtered by ``kind``.

        Args:
            kind: Optional ``IndexKind`` filter.

        Returns:
            Items sorted by section order then title (for collections) or
            chronological key (for logs).

        Raises:
            ValidationError: If ``kind`` is neither ``None`` nor an
                ``IndexKind``.
        """
        if kind is not None:
            validated_kind = _validate_kind(kind)
            selected = [
                self._resolve_item(item)
                for item in self._items.values()
                if item.kind is validated_kind
            ]
        else:
            selected = [
                self._resolve_item(item)
                for item in self._items.values()
            ]
        return sorted(selected, key=_sort_key)

    def __contains__(self, key: object) -> bool:
        """Return whether a ``(kind, key)`` pair is present in the index."""
        return key in self._items

    def __iter__(self) -> Iterator[IndexItem]:
        """Iterate over index items in canonical sorted order."""
        return iter(self.items())

    def __len__(self) -> int:
        """Return the number of items in the index."""
        return len(self._items)

    def __repr__(self) -> str:
        """Return a debug representation of the index."""
        return f"Index(items={len(self)})"

    def to_dict(self) -> dict[str, Any]:
        """Serialize the index into a JSON-compatible dictionary."""
        return {
            "items": [item.to_dict() for item in self.items()],
        }
