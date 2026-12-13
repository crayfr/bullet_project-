"""Unit tests for the Rapid Logging text display."""

from datetime import date, time

import pytest

from bujo.display import (
    EMPTY_LIST_TEXT,
    format_calendar,
    format_collection,
    format_entries,
    format_entry,
    format_index,
    format_log,
)
from bujo.journal import BulletJournal
from bujo.models import Event, Note, Signifier, Task

DAY: date = date(2026, 12, 7)


class TestFormatEntry:
    """Tests for ``format_entry``."""

    def test_todo_task(self) -> None:
        """A task to do uses the bullet symbol."""
        assert format_entry(Task("Buy bread", log_date=DAY)) == "• Buy bread"

    @pytest.mark.parametrize(
        ("method", "expected"),
        [("complete", "× A"), ("migrate", "> A"), ("schedule", "< A")],
    )
    def test_task_statuses(self, method: str, expected: str) -> None:
        """Each task status uses its own symbol."""
        task = Task("A", log_date=DAY)
        getattr(task, method)()
        assert format_entry(task) == expected

    def test_cancelled_task_is_struck(self) -> None:
        """A cancelled task is struck through, without symbol."""
        task = Task("Old idea", log_date=DAY)
        task.cancel()
        assert format_entry(task) == "~~Old idea~~"

    def test_note(self) -> None:
        """A note uses the dash symbol."""
        assert format_entry(Note("PEP 8", log_date=DAY)) == "– PEP 8"

    def test_event_with_and_without_time(self) -> None:
        """An event shows its time when it has one."""
        with_time = Event("Review", DAY, event_time=time(18, 30))
        assert format_entry(with_time) == "○ Review (18:30)"
        assert format_entry(Event("Holiday", DAY)) == "○ Holiday"

    def test_signifiers_prefix(self) -> None:
        """Signifiers are shown before the symbol, in a fixed order."""
        task = Task(
            "Revise",
            log_date=DAY,
            signifiers=[Signifier.IDEA, Signifier.PRIORITY],
        )
        assert format_entry(task) == "*! • Revise"


class TestFormatEntries:
    """Tests for ``format_entries``."""

    def test_empty(self) -> None:
        """An empty list gives a readable message."""
        assert format_entries([]) == EMPTY_LIST_TEXT

    def test_pending_tasks_of_journal(self) -> None:
        """The journal's pending tasks are displayed one per line."""
        journal = BulletJournal()
        journal.add_task("Write tests", log_date=DAY)
        done = journal.add_task("Read spec", log_date=DAY)
        journal.add_task("Push branch", log_date=DAY)
        journal.complete_task(done.id)
        assert format_entries(journal.pending_tasks()) == (
            "• Write tests\n• Push branch"
        )


class TestFormatLog:
    """Tests for ``format_log`` and ``format_calendar``."""

    def test_daily_log_with_every_symbol(self) -> None:
        """A full day shows each symbol in insertion order."""
        journal = BulletJournal()
        journal.add_task("Todo", log_date=DAY)
        done = journal.add_task("Done", log_date=DAY)
        moved = journal.add_task("Moved", log_date=DAY)
        dropped = journal.add_task("Dropped", log_date=DAY)
        journal.add_event("Review", DAY, event_time=time(18, 30), log_date=DAY)
        note = journal.add_note("Blog", log_date=DAY)
        journal.complete_task(done.id)
        journal.migrate_task(moved.id, date(2026, 12, 8))
        journal.cancel_task(dropped.id)
        journal.add_signifier(note.id, Signifier.IDEA)
        assert format_log(journal.get_daily_log(DAY)) == (
            "Daily Log — 2026-12-07\n"
            "----------------------\n"
            "• Todo\n"
            "× Done\n"
            "> Moved\n"
            "~~Dropped~~\n"
            "○ Review (18:30)\n"
            "! – Blog"
        )

    def test_empty_monthly_log(self) -> None:
        """An empty monthly log still has a title."""
        journal = BulletJournal()
        text = format_log(journal.get_monthly_log(2026, 12))
        assert text.splitlines()[0] == "Monthly Log — 2026-12"
        assert text.splitlines()[-1] == EMPTY_LIST_TEXT

    def test_calendar(self) -> None:
        """Each day has its line, with or without events."""
        journal = BulletJournal()
        journal.add_event("Dinner", DAY, event_time=time(20, 0))
        journal.add_event("Review", DAY, event_time=time(18, 30))
        lines = format_calendar(
            journal.get_month_calendar(2026, 12)
        ).splitlines()
        assert len(lines) == 31
        assert lines[5] == "06 Sun"
        assert lines[6] == "07 Mon  ○ Review (18:30), ○ Dinner (20:00)"


class TestFormatIndexAndCollection:
    """Tests for ``format_index`` and ``format_collection``."""

    def test_empty_index(self) -> None:
        """An empty index gives a readable message."""
        assert format_index(BulletJournal().index) == "Empty index."

    def test_index_sections(self) -> None:
        """Sections follow the index order and skip empty ones."""
        journal = BulletJournal()
        journal.add_task("A", log_date=DAY)
        journal.add_monthly_task("B", 2026, 12)
        journal.create_collection("Books")
        assert format_index(journal.index) == (
            "Monthly:\n"
            "  Monthly Log — 2026-12\n"
            "Daily:\n"
            "  Daily Log — 2026-12-07\n"
            "Collection:\n"
            "  Books"
        )

    def test_collection(self) -> None:
        """A collection shows its name and its entries."""
        journal = BulletJournal()
        books = journal.create_collection("Books")
        task = journal.add_task("Read Dune", log_date=DAY)
        journal.add_to_collection(books.id, task.id)
        journal.complete_task(task.id)
        assert format_collection(books) == "Books\n-----\n× Read Dune"


class TestFormatFutureLog:
    """Tests for ``format_log`` on the future log."""

    def test_grouped_by_month(self) -> None:
        """Entries are listed under their month, months in order."""
        journal = BulletJournal()
        journal.add_future_task("Holidays", 2027, 7)
        task = journal.add_task("Taxes", log_date=DAY)
        journal.schedule_task(task.id, 2027, 3)
        assert format_log(journal.get_future_log()) == (
            "Future Log\n"
            "----------\n"
            "2027-03\n"
            "  • Taxes\n"
            "2027-07\n"
            "  • Holidays"
        )
        assert format_entry(task) == "< Taxes"

    def test_empty(self) -> None:
        """An empty future log says it has no entries."""
        text = format_log(BulletJournal().get_future_log())
        assert text == f"Future Log\n----------\n{EMPTY_LIST_TEXT}"
