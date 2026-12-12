"""Event entry model associated with a specific date and optional time."""

from collections.abc import Iterable
from datetime import date, datetime, time
from typing import Any

from bujo.models.entry import Entry, Signifier
from bujo.models.validators import validate_optional_time, validate_strict_date


class Event(Entry):
    """Represent a dated Bullet Journal event with an optional time."""

    def __init__(
        self,
        name: str,
        event_date: date,
        description: str = "",
        event_time: time | None = None,
        log_date: date | None = None,
        category: str | None = None,
        signifiers: Iterable[Signifier] | None = None,
        entry_id: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        """Initialize an event entry with its date and optional time."""
        validated_event_date = validate_strict_date(event_date, "event_date")
        validated_event_time = validate_optional_time(
            event_time, "event_time"
        )
        super().__init__(
            name=name,
            description=description,
            log_date=(
                log_date if log_date is not None else validated_event_date
            ),
            category=category,
            signifiers=signifiers,
            entry_id=entry_id,
            created_at=created_at,
        )
        self._event_date: date = validated_event_date
        self._event_time: time | None = validated_event_time

    @property
    def event_date(self) -> date:
        """Return the date on which the event takes place."""
        return self._event_date

    @property
    def event_time(self) -> time | None:
        """Return the optional time at which the event takes place."""
        return self._event_time

    @property
    def symbol(self) -> str:
        """Return the Rapid Logging symbol for an event."""
        return "○"

    @property
    def entry_type(self) -> str:
        """Return the canonical type identifier for an event."""
        return "event"

    def to_dict(self) -> dict[str, Any]:
        """Serialize the event into a JSON-compatible dictionary."""
        data = super().to_dict()
        data["event_date"] = self._event_date.isoformat()
        data["event_time"] = (
            self._event_time.isoformat()
            if self._event_time is not None
            else None
        )
        return data
