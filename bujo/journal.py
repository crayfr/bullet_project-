"""Main facade of the library: the ``BulletJournal`` class."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, time
from typing import TypeVar

from bujo.exceptions import (
    BujoError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidStateTransitionError,
    ValidationError,
)
from bujo.logs import BaseLog, DailyLog, FutureLog, MonthlyLog
from bujo.logs.migration import migrate_task, schedule_task
from bujo.logs.monthly_log import month_start
from bujo.models import (
    Collection,
    Entry,
    Event,
    Index,
    IndexKind,
    Note,
    Signifier,
    Task,
)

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


def _check_date(day: date) -> None:
    """Raise ``InvalidDateError`` and log it if ``day`` is not a date."""
    # datetime hérite de date : on le refuse explicitement.
    if not isinstance(day, date) or isinstance(day, datetime):
        logger.error("Invalid log date: %r.", day)
        raise InvalidDateError(
            f"log_date must be a date (not datetime), got {day!r}."
        )


class BulletJournal:
    """Organize logs and collections and expose the user operations."""

    def __init__(self) -> None:
        """Initialize an empty journal."""
        self._daily_logs: dict[date, DailyLog] = {}
        self._monthly_logs: dict[tuple[int, int], MonthlyLog] = {}
        # Créé au premier besoin, comme les autres logs.
        self._future_log: FutureLog | None = None
        self._collections: dict[str, Collection] = {}
        # Tenu à jour automatiquement à chaque nouveau log ou collection.
        self._index: Index = Index()

    @property
    def daily_logs(self) -> list[DailyLog]:
        """Return the existing daily logs sorted by date."""
        return [self._daily_logs[day] for day in sorted(self._daily_logs)]

    @property
    def monthly_logs(self) -> list[MonthlyLog]:
        """Return the existing monthly logs sorted by month."""
        return [self._monthly_logs[key] for key in sorted(self._monthly_logs)]

    @property
    def collections(self) -> list[Collection]:
        """Return the collections sorted by name."""
        return sorted(
            self._collections.values(),
            key=lambda collection: collection.name.casefold(),
        )

    @property
    def index(self) -> Index:
        """Return the table of contents of the journal.

        It lists every daily log, monthly log and collection, and is
        updated by the journal: do not modify it directly.
        """
        return self._index

    def get_daily_log(self, log_date: date | None = None) -> DailyLog:
        """Return the daily log of ``log_date`` (default: today).

        The log is created on first access.

        Raises:
            InvalidDateError: If ``log_date`` is not a ``date``.
        """
        day = log_date if log_date is not None else date.today()
        _check_date(day)
        if day not in self._daily_logs:
            self._register_daily_log(DailyLog(day))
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
            self._register_monthly_log(monthly_log)
        return self._monthly_logs[key]

    def get_future_log(self) -> FutureLog:
        """Return the future log of the journal.

        The log is created on first access.
        """
        future_log = self._future_log
        if future_log is None:
            future_log = FutureLog()
            self._register_future_log(future_log)
        return future_log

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

    def add_future_task(
        self,
        name: str,
        year: int,
        month: int,
        description: str = "",
    ) -> Task:
        """Create a task planned for a month in the future log.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        with _log_validation_errors("add future task"):
            first_day = month_start(year, month)
        future_log = self.get_future_log()
        with _log_validation_errors("add future task"):
            task = Task(name, description, log_date=first_day)
            return self._add(future_log, task)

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

    def add_signifier(self, entry_id: str, signifier: Signifier) -> Entry:
        """Add a signifier (priority, idea) to an entry and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidSignifierError: If ``signifier`` is not a ``Signifier``.
        """
        entry = self.get_entry(entry_id)
        with _log_validation_errors("add signifier"):
            entry.add_signifier(signifier)
        logger.info(
            "Added signifier %s to '%s' (%s).",
            signifier.name,
            entry.name,
            entry_id,
        )
        return entry

    def remove_signifier(self, entry_id: str, signifier: Signifier) -> Entry:
        """Remove a signifier from an entry, if present, and return it.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidSignifierError: If ``signifier`` is not a ``Signifier``.
        """
        entry = self.get_entry(entry_id)
        with _log_validation_errors("remove signifier"):
            entry.remove_signifier(signifier)
        logger.info(
            "Removed signifier %s from '%s' (%s).",
            signifier.name,
            entry.name,
            entry_id,
        )
        return entry

    def migrate_task(self, entry_id: str, target_date: date) -> Task:
        """Migrate a task to the daily log of another day.

        The original task, from a daily or monthly log, becomes
        ``MIGRATED`` and a new task is created on ``target_date``.

        Returns:
            The new task, which has its own ID.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidDateError: If ``target_date`` is not a date or is
                already the day of the task.
            InvalidStateTransitionError: If the entry is not a task or
                is not ``TODO``.
        """
        _check_date(target_date)
        # Log cible enregistré seulement si la migration réussit.
        target = self._daily_logs.get(target_date, DailyLog(target_date))
        new_task = self._migrate_one(entry_id, target)
        self._register_daily_log(target)
        return new_task

    def migrate_task_to_month(
        self, entry_id: str, year: int, month: int
    ) -> Task:
        """Migrate a task to a monthly log.

        Returns:
            The new task, which has its own ID.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidDateError: If the month is invalid or is already the
                monthly log of the task.
            InvalidStateTransitionError: If the entry is not a task or
                is not ``TODO``.
        """
        with _log_validation_errors("migrate task"):
            target = MonthlyLog(year, month)
        key = (target.year, target.month)
        target = self._monthly_logs.get(key, target)
        new_task = self._migrate_one(entry_id, target)
        self._register_monthly_log(target)
        return new_task

    def schedule_task(self, entry_id: str, year: int, month: int) -> Task:
        """Plan a task for a later month in the future log.

        The original task becomes ``SCHEDULED`` (``<``) and a new task
        is created in the future log under the given month.

        Returns:
            The new task, which has its own ID.

        Raises:
            EntryNotFoundError: If no entry has this ID.
            InvalidDateError: If the month is invalid or is not after
                the month of the task.
            InvalidStateTransitionError: If the entry is not a task or
                is not ``TODO``.
        """
        source = self._find_log(entry_id)
        # Future log enregistré seulement si la planification réussit.
        # "is None" et pas "or" : un log vide est faux (__len__ == 0).
        future_log = (
            self._future_log if self._future_log is not None else FutureLog()
        )
        try:
            new_task = schedule_task(
                source, future_log, entry_id, year, month
            )
        except BujoError as error:
            logger.error("Cannot schedule entry '%s': %s", entry_id, error)
            raise
        self._register_future_log(future_log)
        self._follow_in_collections(entry_id, new_task)
        logger.info(
            "Scheduled task '%s' (%s) from %s to %s (%s).",
            new_task.name,
            entry_id,
            source.label,
            f"{new_task.log_date:%Y-%m}",
            new_task.id,
        )
        return new_task

    def migrate_future_month(self, year: int, month: int) -> list[Task]:
        """Move the pending tasks planned for a month to its monthly log.

        To use when the month starts. The tasks of the future log become
        ``MIGRATED`` and new tasks are created in the monthly log.

        Returns:
            The new tasks, empty if nothing was planned.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        with _log_validation_errors("migrate future month"):
            wanted = MonthlyLog(year, month)
        if self._future_log is None:
            return []
        tasks = [
            task
            for task in self._future_log.pending_tasks()
            if task.log_date == wanted.start_date
        ]
        if not tasks:
            return []
        target = self.get_monthly_log(wanted.year, wanted.month)
        return [self._migrate_one(task.id, target) for task in tasks]

    def migrate_day(self, source_date: date, target_date: date) -> list[Task]:
        """Migrate every pending task of a day to another day.

        Returns:
            The new tasks, empty if nothing was pending.

        Raises:
            InvalidDateError: If a date is invalid or both are the same.
        """
        _check_date(source_date)
        _check_date(target_date)
        if source_date == target_date:
            logger.error("Cannot migrate %s to itself.", source_date)
            raise InvalidDateError("Source and target days are the same.")
        source = self._daily_logs.get(source_date)
        if source is None or not source.pending_tasks():
            return []
        return self._migrate_all(source, self.get_daily_log(target_date))

    def migrate_month(self, year: int, month: int) -> list[Task]:
        """Migrate every pending task of a monthly log to the next month.

        Tasks of the daily logs of the month are not concerned.

        Returns:
            The new tasks, empty if nothing was pending.

        Raises:
            InvalidDateError: If ``year`` and ``month`` are not a valid month.
        """
        with _log_validation_errors("migrate month"):
            wanted = MonthlyLog(year, month)
        source = self._monthly_logs.get((wanted.year, wanted.month))
        if source is None or not source.pending_tasks():
            return []
        return self._migrate_all(
            source, self.get_monthly_log(*source.next_month())
        )

    def create_collection(
        self, name: str, description: str = ""
    ) -> Collection:
        """Create a thematic collection (reading list, project...).

        Raises:
            EmptyNameError: If ``name`` is empty.
        """
        with _log_validation_errors("create collection"):
            collection = Collection(name, description)
        return self.add_collection(collection)

    def add_collection(self, collection: Collection) -> Collection:
        """Add an existing collection, for example one loaded from a file.

        Its entries must already be in the logs of the journal.

        Raises:
            ValidationError: If it is not a ``Collection`` or its ID is
                already used.
            EntryNotFoundError: If one of its entries is not in a log.
        """
        with _log_validation_errors("add collection"):
            if not isinstance(collection, Collection):
                raise ValidationError(
                    f"Expected a Collection, got {type(collection).__name__}."
                )
            if collection.id in self._collections:
                raise ValidationError(
                    f"Collection '{collection.id}' is already in the journal."
                )
        for entry_id in collection.entry_ids:
            # Une collection ne fait que référencer des entrées des logs.
            if self.get_entry(entry_id) is not collection.get_entry(entry_id):
                logger.error(
                    "Entry '%s' of collection '%s' is a different object.",
                    entry_id,
                    collection.name,
                )
                raise ValidationError(
                    f"Entry '{entry_id}' of collection '{collection.name}' "
                    f"is not the one stored in the journal."
                )
        self._collections[collection.id] = collection
        self._index.add_collection(collection)
        logger.info(
            "Added collection '%s' (%s).", collection.name, collection.id
        )
        return collection

    def get_collection(self, collection_id: str) -> Collection:
        """Return the collection with the given ID.

        Raises:
            EntryNotFoundError: If no collection has this ID.
        """
        try:
            return self._collections[collection_id]
        except (KeyError, TypeError):
            logger.error("Collection '%s' not found.", collection_id)
            raise EntryNotFoundError(
                f"No collection with ID '{collection_id}'."
            ) from None

    def delete_collection(self, collection_id: str) -> Collection:
        """Delete a collection and return it.

        Its entries stay in their logs.

        Raises:
            EntryNotFoundError: If no collection has this ID.
        """
        collection = self.get_collection(collection_id)
        del self._collections[collection_id]
        self._index.remove(IndexKind.COLLECTION, collection_id)
        logger.info(
            "Deleted collection '%s' (%s).", collection.name, collection_id
        )
        return collection

    def add_to_collection(self, collection_id: str, entry_id: str) -> Entry:
        """Put an entry of the journal in a collection and return it.

        Raises:
            EntryNotFoundError: If the collection or the entry is unknown.
            ValidationError: If the entry is already in the collection.
        """
        collection = self.get_collection(collection_id)
        entry = self.get_entry(entry_id)
        with _log_validation_errors("add entry to collection"):
            collection.add_entry(entry)
        logger.info(
            "Added %s '%s' (%s) to collection '%s'.",
            entry.entry_type,
            entry.name,
            entry_id,
            collection.name,
        )
        return entry

    def remove_from_collection(
        self, collection_id: str, entry_id: str
    ) -> Entry:
        """Take an entry out of a collection and return it.

        The entry stays in its log.

        Raises:
            EntryNotFoundError: If the collection is unknown or does not
                contain the entry.
        """
        collection = self.get_collection(collection_id)
        try:
            entry = collection.remove_entry(entry_id)
        except EntryNotFoundError as error:
            logger.error("Cannot remove from collection: %s", error)
            raise
        logger.info(
            "Removed %s '%s' (%s) from collection '%s'.",
            entry.entry_type,
            entry.name,
            entry_id,
            collection.name,
        )
        return entry

    def delete_entry(self, entry_id: str) -> Entry:
        """Delete the entry with the given ID and return it.

        The entry is also removed from every collection.

        Raises:
            EntryNotFoundError: If no entry has this ID.
        """
        entry = self._find_log(entry_id).remove_entry(entry_id)
        # Sinon une collection garderait une entrée qui n'existe plus.
        for collection in self._collections.values():
            if entry_id in collection:
                collection.remove_entry(entry_id)
        logger.info(
            "Deleted %s '%s' (%s).", entry.entry_type, entry.name, entry_id
        )
        return entry

    def pending_tasks(self, log_date: date | None = None) -> list[Task]:
        """Return the tasks still to do.

        Args:
            log_date: Restrict to this daily log. If ``None``, return the
                tasks of all daily logs, then of all monthly logs, then
                of the future log.
        """
        if log_date is not None:
            daily_log = self._daily_logs.get(log_date)
            return daily_log.pending_tasks() if daily_log else []
        return [
            task
            for log in self._all_logs()
            for task in log.pending_tasks()
        ]

    def _register_daily_log(self, daily_log: DailyLog) -> None:
        """Store a new daily log and reference it in the index."""
        if daily_log.log_date not in self._daily_logs:
            self._daily_logs[daily_log.log_date] = daily_log
            self._index.add_daily_log(daily_log.log_date)
            logger.debug("Created daily log %s.", daily_log.label)

    def _register_monthly_log(self, monthly_log: MonthlyLog) -> None:
        """Store a new monthly log and reference it in the index."""
        key = (monthly_log.year, monthly_log.month)
        if key not in self._monthly_logs:
            self._monthly_logs[key] = monthly_log
            self._index.add_monthly_log(*key)
            logger.debug("Created monthly log %s.", monthly_log.label)

    def _register_future_log(self, future_log: FutureLog) -> None:
        """Store the future log and reference it in the index."""
        if self._future_log is None:
            self._future_log = future_log
            self._index.add_future_log()
            logger.debug("Created the future log.")

    def _all_logs(self) -> list[BaseLog]:
        """Return every log: daily, then monthly, then the future log."""
        logs: list[BaseLog] = [*self.daily_logs, *self.monthly_logs]
        if self._future_log is not None:
            logs.append(self._future_log)
        return logs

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

    def _migrate_one(self, entry_id: str, target: BaseLog) -> Task:
        """Migrate one task to ``target`` and log the result."""
        source = self._find_log(entry_id)
        try:
            new_task = migrate_task(source, target, entry_id)
        except BujoError as error:
            logger.error("Cannot migrate entry '%s': %s", entry_id, error)
            raise
        self._follow_in_collections(entry_id, new_task)
        logger.info(
            "Migrated task '%s' (%s) from %s to %s (%s).",
            new_task.name,
            entry_id,
            source.label,
            target.label,
            new_task.id,
        )
        return new_task

    def _follow_in_collections(self, entry_id: str, new_task: Task) -> None:
        """Add ``new_task`` to every collection containing ``entry_id``."""
        # La copie suit l'originale dans ses collections (ex. un projet).
        for collection in self._collections.values():
            if entry_id in collection:
                collection.add_entry(new_task)

    def _migrate_all(self, source: BaseLog, target: BaseLog) -> list[Task]:
        """Migrate every pending task of ``source``, in order."""
        return [
            self._migrate_one(task.id, target)
            for task in source.pending_tasks()
        ]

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
