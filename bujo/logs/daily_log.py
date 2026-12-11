"""Daily log storing the entries of a single day by unique identifier."""

from datetime import date

from bujo.logs.base_log import BaseLog


class DailyLog(BaseLog):
    """Represent the log of one day, indexing its entries by ID."""

    def __init__(self, log_date: date | None = None) -> None:
        """Initialize an empty daily log for ``log_date`` (default: today)."""
        super().__init__()
        self._date: date = log_date if log_date is not None else date.today()

    @property
    def log_date(self) -> date:
        """Return the day covered by this log."""
        return self._date

    @property
    def kind(self) -> str:
        """Return ``daily``."""
        return "daily"

    @property
    def label(self) -> str:
        """Return the day in ISO format (``YYYY-MM-DD``)."""
        return self._date.isoformat()

    @property
    def start_date(self) -> date:
        """Return the day covered by this log."""
        return self._date

    def covers(self, day: date) -> bool:
        """Return whether ``day`` is the day of this log."""
        return day == self._date

    def __repr__(self) -> str:
        """Return a debug representation of the log."""
        return f"DailyLog(log_date={self._date!r}, entries={len(self)})"
