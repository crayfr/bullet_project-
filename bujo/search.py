"""Multi-criteria search engine for Bullet Journal entries."""

import logging
from collections.abc import Iterable
from datetime import date

from bujo.exceptions import InvalidDateError, ValidationError
from bujo.models.entry import Entry, Signifier, validate_signifiers
from bujo.models.event import Event
from bujo.models.note import Note
from bujo.models.task import Task, TaskStatus
from bujo.models.validators import validate_strict_date

# Traces DEBUG uniquement : errors.log reste réservé à la façade BulletJournal.
logger = logging.getLogger(__name__)

_ENTRY_TYPE_MAP: dict[str, type[Entry]] = {
    "task": Task,
    "event": Event,
    "note": Note,
}


def _resolve_entry_type(
    entry_type: type[Entry] | str | None,
) -> type[Entry] | None:
    """Resolve an entry class or canonical type name into a concrete class."""
    if entry_type is None:
        return None
    if isinstance(entry_type, str):
        key = entry_type.strip().casefold()
        if key not in _ENTRY_TYPE_MAP:
            raise ValidationError(
                f"Unknown entry type {entry_type!r}. "
                f"Expected one of {sorted(_ENTRY_TYPE_MAP)}."
            )
        return _ENTRY_TYPE_MAP[key]
    if (
        isinstance(entry_type, type)
        and issubclass(entry_type, Entry)
        and entry_type is not Entry
    ):
        return entry_type
    raise ValidationError(
        "entry_type must be a concrete Entry subclass, a type name, or None."
    )


def _validate_status(status: TaskStatus | None) -> TaskStatus | None:
    """Validate that an optional task status filter is a TaskStatus."""
    if status is not None and not isinstance(status, TaskStatus):
        raise ValidationError(
            f"status must be a TaskStatus instance or None, "
            f"got {type(status).__name__}."
        )
    return status


def _validate_date_bound(
    value: date | None,
    field_name: str,
) -> date | None:
    """Validate an optional date bound, rejecting datetime instances."""
    if value is None:
        return None
    return validate_strict_date(value, field_name)


def _validate_keyword(keyword: str | None) -> str | None:
    """Validate and normalize an optional case-insensitive search keyword."""
    if keyword is None:
        return None
    if not isinstance(keyword, str) or not keyword.strip():
        raise ValidationError(
            "keyword must be a non-empty string or None."
        )
    return keyword.strip().casefold()


def _validate_entries(entries: Iterable[Entry]) -> list[Entry]:
    """Validate that ``entries`` is an iterable of Entry instances."""
    if isinstance(entries, (str, bytes)) or not isinstance(
        entries, Iterable
    ):
        raise ValidationError("entries must be an iterable of Entry objects.")
    validated: list[Entry] = []
    for item in entries:
        if not isinstance(item, Entry):
            raise ValidationError(
                f"Expected Entry instances in entries, got "
                f"{type(item).__name__}."
            )
        validated.append(item)
    return validated


def _matches_entry(
    entry: Entry,
    *,
    target_type: type[Entry] | None,
    status: TaskStatus | None,
    required_signifiers: set[Signifier],
    start_date: date | None,
    end_date: date | None,
    normalized_keyword: str | None,
) -> bool:
    """Return whether ``entry`` satisfies all active search filters."""
    if target_type is not None and not isinstance(entry, target_type):
        return False
    if status is not None and (
        not isinstance(entry, Task) or entry.status is not status
    ):
        return False
    # Choix recommandé : filtrage en ET logique sur signifiers et période
    # uniforme sur entry.log_date pour tous les types d'entrées (logs).
    if required_signifiers and not required_signifiers.issubset(
        entry.signifiers
    ):
        return False
    if start_date is not None and entry.log_date < start_date:
        return False
    if end_date is not None and entry.log_date > end_date:
        return False
    if normalized_keyword is not None:
        in_name = normalized_keyword in entry.name.casefold()
        in_description = normalized_keyword in entry.description.casefold()
        if not (in_name or in_description):
            return False
    return True


def search_entries(
    entries: Iterable[Entry],
    *,
    entry_type: type[Entry] | str | None = None,
    status: TaskStatus | None = None,
    signifiers: Iterable[Signifier] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    keyword: str | None = None,
) -> list[Entry]:
    """Filter entries using combinable Bullet Journal criteria.

    All provided criteria are combined with logical AND while preserving the
    original order of ``entries``.

    Args:
        entries: Iterable of ``Entry`` objects (e.g. a ``DailyLog`` or
            ``Collection``).
        entry_type: Concrete ``Entry`` subclass (``Task``, ``Event``, ``Note``)
            or canonical string (``"task"``, ``"event"``, ``"note"``).
        status: ``TaskStatus`` filter (implicitly restricts to ``Task``).
        signifiers: Iterable of ``Signifier`` values that every matching
            entry must all carry.
        start_date: Inclusive lower bound on ``entry.log_date``.
        end_date: Inclusive upper bound on ``entry.log_date``.
        keyword: Case-insensitive substring matched against ``entry.name`` or
            ``entry.description``.

    Returns:
        List of matching ``Entry`` instances in input order.

    Raises:
        ValidationError: If ``entries``, ``entry_type``, ``status``, or
            ``keyword`` is invalid.
        InvalidSignifierError: If ``signifiers`` contains an invalid value.
        InvalidDateError: If ``start_date`` or ``end_date`` is invalid or
            ``start_date > end_date``.
    """
    validated_entries = _validate_entries(entries)
    target_type = _resolve_entry_type(entry_type)
    validated_status = _validate_status(status)
    required_signifiers = validate_signifiers(signifiers)
    validated_start = _validate_date_bound(start_date, "start_date")
    validated_end = _validate_date_bound(end_date, "end_date")
    if (
        validated_start is not None
        and validated_end is not None
        and validated_start > validated_end
    ):
        raise InvalidDateError("start_date must not be after end_date.")
    normalized_keyword = _validate_keyword(keyword)

    results = [
        entry
        for entry in validated_entries
        if _matches_entry(
            entry,
            target_type=target_type,
            status=validated_status,
            required_signifiers=required_signifiers,
            start_date=validated_start,
            end_date=validated_end,
            normalized_keyword=normalized_keyword,
        )
    ]
    logger.debug(
        "Searched %d entries, returning %d match(es).",
        len(validated_entries),
        len(results),
    )
    return results
