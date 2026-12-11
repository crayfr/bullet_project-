"""Main facade of the library: the ``BulletJournal`` class."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, time
from typing import TypeVar

from bujo.exceptions import (
    EntryNotFoundError,
    InvalidDateError,
    InvalidStateTransitionError,
    ValidationError,
)
from bujo.logs import BaseLog, DailyLog, MonthlyLog
from bujo.models import Entry, Event, Note, Task

logger = logging.getLogger(__name__)

EntryT = TypeVar("EntryT", bound=Entry)


@contextmanager
def _log_validation_errors(action: str) -> Iterator[None]:
    """Log at ERROR level any ``ValidationError`` raised, then re-raise it.

    Args:
        action: Short description of the attempted action, for the log.
    """
    try:
        yield
    except ValidationError as error:
        logger.error("Cannot %s: %s", action, error)
        raise


class BulletJournal:
    """Organize daily and monthly logs and expose the user operations."""

    def __init__(self) -> None:
        """Initialize an empty journal."""
        self._daily_logs: dict[date, DailyLog] = {}
        self._monthly_logs: dict[tuple[int, int], MonthlyLog] = {}

    @property
    def daily_logs(self) -> list[DailyLog]:
        """Return the existing daily logs sorted by date."""
        return [self._daily_logs[day] for day in sorted(self._daily_logs)]

    @property
    def monthly_logs(self) -> list[MonthlyLog]:
        """Return the existing monthly logs sorted by month."""
        return [self._monthly_logs[key] for key in sorted(self._monthly_logs)]

    def get_daily_log(self, log_date: date | None = None) -> DailyLog:
        """Return the daily log of ``log_date`` (default: today).

        The log is created on first access.

        Raises:
            InvalidDateError: If ``log_date`` is not a ``date``.
        """
        # datetime hérite de date : on le refuse explicitement.
        if log_date is not None and (
            not isinstance(log_date, date) or isinstance(log_date, datetime)
        ):
            logger.error("Invalid log date: %r.", log_date)
            raise InvalidDateError(
                f"log_date must be a date (not datetime), got {log_date!r}."
            )
        day = log_date if log_date is not None else date.today()
        if day not in self._daily_logs:
            self._daily_logs[day] = DailyLog(day)
            logger.debug("Created daily log %s.", day)
        return self._daily_logs[day]

    def get_monthly_log(self, year: int, month: int) -> MonthlyLog:
        """Return the monthly log of the given month.

        The log is created on first access.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        with _log_validation_errors("open monthly log"):
            monthly_log = MonthlyLog(year, month)
        key = (monthly_log.year, monthly_log.month)
        if key not in self._monthly_logs:
            self._monthly_logs[key] = monthly_log
            logger.debug("Created monthly log %s.", monthly_log.label)
        return self._monthly_logs[key]

    def add_task(
        self,
        name: str,
        description: str = "",
        log_date: date | None = None,
    ) -> Task:
        """Create a task in the daily log of ``log_date`` and return it."""
        daily_log = self.get_daily_log(log_date)
        with _log_validation_errors("add task"):
            task = Task(name, description, log_date=daily_log.log_date)
            return self._add(daily_log, task)

    def add_event(
        self,
        name: str,
        event_date: date,
        description: str = "",
        event_time: time | None = None,
        log_date: date | None = None,
    ) -> Event:
        """Create an event in the daily log of ``log_date`` and return it.

        ``log_date`` is the day the event is written down, which may
        differ from ``event_date``, the day it takes place.
        """
        daily_log = self.get_daily_log(log_date)
        with _log_validation_errors("add event"):
            event = Event(
                name,
                event_date,
                description,
                event_time=event_time,
                log_date=daily_log.log_date,
            )
            return self._add(daily_log, event)

    def add_note(
        self,
        name: str,
        description: str = "",
        log_date: date | None = None,
    ) -> Note:
        """Create a note in the daily log of ``log_date`` and return it."""
        daily_log = self.get_daily_log(log_date)
        with _log_validation_errors("add note"):
            note = Note(name, description, log_date=daily_log.log_date)
            return self._add(daily_log, note)

    def add_monthly_task(
        self,
        name: str,
        year: int,
        month: int,
        description: str = "",
    ) -> Task:
        """Create a task in a monthly log and return it.

        Use it for a task to do during the month, without a precise day.
        Its ``log_date`` is the first day of the month.
        """
        monthly_log = self.get_monthly_log(year, month)
        with _log_validation_errors("add monthly task"):
            task = Task(name, description, log_date=monthly_log.start_date)
            return self._add(monthly_log, task)

    def get_month_calendar(
        self, year: int, month: int
    ) -> dict[date, list[Event]]:
        """Return the events of a month grouped by day.

        Events are found by ``event_date`` in every log of the journal,
        whatever the day they were written down.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        with _log_validation_errors("build calendar"):
            monthly_log = MonthlyLog(year, month)
        return monthly_log.build_calendar(
            entry for log in self._all_logs() for entry in log
        )

    def get_entry(self, entry_id: str) -> Entry:
        """Return the entry with the given ID from any log.

        Raises:
            EntryNotFoundError: If no log contains this ID.
        """
        return self._find_log(entry_id).get_entry(entry_id)

    def complete_task(self, entry_id: str) -> Task:
        """Mark the task with the given ID as done and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidStateTransitionError: If the entry is not a task or
                its status does not allow completion.
        """
        return self._change_task_status(entry_id, "complete", "Completed")

    def cancel_task(self, entry_id: str) -> Task:
        """Mark the task with the given ID as cancelled and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidStateTransitionError: If the entry is not a task or
                its status does not allow cancellation.
        """
        return self._change_task_status(entry_id, "cancel", "Cancelled")

    def reopen_task(self, entry_id: str) -> Task:
        """Set a completed task back to ``TODO`` and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidStateTransitionError: If the entry is not a task or
                is not ``DONE``.
        """
        return self._change_task_status(entry_id, "reopen", "Reopened")

    def delete_entry(self, entry_id: str) -> Entry:
        """Delete the entry with the given ID and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        entry = self._find_log(entry_id).remove_entry(entry_id)
        logger.info(
            "Deleted %s '%s' (%s).", entry.entry_type, entry.name, entry_id
        )
        return entry

    def pending_tasks(self, log_date: date | None = None) -> list[Task]:
        """Return the tasks still to do.

        Args:
            log_date: Restrict to this daily log. If ``None``, return the
                tasks of all daily logs, then of all monthly logs.
        """
        if log_date is not None:
            daily_log = self._daily_logs.get(log_date)
            return daily_log.pending_tasks() if daily_log else []
        return [
            task
            for log in self._all_logs()
            for task in log.pending_tasks()
        ]

    def _all_logs(self) -> list[BaseLog]:
        """Return every log: daily logs first, then monthly logs."""
        return [*self.daily_logs, *self.monthly_logs]

    def _add(self, log: BaseLog, entry: EntryT) -> EntryT:
        """Add ``entry`` to ``log`` and log the user action."""
        log.add_entry(entry)
        logger.info(
            "Added %s '%s' (%s) on %s.",
            entry.entry_type,
            entry.name,
            entry.id,
            log.label,
        )
        return entry

    def _change_task_status(
        self, entry_id: str, action: str, past_tense: str
    ) -> Task:
        """Apply the ``Task`` method named ``action`` and log the result.

        Args:
            entry_id: ID of the task to update.
            action: Name of the ``Task`` method to call (``complete``...).
            past_tense: Verb used in the success log message.

        Returns:
            The updated task.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidStateTransitionError: If the entry is not a task or
                the transition is forbidden.
        """
        entry = self.get_entry(entry_id)
        if not isinstance(entry, Task):
            logger.error(
                "Cannot %s %s '%s' (%s): not a task.",
                action,
                entry.entry_type,
                entry.name,
                entry_id,
            )
            raise InvalidStateTransitionError(
                f"Entry '{entry_id}' is a {entry.entry_type}, not a task."
            )
        try:
            # Les règles de transition sont dans Task (Pôle A).
            getattr(entry, action)()
        except InvalidStateTransitionError:
            logger.error(
                "Cannot %s task '%s' (%s) from status %s.",
                action,
                entry.name,
                entry_id,
                entry.status.name,
            )
            raise
        logger.info("%s task '%s' (%s).", past_tense, entry.name, entry_id)
        return entry

    def _find_log(self, entry_id: str) -> BaseLog:
        """Return the log containing ``entry_id``.

        Raises:
            EntryNotFoundError: If no log contains this ID.
        """
        for log in self._all_logs():
            if entry_id in log:
                return log
        logger.error("Entry '%s' not found in the journal.", entry_id)
        raise EntryNotFoundError(f"No entry with ID '{entry_id}'.")
