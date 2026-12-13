"""Future log listing the tasks planned for the months to come."""

from datetime import date

from bujo.logs.base_log import BaseLog
from bujo.logs.monthly_log import month_start
from bujo.models import Entry


class FutureLog(BaseLog):
    """Store the entries planned for later months, grouped by month.

    Each entry is filed under the first day of its month, which is its
    ``log_date``. A journal has a single future log.
    """

    @property
    def kind(self) -> str:
        """Return ``future``."""
        return "future"

    @property
    def label(self) -> str:
        """Return ``future``."""
        return "future"

    @property
    def title(self) -> str:
        """Return ``Future Log``."""
        return "Future Log"

    @property
    def start_date(self) -> date:
        """Return ``date.min``: the future log has no lower bound."""
        return date.min

    def covers(self, day: date) -> bool:
        """Return whether ``day`` is the first day of a month."""
        return day.day == 1

    def months(self) -> list[tuple[int, int]]:
        """Return the ``(year, month)`` pairs having entries, in order."""
        return sorted(
            {(entry.log_date.year, entry.log_date.month) for entry in self}
        )

    def entries_for(self, year: int, month: int) -> list[Entry]:
        """Return the entries planned for a month, in insertion order.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        first_day = month_start(year, month)
        return [entry for entry in self if entry.log_date == first_day]

    def by_month(self) -> dict[tuple[int, int], list[Entry]]:
        """Return the entries grouped by month, months in order."""
        return {
            (year, month): self.entries_for(year, month)
            for year, month in self.months()
        }

    def __repr__(self) -> str:
        """Return a debug representation of the log."""
        return f"FutureLog(months={len(self.months())}, entries={len(self)})"
