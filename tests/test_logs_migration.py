"""Unit tests for logging configuration, daily logs and the journal."""

import logging
from collections.abc import Iterator
from datetime import date, datetime, time
from pathlib import Path

import pytest

from bujo.exceptions import (
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidSignifierError,
    InvalidStateTransitionError,
    ValidationError,
)
from bujo.journal import BulletJournal
from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    LOGGER_NAME,
    reset_logging,
    setup_logging,
)
from bujo.logs import DailyLog, FutureLog, MonthlyLog
from bujo.logs.migration import migrate_task, schedule_task
from bujo.models import (
    Collection,
    Event,
    IndexKind,
    Note,
    Signifier,
    Task,
    TaskStatus,
)


@pytest.fixture
def log_dir(tmp_path: Path) -> Iterator[Path]:
    """Provide a temporary log directory and clean handlers afterwards."""
    directory = tmp_path / "logs"
    yield directory
    reset_logging()


def _read(path: Path) -> str:
    """Return the UTF-8 content of a log file."""
    return path.read_text(encoding="utf-8")


def _own_handlers() -> list[logging.Handler]:
    """Return the file handlers currently attached to the bujo logger."""
    return [
        handler
        for handler in logging.getLogger(LOGGER_NAME).handlers
        if isinstance(handler, logging.FileHandler)
    ]


class TestSetupLogging:
    """Tests for ``setup_logging`` and ``reset_logging``."""

    def test_creates_directory_and_files(self, log_dir: Path) -> None:
        """The directory and both log files are created."""
        setup_logging(log_dir)
        assert (log_dir / DEBUG_LOG_FILENAME).is_file()
        assert (log_dir / ERROR_LOG_FILENAME).is_file()

    def test_returns_bujo_logger(self, log_dir: Path) -> None:
        """The returned logger is the package root logger."""
        logger = setup_logging(log_dir)
        assert logger.name == LOGGER_NAME
        assert logger.level == logging.DEBUG

    def test_debug_and_info_only_in_debug_log(self, log_dir: Path) -> None:
        """DEBUG and INFO records go to debug.log but not errors.log."""
        logger = setup_logging(log_dir)
        logger.debug("debug-message")
        logger.info("info-message")
        debug_content = _read(log_dir / DEBUG_LOG_FILENAME)
        error_content = _read(log_dir / ERROR_LOG_FILENAME)
        assert "debug-message" in debug_content
        assert "info-message" in debug_content
        assert "info-message" not in error_content
        assert "debug-message" not in error_content

    def test_warning_not_in_error_log(self, log_dir: Path) -> None:
        """WARNING is below the error handler threshold."""
        logger = setup_logging(log_dir)
        logger.warning("warning-message")
        assert "warning-message" in _read(log_dir / DEBUG_LOG_FILENAME)
        assert "warning-message" not in _read(log_dir / ERROR_LOG_FILENAME)

    @pytest.mark.parametrize("level", [logging.ERROR, logging.CRITICAL])
    def test_error_and_critical_in_both(
        self, log_dir: Path, level: int
    ) -> None:
        """ERROR and CRITICAL records are written to both files."""
        logger = setup_logging(log_dir)
        logger.log(level, "serious-message")
        assert "serious-message" in _read(log_dir / DEBUG_LOG_FILENAME)
        assert "serious-message" in _read(log_dir / ERROR_LOG_FILENAME)

    def test_child_module_logger_propagates(self, log_dir: Path) -> None:
        """A module logger such as ``bujo.journal`` reaches the files."""
        setup_logging(log_dir)
        logging.getLogger("bujo.journal").error("child-message")
        assert "bujo.journal" in _read(log_dir / ERROR_LOG_FILENAME)

    def test_is_idempotent(self, log_dir: Path) -> None:
        """Calling setup twice keeps two handlers and writes once."""
        setup_logging(log_dir)
        logger = setup_logging(log_dir)
        assert len(_own_handlers()) == 2
        logger.error("unique-message")
        for filename in (DEBUG_LOG_FILENAME, ERROR_LOG_FILENAME):
            assert _read(log_dir / filename).count("unique-message") == 1

    def test_second_call_redirects(
        self, log_dir: Path, tmp_path: Path
    ) -> None:
        """A second call with another directory redirects the logs."""
        setup_logging(log_dir)
        other_dir = tmp_path / "other"
        logger = setup_logging(other_dir)
        logger.info("redirected-message")
        assert len(_own_handlers()) == 2
        assert "redirected-message" in _read(other_dir / DEBUG_LOG_FILENAME)
        assert "redirected-message" not in _read(log_dir / DEBUG_LOG_FILENAME)

    def test_accepts_string_path(self, log_dir: Path) -> None:
        """The log directory can be given as a string."""
        setup_logging(str(log_dir))
        assert (log_dir / DEBUG_LOG_FILENAME).is_file()

    def test_reset_removes_only_own_handlers(self, log_dir: Path) -> None:
        """Handlers added by the application are kept by reset."""
        logger = setup_logging(log_dir)
        foreign = logging.NullHandler()
        logger.addHandler(foreign)
        try:
            reset_logging()
            assert _own_handlers() == []
            assert foreign in logger.handlers
        finally:
            logger.removeHandler(foreign)

    def test_reset_without_setup_is_noop(self) -> None:
        """Resetting when nothing is configured does not fail."""
        reset_logging()
        assert _own_handlers() == []


DAY: date = date(2026, 12, 7)
OTHER_DAY: date = date(2026, 12, 8)


@pytest.fixture
def daily_log() -> DailyLog:
    """Provide an empty daily log for ``DAY``."""
    return DailyLog(DAY)


@pytest.fixture
def journal() -> BulletJournal:
    """Provide an empty journal."""
    return BulletJournal()


class TestDailyLog:
    """Tests for ``DailyLog``."""

    def test_defaults_to_today(self) -> None:
        """Without a date, the log covers today."""
        assert DailyLog().log_date == date.today()

    def test_starts_empty(self, daily_log: DailyLog) -> None:
        """A new log has no entries."""
        assert len(daily_log) == 0
        assert daily_log.entries == []

    def test_add_and_get_by_id(self, daily_log: DailyLog) -> None:
        """An added entry can be retrieved by its ID."""
        task = daily_log.add_entry(Task("Write tests", log_date=DAY))
        assert daily_log.get_entry(task.id) is task
        assert task.id in daily_log
        assert len(daily_log) == 1

    def test_keeps_insertion_order(self, daily_log: DailyLog) -> None:
        """Entries are listed and iterated in insertion order."""
        task = daily_log.add_entry(Task("A", log_date=DAY))
        note = daily_log.add_entry(Note("B", log_date=DAY))
        assert daily_log.entries == [task, note]
        assert list(daily_log) == [task, note]

    def test_rejects_duplicate_id(self, daily_log: DailyLog) -> None:
        """The same entry cannot be added twice."""
        task = daily_log.add_entry(Task("A", log_date=DAY))
        with pytest.raises(ValidationError):
            daily_log.add_entry(task)

    def test_rejects_other_date(self, daily_log: DailyLog) -> None:
        """An entry dated for another day is rejected."""
        with pytest.raises(InvalidDateError):
            daily_log.add_entry(Task("A", log_date=OTHER_DAY))

    def test_get_unknown_id_raises(self, daily_log: DailyLog) -> None:
        """Looking up an unknown ID raises ``EntryNotFoundError``."""
        with pytest.raises(EntryNotFoundError):
            daily_log.get_entry("missing")

    def test_remove_entry(self, daily_log: DailyLog) -> None:
        """A removed entry is returned and no longer in the log."""
        task = daily_log.add_entry(Task("A", log_date=DAY))
        assert daily_log.remove_entry(task.id) is task
        assert task.id not in daily_log

    def test_remove_unknown_id_raises(self, daily_log: DailyLog) -> None:
        """Removing an unknown ID raises ``EntryNotFoundError``."""
        with pytest.raises(EntryNotFoundError):
            daily_log.remove_entry("missing")

    def test_find_by_name(self, daily_log: DailyLog) -> None:
        """Name search is case-insensitive and returns all matches."""
        first = daily_log.add_entry(Task("Read", log_date=DAY))
        second = daily_log.add_entry(Note(" read ", log_date=DAY))
        daily_log.add_entry(Task("Write", log_date=DAY))
        assert daily_log.find_by_name("READ") == [first, second]
        assert daily_log.find_by_name("unknown") == []

    def test_get_tasks_filters(self, daily_log: DailyLog) -> None:
        """Only tasks are returned, optionally filtered by status."""
        todo = daily_log.add_entry(Task("A", log_date=DAY))
        done = daily_log.add_entry(
            Task("B", status=TaskStatus.DONE, log_date=DAY)
        )
        daily_log.add_entry(Note("C", log_date=DAY))
        daily_log.add_entry(Event("D", event_date=DAY))
        assert daily_log.get_tasks() == [todo, done]
        assert daily_log.get_tasks(TaskStatus.DONE) == [done]
        assert daily_log.pending_tasks() == [todo]

    def test_repr(self, daily_log: DailyLog) -> None:
        """The representation shows the date and entry count."""
        assert repr(daily_log) == (
            "DailyLog(log_date=datetime.date(2026, 12, 7), entries=0)"
        )


class TestBulletJournal:
    """Tests for ``BulletJournal``."""

    def test_add_task_defaults_to_today(self, journal: BulletJournal) -> None:
        """A task without date goes to today's log."""
        task = journal.add_task("Write tests", "Cover the journal")
        assert isinstance(task, Task)
        assert task.status is TaskStatus.TODO
        assert task.description == "Cover the journal"
        assert task.log_date == date.today()
        assert journal.get_daily_log().get_entry(task.id) is task

    def test_add_event(self, journal: BulletJournal) -> None:
        """An event is logged on ``log_date`` and keeps its own date."""
        event = journal.add_event(
            "Review", OTHER_DAY, event_time=time(18, 30), log_date=DAY
        )
        assert isinstance(event, Event)
        assert event.log_date == DAY
        assert event.event_date == OTHER_DAY
        assert event.event_time == time(18, 30)
        assert event.id in journal.get_daily_log(DAY)

    def test_add_note(self, journal: BulletJournal) -> None:
        """A note is added to the requested day."""
        note = journal.add_note("PEP 8", log_date=DAY)
        assert isinstance(note, Note)
        assert journal.get_entry(note.id) is note

    def test_daily_log_created_once(self, journal: BulletJournal) -> None:
        """The same daily log is returned for the same date."""
        assert journal.get_daily_log(DAY) is journal.get_daily_log(DAY)

    def test_daily_logs_sorted(self, journal: BulletJournal) -> None:
        """Daily logs are listed by date."""
        journal.add_note("Later", log_date=OTHER_DAY)
        journal.add_note("Earlier", log_date=DAY)
        days = [log.log_date for log in journal.daily_logs]
        assert days == [DAY, OTHER_DAY]

    def test_get_unknown_entry_raises(self, journal: BulletJournal) -> None:
        """Looking up an unknown ID raises ``EntryNotFoundError``."""
        with pytest.raises(EntryNotFoundError):
            journal.get_entry("missing")

    def test_delete_entry(self, journal: BulletJournal) -> None:
        """A deleted entry is no longer found."""
        note = journal.add_note("Temp", log_date=DAY)
        assert journal.delete_entry(note.id) is note
        with pytest.raises(EntryNotFoundError):
            journal.get_entry(note.id)

    def test_delete_unknown_entry_raises(
        self, journal: BulletJournal
    ) -> None:
        """Deleting an unknown ID raises ``EntryNotFoundError``."""
        with pytest.raises(EntryNotFoundError):
            journal.delete_entry("missing")

    def test_pending_tasks(self, journal: BulletJournal) -> None:
        """Pending tasks are listed by day, events and notes excluded."""
        later = journal.add_task("Later", log_date=OTHER_DAY)
        first = journal.add_task("First", log_date=DAY)
        journal.add_note("Not a task", log_date=DAY)
        assert journal.pending_tasks() == [first, later]
        assert journal.pending_tasks(DAY) == [first]
        assert journal.pending_tasks(date(2000, 1, 1)) == []

    def test_complete_task_delegates_to_task(
        self,
        journal: BulletJournal,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Completion is delegated to ``Task.complete``."""
        task = journal.add_task("A", log_date=DAY)
        called: list[str] = []

        def fake_complete(self: Task) -> None:
            called.append(self.id)

        monkeypatch.setattr(Task, "complete", fake_complete)
        assert journal.complete_task(task.id) is task
        assert called == [task.id]

    def test_complete_task_sets_done(self, journal: BulletJournal) -> None:
        """A completed task is DONE and no longer pending."""
        task = journal.add_task("A", log_date=DAY)
        journal.complete_task(task.id)
        assert task.status is TaskStatus.DONE
        assert journal.pending_tasks() == []

    def test_complete_forbidden_transition_is_logged(
        self,
        journal: BulletJournal,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A refused transition is logged at ERROR and re-raised."""
        task = journal.add_task("A", log_date=DAY)

        def refuse(self: Task) -> None:
            raise InvalidStateTransitionError()

        monkeypatch.setattr(Task, "complete", refuse)
        with pytest.raises(InvalidStateTransitionError):
            journal.complete_task(task.id)
        assert any(r.levelno == logging.ERROR for r in caplog.records)

    @pytest.mark.parametrize("kind", ["note", "event"])
    def test_complete_non_task_raises(
        self, journal: BulletJournal, kind: str
    ) -> None:
        """Only tasks can be completed."""
        if kind == "note":
            entry = journal.add_note("N", log_date=DAY)
        else:
            entry = journal.add_event("E", DAY, log_date=DAY)
        with pytest.raises(InvalidStateTransitionError):
            journal.complete_task(entry.id)

    def test_complete_unknown_raises(self, journal: BulletJournal) -> None:
        """Completing an unknown ID raises ``EntryNotFoundError``."""
        with pytest.raises(EntryNotFoundError):
            journal.complete_task("missing")

    def test_actions_are_logged(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """User actions go to INFO and failures to ERROR."""
        caplog.set_level(logging.DEBUG, logger=LOGGER_NAME)
        note = journal.add_note("Logged", log_date=DAY)
        journal.delete_entry(note.id)
        with pytest.raises(EntryNotFoundError):
            journal.delete_entry(note.id)
        messages = [(r.levelno, r.getMessage()) for r in caplog.records]
        added = f"Added note 'Logged' ({note.id}) on {DAY}."
        deleted = f"Deleted note 'Logged' ({note.id})."
        assert (logging.INFO, added) in messages
        assert (logging.INFO, deleted) in messages
        assert any(level == logging.ERROR for level, _ in messages)

    def test_actions_reach_log_files(
        self, journal: BulletJournal, log_dir: Path
    ) -> None:
        """With ``setup_logging``, journal records reach both files."""
        setup_logging(log_dir)
        journal.add_task("Visible", log_date=DAY)
        with pytest.raises(EntryNotFoundError):
            journal.delete_entry("missing")
        debug_content = _read(log_dir / DEBUG_LOG_FILENAME)
        error_content = _read(log_dir / ERROR_LOG_FILENAME)
        assert "Added task 'Visible'" in debug_content
        assert "Added task 'Visible'" not in error_content
        assert "Entry 'missing' not found" in error_content


class TestJournalValidation:
    """Tests for input validation and error logging in the journal."""

    @pytest.mark.parametrize("name", ["", "   "])
    def test_empty_name_is_logged(
        self,
        journal: BulletJournal,
        caplog: pytest.LogCaptureFixture,
        name: str,
    ) -> None:
        """An empty task name raises ``EmptyNameError`` and is logged."""
        with pytest.raises(EmptyNameError):
            journal.add_task(name, log_date=DAY)
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert errors
        assert "Cannot add task" in errors[0].getMessage()
        assert journal.pending_tasks() == []

    def test_invalid_event_date_is_logged(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An invalid event date raises ``InvalidDateError`` and is logged."""
        with pytest.raises(InvalidDateError):
            journal.add_event("E", "2026-12-07", log_date=DAY)  # type: ignore[arg-type]
        assert any(
            "Cannot add event" in r.getMessage() for r in caplog.records
        )

    def test_empty_note_name_is_logged(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An empty note name raises ``EmptyNameError`` and is logged."""
        with pytest.raises(EmptyNameError):
            journal.add_note("", log_date=DAY)
        assert any(
            "Cannot add note" in r.getMessage() for r in caplog.records
        )

    @pytest.mark.parametrize(
        "bad_date", ["2026-12-07", datetime(2026, 12, 7, 10, 0), 20261207]
    )
    def test_invalid_log_date_creates_no_log(
        self, journal: BulletJournal, bad_date: object
    ) -> None:
        """An invalid ``log_date`` is refused before creating a log."""
        with pytest.raises(InvalidDateError):
            journal.add_task("A", log_date=bad_date)  # type: ignore[arg-type]
        assert journal.daily_logs == []

    def test_validation_error_reaches_error_file(
        self, journal: BulletJournal, log_dir: Path
    ) -> None:
        """Validation errors are written to errors.log."""
        setup_logging(log_dir)
        with pytest.raises(EmptyNameError):
            journal.add_task("", log_date=DAY)
        assert "Cannot add task" in _read(log_dir / ERROR_LOG_FILENAME)


class TestTaskLifecycleInJournal:
    """Tests for task status changes through the journal."""

    def test_cancel_task(self, journal: BulletJournal) -> None:
        """A cancelled task is no longer pending."""
        task = journal.add_task("A", log_date=DAY)
        assert journal.cancel_task(task.id) is task
        assert task.status is TaskStatus.CANCELLED
        assert journal.pending_tasks() == []

    def test_reopen_task(self, journal: BulletJournal) -> None:
        """A completed task can be set back to TODO."""
        task = journal.add_task("A", log_date=DAY)
        journal.complete_task(task.id)
        assert journal.reopen_task(task.id) is task
        assert task.status is TaskStatus.TODO
        assert journal.pending_tasks() == [task]

    @pytest.mark.parametrize(
        ("setup", "action"),
        [
            ("cancel_task", "complete_task"),
            ("complete_task", "complete_task"),
            ("complete_task", "cancel_task"),
            (None, "reopen_task"),
        ],
    )
    def test_forbidden_transitions(
        self,
        journal: BulletJournal,
        caplog: pytest.LogCaptureFixture,
        setup: str | None,
        action: str,
    ) -> None:
        """Forbidden transitions raise and are logged at ERROR level."""
        task = journal.add_task("A", log_date=DAY)
        if setup is not None:
            getattr(journal, setup)(task.id)
        status_before = task.status
        with pytest.raises(InvalidStateTransitionError):
            getattr(journal, action)(task.id)
        assert task.status is status_before
        assert any(r.levelno == logging.ERROR for r in caplog.records)

    @pytest.mark.parametrize("action", ["cancel_task", "reopen_task"])
    def test_non_task_and_unknown(
        self, journal: BulletJournal, action: str
    ) -> None:
        """Notes are refused and unknown IDs raise ``EntryNotFoundError``."""
        note = journal.add_note("N", log_date=DAY)
        with pytest.raises(InvalidStateTransitionError):
            getattr(journal, action)(note.id)
        with pytest.raises(EntryNotFoundError):
            getattr(journal, action)("missing")

    def test_status_changes_are_logged(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Each successful status change is logged at INFO level."""
        caplog.set_level(logging.INFO, logger=LOGGER_NAME)
        task = journal.add_task("A", log_date=DAY)
        journal.complete_task(task.id)
        journal.reopen_task(task.id)
        journal.cancel_task(task.id)
        messages = [r.getMessage() for r in caplog.records]
        for verb in ("Completed", "Reopened", "Cancelled"):
            assert f"{verb} task 'A' ({task.id})." in messages


class TestMonthlyLog:
    """Tests for ``MonthlyLog``."""

    def test_period(self) -> None:
        """The log exposes its month, label and title."""
        log = MonthlyLog(2026, 2)
        assert (log.year, log.month) == (2026, 2)
        assert log.label == "2026-02"
        assert log.title == "Monthly Log — 2026-02"
        assert log.start_date == date(2026, 2, 1)
        assert repr(log) == "MonthlyLog(year=2026, month=2, entries=0)"

    @pytest.mark.parametrize(
        ("year", "month"),
        [
            (2026, 0),
            (2026, 13),
            (0, 1),
            (10000, 1),
            ("2026", 1),
            (2026, 1.0),
            (2026, True),
            (True, 1),
        ],
    )
    def test_invalid_month(self, year: object, month: object) -> None:
        """An impossible month raises ``InvalidDateError``."""
        with pytest.raises(InvalidDateError):
            MonthlyLog(year, month)

    @pytest.mark.parametrize(
        ("year", "month", "count"),
        [(2026, 2, 28), (2028, 2, 29), (2026, 4, 30), (2026, 12, 31)],
    )
    def test_days(self, year: int, month: int, count: int) -> None:
        """Month lengths are right, leap years included."""
        days = MonthlyLog(year, month).days
        assert len(days) == count
        assert days[0] == date(year, month, 1)
        assert days[-1] == date(year, month, count)

    def test_next_month(self) -> None:
        """December is followed by January of the next year."""
        assert MonthlyLog(2026, 11).next_month() == (2026, 12)
        assert MonthlyLog(2026, 12).next_month() == (2027, 1)

    def test_accepts_any_day_of_month_only(self) -> None:
        """Entries of the month are stored, others are rejected."""
        log = MonthlyLog(2026, 12)
        task = log.add_entry(Task("A", log_date=date(2026, 12, 31)))
        assert log.get_entry(task.id) is task
        assert log.pending_tasks() == [task]
        for outside in (date(2026, 11, 30), date(2025, 12, 7)):
            with pytest.raises(InvalidDateError):
                log.add_entry(Task("B", log_date=outside))

    def test_calendar_groups_and_sorts_events(self) -> None:
        """Events are grouped by day and sorted by time."""
        log = MonthlyLog(2026, 12)
        late = log.add_entry(Event("Late", DAY, event_time=time(18, 30)))
        early = log.add_entry(Event("Early", DAY, event_time=time(9, 0)))
        all_day = log.add_entry(Event("All day", DAY))
        log.add_entry(Task("Not an event", log_date=DAY))
        calendar = log.build_calendar()
        assert list(calendar) == log.days
        assert calendar[DAY] == [all_day, early, late]
        assert calendar[OTHER_DAY] == []

    def test_calendar_uses_event_date(self) -> None:
        """The calendar follows ``event_date``, not ``log_date``."""
        written_earlier = Event("A", DAY, log_date=date(2026, 11, 2))
        other_month = Event("B", date(2027, 1, 5), log_date=DAY)
        calendar = MonthlyLog(2026, 12).build_calendar(
            [written_earlier, other_month]
        )
        assert calendar[DAY] == [written_earlier]
        assert sum(len(events) for events in calendar.values()) == 1


class TestMonthlyLogInJournal:
    """Tests for monthly logs through the journal."""

    def test_monthly_log_created_once_and_sorted(
        self, journal: BulletJournal
    ) -> None:
        """Monthly logs are created on demand and listed by month."""
        january = journal.get_monthly_log(2027, 1)
        december = journal.get_monthly_log(2026, 12)
        assert journal.get_monthly_log(2027, 1) is january
        assert journal.monthly_logs == [december, january]

    def test_invalid_month_is_logged(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An invalid month is refused, logged and creates no log."""
        with pytest.raises(InvalidDateError):
            journal.get_monthly_log(2026, 13)
        with pytest.raises(InvalidDateError):
            journal.get_month_calendar(2026, 13)
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 2
        assert journal.monthly_logs == []

    def test_monthly_task_operations(self, journal: BulletJournal) -> None:
        """A monthly task can be found, completed and deleted by ID."""
        task = journal.add_monthly_task("Pay rent", 2026, 12, "Bank")
        assert task.log_date == date(2026, 12, 1)
        assert task.description == "Bank"
        assert journal.get_entry(task.id) is task
        journal.complete_task(task.id)
        assert task.status is TaskStatus.DONE
        journal.delete_entry(task.id)
        assert len(journal.get_monthly_log(2026, 12)) == 0

    def test_monthly_task_empty_name(self, journal: BulletJournal) -> None:
        """An empty name is refused in a monthly log too."""
        with pytest.raises(EmptyNameError):
            journal.add_monthly_task(" ", 2026, 12)

    def test_pending_tasks_include_monthly(
        self, journal: BulletJournal
    ) -> None:
        """Monthly tasks follow daily ones, unless a day is given."""
        monthly = journal.add_monthly_task("Month", 2026, 12)
        daily = journal.add_task("Day", log_date=date(2026, 12, 1))
        assert journal.pending_tasks() == [daily, monthly]
        assert journal.pending_tasks(date(2026, 12, 1)) == [daily]

    def test_month_calendar_gathers_daily_events(
        self, journal: BulletJournal
    ) -> None:
        """Events written in any daily log appear on their own date."""
        event = journal.add_event(
            "Exam", OTHER_DAY, log_date=date(2026, 11, 20)
        )
        calendar = journal.get_month_calendar(2026, 12)
        assert len(calendar) == 31
        assert calendar[OTHER_DAY] == [event]
        assert journal.monthly_logs == []


class TestMigrateTaskFunction:
    """Tests for ``migrate_task`` between two logs."""

    def test_copies_content_with_new_id(self, daily_log: DailyLog) -> None:
        """The copy keeps the content but has its own ID and date."""
        target = DailyLog(OTHER_DAY)
        original = daily_log.add_entry(
            Task(
                "Read",
                "Chapter 2",
                log_date=DAY,
                category="School",
                signifiers=[Signifier.PRIORITY],
            )
        )
        copy = migrate_task(daily_log, target, original.id)
        assert original.status is TaskStatus.MIGRATED
        assert daily_log.entries == [original]
        assert target.entries == [copy]
        assert copy.id != original.id
        assert copy.status is TaskStatus.TODO
        assert copy.log_date == OTHER_DAY
        assert (copy.name, copy.description) == ("Read", "Chapter 2")
        assert copy.category == "School"
        assert copy.signifiers == {Signifier.PRIORITY}

    def test_signifiers_are_independent(self, daily_log: DailyLog) -> None:
        """Changing the copy does not change the original."""
        original = daily_log.add_entry(Task("A", log_date=DAY))
        copy = migrate_task(daily_log, DailyLog(OTHER_DAY), original.id)
        copy.add_signifier(Signifier.IDEA)
        assert original.signifiers == frozenset()

    def test_same_log_is_refused(self, daily_log: DailyLog) -> None:
        """A task cannot be migrated to its own log."""
        task = daily_log.add_entry(Task("A", log_date=DAY))
        with pytest.raises(InvalidDateError):
            migrate_task(daily_log, daily_log, task.id)
        assert task.status is TaskStatus.TODO
        assert len(daily_log) == 1


class TestMigrationInJournal:
    """Tests for task migration through the journal."""

    def test_migrate_to_other_day(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Only the new task is pending, and both IDs are logged."""
        caplog.set_level(logging.INFO, logger=LOGGER_NAME)
        task = journal.add_task("A", log_date=DAY)
        new_task = journal.migrate_task(task.id, OTHER_DAY)
        assert task.status is TaskStatus.MIGRATED
        assert journal.pending_tasks() == [new_task]
        assert journal.get_entry(task.id) is task
        assert journal.get_entry(new_task.id) is new_task
        assert caplog.records[-1].getMessage() == (
            f"Migrated task 'A' ({task.id}) from {DAY} to {OTHER_DAY} "
            f"({new_task.id})."
        )

    def test_migrate_keeps_existing_target_entries(
        self, journal: BulletJournal
    ) -> None:
        """Entries already in the target log are kept."""
        note = journal.add_note("Already here", log_date=OTHER_DAY)
        task = journal.add_task("A", log_date=DAY)
        new_task = journal.migrate_task(task.id, OTHER_DAY)
        assert journal.get_daily_log(OTHER_DAY).entries == [note, new_task]

    def test_migrate_several_times(self, journal: BulletJournal) -> None:
        """A migrated copy can be migrated again, not the original."""
        task = journal.add_task("A", log_date=DAY)
        second = journal.migrate_task(task.id, OTHER_DAY)
        third = journal.migrate_task(second.id, date(2026, 12, 9))
        assert len({task.id, second.id, third.id}) == 3
        assert journal.pending_tasks() == [third]
        with pytest.raises(InvalidStateTransitionError):
            journal.migrate_task(task.id, OTHER_DAY)

    @pytest.mark.parametrize(
        "action", ["complete_task", "cancel_task"]
    )
    def test_finished_task_is_refused(
        self,
        journal: BulletJournal,
        caplog: pytest.LogCaptureFixture,
        action: str,
    ) -> None:
        """A done or cancelled task stays as it is, without new log."""
        task = journal.add_task("A", log_date=DAY)
        getattr(journal, action)(task.id)
        status_before = task.status
        with pytest.raises(InvalidStateTransitionError):
            journal.migrate_task(task.id, OTHER_DAY)
        with pytest.raises(InvalidStateTransitionError):
            journal.migrate_task_to_month(task.id, 2027, 1)
        assert task.status is status_before
        assert [log.log_date for log in journal.daily_logs] == [DAY]
        assert journal.monthly_logs == []
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 2

    def test_note_and_event_are_refused(self, journal: BulletJournal) -> None:
        """Only tasks can be migrated."""
        note = journal.add_note("N", log_date=DAY)
        event = journal.add_event("E", DAY, log_date=DAY)
        for entry in (note, event):
            with pytest.raises(InvalidStateTransitionError):
                journal.migrate_task(entry.id, OTHER_DAY)
        assert len(journal.daily_logs) == 1

    def test_unknown_id_and_invalid_target(
        self, journal: BulletJournal
    ) -> None:
        """Unknown IDs and invalid targets change nothing."""
        task = journal.add_task("A", log_date=DAY)
        with pytest.raises(EntryNotFoundError):
            journal.migrate_task("missing", OTHER_DAY)
        for bad_date in (DAY, "2026-12-08", None, datetime(2026, 12, 8)):
            with pytest.raises(InvalidDateError):
                journal.migrate_task(task.id, bad_date)
        with pytest.raises(InvalidDateError):
            journal.migrate_task_to_month(task.id, 2026, 13)
        assert task.status is TaskStatus.TODO
        assert len(journal.daily_logs) == 1

    def test_between_daily_and_monthly(self, journal: BulletJournal) -> None:
        """A task can go from a day to a month, and back to a day."""
        task = journal.add_task("A", log_date=DAY)
        monthly = journal.migrate_task_to_month(task.id, 2027, 1)
        assert journal.get_monthly_log(2027, 1).entries == [monthly]
        with pytest.raises(InvalidDateError):
            journal.migrate_task_to_month(monthly.id, 2027, 1)
        daily = journal.migrate_task(monthly.id, date(2027, 1, 1))
        assert monthly.status is TaskStatus.MIGRATED
        assert journal.pending_tasks() == [daily]

    def test_migrate_day(self, journal: BulletJournal) -> None:
        """Only pending tasks of the day are migrated, in order."""
        first = journal.add_task("First", log_date=DAY)
        done = journal.add_task("Done", log_date=DAY)
        journal.complete_task(done.id)
        note = journal.add_note("Note", log_date=DAY)
        second = journal.add_task("Second", log_date=DAY)
        new_tasks = journal.migrate_day(DAY, OTHER_DAY)
        assert [task.name for task in new_tasks] == ["First", "Second"]
        assert journal.get_daily_log(OTHER_DAY).entries == new_tasks
        assert journal.get_daily_log(DAY).entries == [
            first, done, note, second
        ]
        assert first.status is second.status is TaskStatus.MIGRATED
        assert done.status is TaskStatus.DONE

    def test_migrate_day_without_pending(
        self, journal: BulletJournal
    ) -> None:
        """Nothing happens when there is nothing to migrate."""
        assert journal.migrate_day(DAY, OTHER_DAY) == []
        assert journal.daily_logs == []
        journal.add_note("Note", log_date=DAY)
        assert journal.migrate_day(DAY, OTHER_DAY) == []
        assert len(journal.daily_logs) == 1

    @pytest.mark.parametrize(
        ("source", "target"), [(DAY, DAY), ("x", DAY), (DAY, None)]
    )
    def test_migrate_day_invalid_dates(
        self, journal: BulletJournal, source: object, target: object
    ) -> None:
        """Identical or invalid days are refused."""
        with pytest.raises(InvalidDateError):
            journal.migrate_day(source, target)

    def test_migrate_month_to_next(self, journal: BulletJournal) -> None:
        """December tasks go to January; daily tasks are untouched."""
        monthly = journal.add_monthly_task("Month", 2026, 12)
        daily = journal.add_task("Day", log_date=DAY)
        new_tasks = journal.migrate_month(2026, 12)
        assert monthly.status is TaskStatus.MIGRATED
        assert daily.status is TaskStatus.TODO
        assert journal.get_monthly_log(2027, 1).entries == new_tasks
        assert new_tasks[0].log_date == date(2027, 1, 1)

    def test_migrate_month_edge_cases(self, journal: BulletJournal) -> None:
        """Empty, invalid and last possible months are handled."""
        assert journal.migrate_month(2026, 12) == []
        assert journal.monthly_logs == []
        with pytest.raises(InvalidDateError):
            journal.migrate_month(2026, 0)
        last = journal.add_monthly_task("Last", 9999, 12)
        with pytest.raises(InvalidDateError):
            journal.migrate_month(9999, 12)
        assert last.status is TaskStatus.TODO


class TestSignifiersInJournal:
    """Tests for signifiers through the journal."""

    def test_add_and_remove(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Signifiers are updated by entry ID and logged."""
        caplog.set_level(logging.INFO, logger=LOGGER_NAME)
        note = journal.add_note("N", log_date=DAY)
        assert journal.add_signifier(note.id, Signifier.IDEA) is note
        assert note.signifiers == {Signifier.IDEA}
        assert journal.remove_signifier(note.id, Signifier.IDEA) is note
        assert note.signifiers == frozenset()
        messages = [r.getMessage() for r in caplog.records]
        assert f"Added signifier IDEA to 'N' ({note.id})." in messages
        assert f"Removed signifier IDEA from 'N' ({note.id})." in messages

    @pytest.mark.parametrize("action", ["add_signifier", "remove_signifier"])
    def test_errors(
        self,
        journal: BulletJournal,
        caplog: pytest.LogCaptureFixture,
        action: str,
    ) -> None:
        """Unknown IDs and invalid signifiers are refused and logged."""
        task = journal.add_task("A", log_date=DAY)
        with pytest.raises(InvalidSignifierError):
            getattr(journal, action)(task.id, "*")
        with pytest.raises(EntryNotFoundError):
            getattr(journal, action)("missing", Signifier.PRIORITY)
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 2


class TestIndexInJournal:
    """Tests for the index kept up to date by the journal."""

    def test_new_logs_are_indexed(self, journal: BulletJournal) -> None:
        """Daily and monthly logs appear once each in the index."""
        journal.add_task("A", log_date=DAY)
        journal.add_task("B", log_date=DAY)
        journal.add_monthly_task("C", 2026, 12)
        keys = [(item.kind, item.key) for item in journal.index.items()]
        assert keys == [
            (IndexKind.MONTHLY, "2026-12"),
            (IndexKind.DAILY, "2026-12-07"),
        ]

    def test_migration_targets_are_indexed(
        self, journal: BulletJournal
    ) -> None:
        """A log created by a migration is indexed, not a refused one."""
        task = journal.add_task("A", log_date=DAY)
        journal.migrate_task(task.id, OTHER_DAY)
        with pytest.raises(InvalidStateTransitionError):
            journal.migrate_task_to_month(task.id, 2027, 1)
        days = [item.key for item in journal.index.items(IndexKind.DAILY)]
        assert days == ["2026-12-07", "2026-12-08"]
        assert journal.index.items(IndexKind.MONTHLY) == []

    def test_migration_to_existing_month(
        self, journal: BulletJournal
    ) -> None:
        """Migrating to an existing monthly log keeps it indexed once."""
        journal.add_monthly_task("Already there", 2027, 1)
        task = journal.add_task("A", log_date=DAY)
        journal.migrate_task_to_month(task.id, 2027, 1)
        assert len(journal.get_monthly_log(2027, 1)) == 2
        assert len(journal.index.items(IndexKind.MONTHLY)) == 1

    def test_month_view_does_not_index(self, journal: BulletJournal) -> None:
        """Viewing a calendar creates no log."""
        journal.get_month_calendar(2026, 12)
        assert len(journal.index) == 0


class TestCollectionsInJournal:
    """Tests for collections through the journal."""

    def test_create_get_and_list(self, journal: BulletJournal) -> None:
        """Collections are created, found by ID, sorted and indexed."""
        reading = journal.create_collection("reading", "Books")
        project = journal.create_collection("Project")
        assert journal.get_collection(reading.id) is reading
        assert reading.description == "Books"
        assert journal.collections == [project, reading]
        titles = [
            item.title
            for item in journal.index.items(IndexKind.COLLECTION)
        ]
        assert titles == ["Project", "reading"]

    def test_empty_name_and_unknown_id(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Bad names and unknown IDs are refused and logged."""
        with pytest.raises(EmptyNameError):
            journal.create_collection("  ")
        for bad_id in ("missing", None):
            with pytest.raises(EntryNotFoundError):
                journal.get_collection(bad_id)  # type: ignore[arg-type]
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 3
        assert journal.collections == []

    def test_add_and_remove_entries(self, journal: BulletJournal) -> None:
        """Entries keep living in their log when put in a collection."""
        books = journal.create_collection("Books")
        task = journal.add_task("Read Dune", log_date=DAY)
        note = journal.add_note("Quote", log_date=DAY)
        assert journal.add_to_collection(books.id, task.id) is task
        journal.add_to_collection(books.id, note.id)
        assert books.entries == [task, note]
        journal.complete_task(task.id)
        assert books.get_tasks(TaskStatus.DONE) == [task]
        assert journal.remove_from_collection(books.id, note.id) is note
        assert books.entries == [task]
        assert journal.get_entry(note.id) is note

    def test_collection_errors(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Unknown entries and duplicates are refused and logged."""
        books = journal.create_collection("Books")
        task = journal.add_task("A", log_date=DAY)
        journal.add_to_collection(books.id, task.id)
        with pytest.raises(ValidationError):
            journal.add_to_collection(books.id, task.id)
        with pytest.raises(EntryNotFoundError):
            journal.add_to_collection(books.id, "missing")
        with pytest.raises(EntryNotFoundError):
            journal.add_to_collection("missing", task.id)
        other = journal.add_note("Not in it", log_date=DAY)
        with pytest.raises(EntryNotFoundError):
            journal.remove_from_collection(books.id, other.id)
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 4
        assert books.entries == [task]

    def test_delete_entry_cleans_collections(
        self, journal: BulletJournal
    ) -> None:
        """A deleted entry disappears from every collection."""
        first = journal.create_collection("First")
        second = journal.create_collection("Second")
        task = journal.add_task("A", log_date=DAY)
        kept = journal.add_task("B", log_date=DAY)
        for collection in (first, second):
            journal.add_to_collection(collection.id, task.id)
        journal.add_to_collection(first.id, kept.id)
        journal.delete_entry(task.id)
        assert first.entries == [kept]
        assert second.entries == []
        journal.delete_entry(kept.id)
        assert first.entries == []

    def test_delete_collection(self, journal: BulletJournal) -> None:
        """Deleting a collection keeps its entries and updates the index."""
        books = journal.create_collection("Books")
        task = journal.add_task("A", log_date=DAY)
        journal.add_to_collection(books.id, task.id)
        assert journal.delete_collection(books.id) is books
        assert journal.collections == []
        assert journal.index.items(IndexKind.COLLECTION) == []
        assert journal.get_entry(task.id) is task
        with pytest.raises(EntryNotFoundError):
            journal.delete_collection(books.id)

    def test_migrated_copy_follows_collections(
        self, journal: BulletJournal
    ) -> None:
        """The copy of a migrated task joins the same collections."""
        project = journal.create_collection("Project")
        other = journal.create_collection("Other")
        task = journal.add_task("Write report", log_date=DAY)
        journal.add_to_collection(project.id, task.id)
        new_task = journal.migrate_task(task.id, OTHER_DAY)
        assert project.entries == [task, new_task]
        assert other.entries == []

    def test_renamed_collection_in_index(
        self, journal: BulletJournal
    ) -> None:
        """The index shows the current name of a collection."""
        books = journal.create_collection("Books")
        books.name = "Books 2027"
        item = journal.index.get(IndexKind.COLLECTION, books.id)
        assert item.title == "Books 2027"

    def test_add_existing_collection(self, journal: BulletJournal) -> None:
        """A collection built outside the journal can be added."""
        task = journal.add_task("A", log_date=DAY)
        loaded = Collection("Loaded", collection_id="c-1")
        loaded.add_entry(journal.get_entry(task.id))
        assert journal.add_collection(loaded) is loaded
        assert journal.get_collection("c-1").entries == [task]

    def test_add_collection_errors(self, journal: BulletJournal) -> None:
        """Wrong objects, used IDs and foreign entries are refused."""
        journal.add_task("A", log_date=DAY)
        with pytest.raises(ValidationError):
            journal.add_collection("Books")  # type: ignore[arg-type]
        journal.add_collection(Collection("Books", collection_id="c-1"))
        with pytest.raises(ValidationError):
            journal.add_collection(Collection("Copy", collection_id="c-1"))
        unknown = Collection("Unknown")
        unknown.add_entry(Task("Not in journal", log_date=DAY))
        with pytest.raises(EntryNotFoundError):
            journal.add_collection(unknown)
        assert [c.id for c in journal.collections] == ["c-1"]

    def test_add_collection_with_copied_entry(
        self, journal: BulletJournal
    ) -> None:
        """An entry with the same ID but another object is refused."""
        task = journal.add_task("A", log_date=DAY)
        copy = Task("A", log_date=DAY, entry_id=task.id)
        collection = Collection("Copies")
        collection.add_entry(copy)
        with pytest.raises(ValidationError):
            journal.add_collection(collection)
        assert journal.collections == []


class TestFutureLog:
    """Tests for the ``FutureLog`` class."""

    def test_empty_future_log(self) -> None:
        """A new future log has a fixed title and no month."""
        future_log = FutureLog()
        assert future_log.kind == "future"
        assert future_log.label == "future"
        assert future_log.title == "Future Log"
        assert future_log.start_date == date.min
        assert future_log.months() == []
        assert future_log.by_month() == {}
        assert repr(future_log) == "FutureLog(months=0, entries=0)"

    def test_only_first_days_of_month(self) -> None:
        """Entries are filed under the first day of their month."""
        future_log = FutureLog()
        assert future_log.covers(date(2027, 3, 1))
        assert not future_log.covers(date(2027, 3, 2))
        with pytest.raises(InvalidDateError):
            future_log.add_entry(Task("A", log_date=date(2027, 3, 2)))

    def test_grouped_by_month(self) -> None:
        """Months are sorted, entries keep their insertion order."""
        future_log = FutureLog()
        july = future_log.add_entry(Task("July", log_date=date(2027, 7, 1)))
        march = future_log.add_entry(Task("March", log_date=date(2027, 3, 1)))
        other = future_log.add_entry(Note("Also", log_date=date(2027, 3, 1)))
        assert future_log.months() == [(2027, 3), (2027, 7)]
        assert future_log.entries_for(2027, 3) == [march, other]
        assert future_log.entries_for(2027, 5) == []
        assert future_log.by_month() == {
            (2027, 3): [march, other],
            (2027, 7): [july],
        }
        assert repr(future_log) == "FutureLog(months=2, entries=3)"

    def test_entries_for_invalid_month(self) -> None:
        """An invalid month is refused."""
        with pytest.raises(InvalidDateError):
            FutureLog().entries_for(2027, 13)


class TestScheduleTaskFunction:
    """Tests for the ``schedule_task`` function."""

    def test_schedule(self, daily_log: DailyLog) -> None:
        """The original is scheduled and a copy is planned for the month."""
        task = daily_log.add_entry(
            Task(
                "Taxes",
                "Online",
                log_date=DAY,
                signifiers=[Signifier.PRIORITY],
            )
        )
        future_log = FutureLog()
        copy = schedule_task(daily_log, future_log, task.id, 2027, 3)
        assert task.status is TaskStatus.SCHEDULED
        assert task.symbol == "<"
        assert copy.id != task.id
        assert copy.status is TaskStatus.TODO
        assert copy.log_date == date(2027, 3, 1)
        assert copy.description == "Online"
        assert copy.signifiers == task.signifiers
        assert future_log.entries == [copy]

    @pytest.mark.parametrize(
        ("year", "month"), [(2026, 12), (2026, 11), (2027, 13), (True, 1)]
    )
    def test_refused_months(
        self, daily_log: DailyLog, year: int, month: int
    ) -> None:
        """The month must be valid and after the month of the task."""
        task = daily_log.add_entry(Task("A", log_date=DAY))
        future_log = FutureLog()
        with pytest.raises(InvalidDateError):
            schedule_task(daily_log, future_log, task.id, year, month)
        assert task.status is TaskStatus.TODO
        assert len(future_log) == 0

    def test_refused_entries(self, daily_log: DailyLog) -> None:
        """Notes, events and finished tasks cannot be scheduled."""
        note = daily_log.add_entry(Note("N", log_date=DAY))
        event = daily_log.add_entry(Event("E", DAY, log_date=DAY))
        done = daily_log.add_entry(Task("D", log_date=DAY))
        done.complete()
        future_log = FutureLog()
        for entry in (note, event, done):
            with pytest.raises(InvalidStateTransitionError):
                schedule_task(daily_log, future_log, entry.id, 2027, 1)
        assert len(future_log) == 0

    def test_unknown_id(self, daily_log: DailyLog) -> None:
        """An unknown ID raises ``EntryNotFoundError``."""
        with pytest.raises(EntryNotFoundError):
            schedule_task(daily_log, FutureLog(), "missing", 2027, 1)


class TestFutureLogInJournal:
    """Tests for the future log operations of ``BulletJournal``."""

    def test_get_future_log(self, journal: BulletJournal) -> None:
        """The future log is created once and added to the index."""
        assert journal.index.items(IndexKind.FUTURE) == []
        future_log = journal.get_future_log()
        assert journal.get_future_log() is future_log
        [item] = journal.index.items(IndexKind.FUTURE)
        assert item.title == "Future Log"

    def test_add_future_task(self, journal: BulletJournal) -> None:
        """A task can be written directly for a later month."""
        task = journal.add_future_task("Holidays", 2027, 7, "Book")
        assert task.log_date == date(2027, 7, 1)
        assert journal.get_future_log().entries_for(2027, 7) == [task]
        assert journal.get_entry(task.id) is task

    def test_add_future_task_errors(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Invalid months and names are refused and logged."""
        with pytest.raises(InvalidDateError):
            journal.add_future_task("A", 2027, 0)
        with pytest.raises(EmptyNameError):
            journal.add_future_task("  ", 2027, 1)
        assert len(journal.get_future_log()) == 0
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 2

    def test_schedule_task(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Scheduling creates the future log and logs the action."""
        caplog.set_level(logging.INFO, logger=LOGGER_NAME)
        task = journal.add_task("Taxes", log_date=DAY)
        copy = journal.schedule_task(task.id, 2027, 3)
        assert task.status is TaskStatus.SCHEDULED
        assert journal.get_future_log().entries == [copy]
        assert IndexKind.FUTURE in {
            item.kind for item in journal.index.items()
        }
        expected = (
            f"Scheduled task 'Taxes' ({task.id}) from 2026-12-07 to "
            f"2027-03 ({copy.id})."
        )
        assert expected in caplog.messages

    def test_schedule_task_with_empty_future_log(
        self, journal: BulletJournal
    ) -> None:
        """An existing but empty future log receives the new task."""
        future_log = journal.get_future_log()
        task = journal.add_task("Taxes", log_date=DAY)
        copy = journal.schedule_task(task.id, 2027, 3)
        assert journal.get_future_log() is future_log
        assert future_log.entries == [copy]
        assert journal.get_entry(copy.id) is copy

    def test_schedule_task_refused(
        self, journal: BulletJournal, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A refused scheduling changes nothing and is logged."""
        task = journal.add_task("Taxes", log_date=DAY)
        note = journal.add_note("Idea", log_date=DAY)
        with pytest.raises(InvalidDateError):
            journal.schedule_task(task.id, 2026, 12)
        with pytest.raises(InvalidStateTransitionError):
            journal.schedule_task(note.id, 2027, 1)
        with pytest.raises(EntryNotFoundError):
            journal.schedule_task("missing", 2027, 1)
        assert task.status is TaskStatus.TODO
        assert journal.index.items(IndexKind.FUTURE) == []
        assert any(
            "Cannot schedule entry" in message for message in caplog.messages
        )

    def test_reschedule_from_future_log(self, journal: BulletJournal) -> None:
        """A planned task can be pushed back to a later month."""
        planned = journal.add_future_task("Trip", 2027, 3)
        later = journal.schedule_task(planned.id, 2027, 5)
        assert planned.status is TaskStatus.SCHEDULED
        assert journal.get_future_log().months() == [(2027, 3), (2027, 5)]
        with pytest.raises(InvalidDateError):
            journal.schedule_task(later.id, 2027, 5)

    def test_scheduled_copy_follows_collections(
        self, journal: BulletJournal
    ) -> None:
        """The planned copy joins the collections of the original."""
        project = journal.create_collection("Project")
        task = journal.add_task("Report", log_date=DAY)
        journal.add_to_collection(project.id, task.id)
        copy = journal.schedule_task(task.id, 2027, 1)
        assert project.entries == [task, copy]

    def test_future_tasks_are_pending(self, journal: BulletJournal) -> None:
        """Planned tasks come after the daily and monthly ones."""
        planned = journal.add_future_task("Later", 2027, 2)
        monthly = journal.add_monthly_task("Month", 2026, 12)
        daily = journal.add_task("Day", log_date=DAY)
        assert journal.pending_tasks() == [daily, monthly, planned]

    def test_complete_and_delete_planned_task(
        self, journal: BulletJournal
    ) -> None:
        """Tasks of the future log are found by ID like the others."""
        done = journal.add_future_task("Done", 2027, 2)
        gone = journal.add_future_task("Gone", 2027, 2)
        journal.complete_task(done.id)
        journal.delete_entry(gone.id)
        assert journal.get_future_log().entries == [done]
        assert done.status is TaskStatus.DONE

    def test_migrate_future_month(self, journal: BulletJournal) -> None:
        """Pending tasks of the month move to its monthly log."""
        march = journal.add_future_task("March", 2027, 3)
        done = journal.add_future_task("Done", 2027, 3)
        journal.complete_task(done.id)
        july = journal.add_future_task("July", 2027, 7)
        [moved] = journal.migrate_future_month(2027, 3)
        assert march.status is TaskStatus.MIGRATED
        assert july.status is TaskStatus.TODO
        assert moved.log_date == date(2027, 3, 1)
        assert journal.get_monthly_log(2027, 3).entries == [moved]

    def test_migrate_future_month_without_tasks(
        self, journal: BulletJournal
    ) -> None:
        """Nothing planned: no task and no monthly log is created."""
        assert journal.migrate_future_month(2027, 3) == []
        journal.add_future_task("July", 2027, 7)
        assert journal.migrate_future_month(2027, 3) == []
        assert journal.monthly_logs == []
        with pytest.raises(InvalidDateError):
            journal.migrate_future_month(2027, 13)
