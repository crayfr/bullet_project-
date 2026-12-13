"""Monthly log storing the tasks and events of a single month."""

from calendar import monthrange
from collections.abc import Iterable
from datetime import date

from bujo.exceptions import InvalidDateError
from bujo.logs.base_log import BaseLog
from bujo.models import Entry, Event


def month_start(year: int, month: int) -> date:
    """Return the first day of a month.

    Raises:
        InvalidDateError: If ``year`` and ``month`` are not a valid month.
    """
    try:
        # bool hérite d'int : sans ce test, True serait accepté comme 1.
        if isinstance(year, bool) or isinstance(month, bool):
            raise TypeError("booleans are not valid year or month")
        return date(year, month, 1)
    except (TypeError, ValueError, OverflowError) as error:
        raise InvalidDateError(
            f"Invalid month: year={year!r}, month={month!r}."
        ) from error


class MonthlyLog(BaseLog):
    """Represent the log of one month: its entries and its calendar."""

    def __init__(self, year: int, month: int) -> None:
        """Initialize an empty monthly log.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        super().__init__()
        self._first_day: date = month_start(year, month)

    @property
    def year(self) -> int:
        """Return the year of the log."""
        return self._first_day.year

    @property
    def month(self) -> int:
        """Return the month of the log, from 1 to 12."""
        return self._first_day.month

    @property
    def kind(self) -> str:
        """Return ``monthly``."""
        return "monthly"

    @property
    def label(self) -> str:
        """Return the month as ``YYYY-MM``."""
        return f"{self.year:04d}-{self.month:02d}"

    @property
    def start_date(self) -> date:
        """Return the first day of the month."""
        return self._first_day

    @property
    def days(self) -> list[date]:
        """Return every day of the month in order."""
        _, day_count = monthrange(self.year, self.month)
        return [
            self._first_day.replace(day=number)
            for number in range(1, day_count + 1)
        ]

    def covers(self, day: date) -> bool:
        """Return whether ``day`` belongs to the month of this log."""
        return (day.year, day.month) == (self.year, self.month)

    def next_month(self) -> tuple[int, int]:
        """Return the ``(year, month)`` pair following this log."""
        if self.month == 12:
            return self.year + 1, 1
        return self.year, self.month + 1

    def build_calendar(
        self, entries: Iterable[Entry] | None = None
    ) -> dict[date, list[Event]]:
        """Return the events of the month grouped by day.

        Args:
            entries: Entries to look for events in, which may come from
                other logs. Defaults to the entries of this log.

        Returns:
            One key per day of the month, including days without event.
            Events of a day are sorted by time, those without time first.
        """
        calendar: dict[date, list[Event]] = {day: [] for day in self.days}
        for entry in self.entries if entries is None else entries:
            # event_date (jour de l'événement), pas log_date (jour de saisie).
            if isinstance(entry, Event) and entry.event_date in calendar:
                calendar[entry.event_date].append(entry)
        for events in calendar.values():
            events.sort(
                key=lambda event: (
                    event.event_time.isoformat() if event.event_time else ""
                )
            )
        return calendar

    def __repr__(self) -> str:
        """Return a debug representation of the log."""
        return (
            f"MonthlyLog(year={self.year}, month={self.month}, "
            f"entries={len(self)})"
        )
