"""Journal index model referencing daily, monthly, future logs and pages."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any

from bujo.exceptions import (
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    ValidationError,
)
from bujo.models.collection import Collection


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


def _validate_non_empty_text(value: str, field_name: str) -> str:
    """Validate that a text field is a non-empty string."""
    if not isinstance(value, str) or not value.strip():
        raise EmptyNameError(
            f"Index {field_name} must be a non-empty string."
        )
    return value


def _validate_strict_date(value: date) -> date:
    """Validate that a value is a strict date (excluding datetime)."""
    if not isinstance(value, date) or isinstance(value, datetime):
        raise InvalidDateError(
            "log_date must be a date instance (not datetime)."
        )
    return value


def _validate_year_month(year: int, month: int) -> tuple[int, int]:
    """Validate year and month integers for a monthly log key."""
    if isinstance(year, bool) or not isinstance(year, int):
        raise InvalidDateError("Year must be an integer.")
    if isinstance(month, bool) or not isinstance(month, int):
        raise InvalidDateError("Month must be an integer.")
    if not 1 <= year <= 9999:
        raise InvalidDateError("Year must be between 1 and 9999.")
    if not 1 <= month <= 12:
        raise InvalidDateError("Month must be between 1 and 12.")
    return year, month


class Index:
    """Table of contents referencing every journal log and collection."""

    def __init__(self) -> None:
        """Initialize an empty Bullet Journal index."""
        self._items: dict[tuple[IndexKind, str], IndexItem] = {}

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
        validated_key = _validate_non_empty_text(key, "key")
        validated_title = _validate_non_empty_text(title, "title")
        item = IndexItem(
            kind=validated_kind,
            key=validated_key,
            title=validated_title,
        )
        self._items[(validated_kind, validated_key)] = item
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
        validated_date = _validate_strict_date(log_date)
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
        validated_year, validated_month = _validate_year_month(year, month)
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
        return self.register(
            IndexKind.COLLECTION,
            collection.id,
            collection.name,
        )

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
            return self._items[(validated_kind, key)]
        except KeyError:
            raise EntryNotFoundError(
                f"No index item for ({validated_kind.value}, {key!r})."
            ) from None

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
        return item

    def items(self, kind: IndexKind | None = None) -> list[IndexItem]:
        """Return sorted index items, optionally filtered by ``kind``.

        Args:
            kind: Optional ``IndexKind`` filter.

        Returns:
            Items sorted by section order then key.

        Raises:
            ValidationError: If ``kind`` is neither ``None`` nor an
                ``IndexKind``.
        """
        if kind is not None:
            validated_kind = _validate_kind(kind)
            selected = [
                item
                for item in self._items.values()
                if item.kind is validated_kind
            ]
        else:
            selected = list(self._items.values())
        return sorted(
            selected,
            key=lambda item: (_KIND_ORDER[item.kind], item.key),
        )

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
