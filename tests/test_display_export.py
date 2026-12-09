"""Unit tests for the Rapid Logging text display."""

from datetime import date, time

import pytest

from bujo.display import EMPTY_LIST_TEXT, format_entries, format_entry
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
