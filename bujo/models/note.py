"""Note entry model for free-form facts, ideas, and observations."""

from collections.abc import Iterable
from datetime import date, datetime

from bujo.models.entry import Entry, Signifier


class Note(Entry):
    """Represent a free-form Bullet Journal note entry."""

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
        """Initialize a note entry."""
        super().__init__(
            name=name,
            description=description,
            log_date=log_date,
            category=category,
            signifiers=signifiers,
            entry_id=entry_id,
            created_at=created_at,
        )

    @property
    def symbol(self) -> str:
        """Return the Rapid Logging symbol for a note."""
        return "–"

    @property
    def entry_type(self) -> str:
        """Return the canonical type identifier for a note."""
        return "note"
