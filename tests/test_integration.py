"""End-to-end scenarios of the Bullet Journal library (Level 1).

Unlike unit tests, these tests drive the whole stack through the public
``BulletJournal`` facade, with real file logging enabled, to check that
models, daily logs, the journal and logging work together.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path

import pytest

from bujo.exceptions import (
    BujoError,
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidStateTransitionError,
)
from bujo.journal import BulletJournal
from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    reset_logging,
    setup_logging,
)
from bujo.models import Event, Note, TaskStatus

MONDAY: date = date(2026, 12, 7)
TUESDAY: date = date(2026, 12, 8)


@dataclass
class Env:
    """Bundle a fresh journal with the paths of its log files."""

    journal: BulletJournal
    debug_log: Path
    error_log: Path

    def debug_text(self) -> str:
        """Return the current content of ``debug.log``."""
        return self.debug_log.read_text(encoding="utf-8")

    def error_text(self) -> str:
        """Return the current content of ``errors.log``."""
        return self.error_log.read_text(encoding="utf-8")


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Env]:
    """Provide a journal with file logging in a temporary directory.

    The handlers are detached afterwards so that each test writes to its
    own files.
    """
    log_dir = tmp_path / "logs"
    setup_logging(log_dir)
    yield Env(
        journal=BulletJournal(),
        debug_log=log_dir / DEBUG_LOG_FILENAME,
        error_log=log_dir / ERROR_LOG_FILENAME,
    )
    reset_logging()


class TestDailyUsage:
    """A typical day of use: add entries, complete and delete some."""

    def test_full_day_scenario(self, env: Env) -> None:
        """Entries of every type coexist and pending tasks stay accurate."""
        journal = env.journal
        revise = journal.add_task("Réviser Python", "Chapitre POO", MONDAY)
        shop = journal.add_task("Faire les courses", log_date=MONDAY)
        exam = journal.add_event(
            "Partiel",
            date(2026, 12, 15),
            event_time=time(9, 0),
            log_date=MONDAY,
        )
        idea = journal.add_note("Idée", "Ajouter une CLI", MONDAY)

        entries = journal.get_daily_log(MONDAY).entries
        assert entries == [revise, shop, exam, idea]
        assert isinstance(exam, Event) and isinstance(idea, Note)
        assert journal.pending_tasks() == [revise, shop]

        journal.complete_task(revise.id)
        journal.delete_entry(shop.id)

        assert revise.status is TaskStatus.DONE
        assert journal.pending_tasks() == []
        assert journal.get_daily_log(MONDAY).entries == [revise, exam, idea]

    def test_entries_are_found_by_id_across_the_journal(
        self, env: Env
    ) -> None:
        """An entry is retrievable by its unique ID from the facade."""
        task = env.journal.add_task("Lire", log_date=MONDAY)
        note = env.journal.add_note("Citation", log_date=TUESDAY)

        assert env.journal.get_entry(task.id) is task
        assert env.journal.get_entry(note.id) is note

    def test_same_name_entries_keep_distinct_ids(self, env: Env) -> None:
        """Two entries with the same name are told apart by their ID."""
        first = env.journal.add_task("Sport", log_date=MONDAY)
        second = env.journal.add_task("Sport", log_date=MONDAY)

        assert first.id != second.id
        env.journal.complete_task(second.id)
        assert first.status is TaskStatus.TODO
        assert second.status is TaskStatus.DONE


class TestTaskLifecycle:
    """Allowed and forbidden status transitions through the facade."""

    def test_complete_reopen_then_cancel(self, env: Env) -> None:
        """TODO -> DONE -> TODO -> CANCELLED is a valid path."""
        task = env.journal.add_task("Projet", log_date=MONDAY)

        env.journal.complete_task(task.id)
        assert task.status is TaskStatus.DONE
        env.journal.reopen_task(task.id)
        assert task.status is TaskStatus.TODO
        env.journal.cancel_task(task.id)
        assert task.status is TaskStatus.CANCELLED
        assert env.journal.pending_tasks() == []

    def test_cancelled_task_cannot_be_completed(self, env: Env) -> None:
        """A cancelled task is final: completing it raises an error."""
        task = env.journal.add_task("Ancienne idée", log_date=MONDAY)
        env.journal.cancel_task(task.id)

        with pytest.raises(InvalidStateTransitionError):
            env.journal.complete_task(task.id)
        assert task.status is TaskStatus.CANCELLED

    def test_todo_task_cannot_be_reopened(self, env: Env) -> None:
        """Only a done task can be reopened."""
        task = env.journal.add_task("Lire", log_date=MONDAY)

        with pytest.raises(InvalidStateTransitionError):
            env.journal.reopen_task(task.id)
        assert task.status is TaskStatus.TODO

    @pytest.mark.parametrize("action", ["complete_task", "cancel_task"])
    def test_non_task_entries_have_no_lifecycle(
        self, env: Env, action: str
    ) -> None:
        """Notes and events cannot be completed or cancelled."""
        note = env.journal.add_note("Note", log_date=MONDAY)
        event = env.journal.add_event("Réunion", MONDAY, log_date=MONDAY)

        for entry in (note, event):
            with pytest.raises(InvalidStateTransitionError):
                getattr(env.journal, action)(entry.id)


class TestMultipleDays:
    """Entries spread over several daily logs."""

    def test_logs_are_sorted_and_pending_tasks_filtered_by_day(
        self, env: Env
    ) -> None:
        """Daily logs are sorted by date; pending tasks can be filtered."""
        tuesday_task = env.journal.add_task("Mardi", log_date=TUESDAY)
        monday_task = env.journal.add_task("Lundi", log_date=MONDAY)

        days = [log.log_date for log in env.journal.daily_logs]
        assert days == [MONDAY, TUESDAY]
        assert env.journal.pending_tasks(MONDAY) == [monday_task]
        assert env.journal.pending_tasks(TUESDAY) == [tuesday_task]
        assert env.journal.pending_tasks() == [monday_task, tuesday_task]
        assert env.journal.pending_tasks(date(2026, 1, 1)) == []

    def test_entry_is_attached_to_its_log_date(self, env: Env) -> None:
        """An entry keeps the date of the daily log it was added to."""
        task = env.journal.add_task("Rendu", log_date=TUESDAY)

        assert task.log_date == TUESDAY
        assert task.id in env.journal.get_daily_log(TUESDAY)
        assert task.id not in env.journal.get_daily_log(MONDAY)


class TestErrorHandling:
    """User mistakes raise dedicated exceptions and leave data intact."""

    @pytest.mark.parametrize("name", ["", "   "])
    def test_empty_name_is_rejected(self, env: Env, name: str) -> None:
        """A task without a name is refused and nothing is stored."""
        with pytest.raises(EmptyNameError):
            env.journal.add_task(name, log_date=MONDAY)
        assert env.journal.get_daily_log(MONDAY).entries == []

    def test_unknown_id_is_rejected_everywhere(self, env: Env) -> None:
        """Every ID-based operation fails cleanly on an unknown ID."""
        env.journal.add_task("Existe", log_date=MONDAY)

        for action in ("get_entry", "complete_task", "delete_entry"):
            with pytest.raises(EntryNotFoundError):
                getattr(env.journal, action)("id-inexistant")
        assert len(env.journal.get_daily_log(MONDAY)) == 1

    def test_invalid_log_date_is_rejected(self, env: Env) -> None:
        """A log date that is not a ``date`` raises InvalidDateError."""
        with pytest.raises(InvalidDateError):
            env.journal.add_task("Tâche", log_date="2026-12-07")  # type: ignore[arg-type]
        assert env.journal.daily_logs == []

    def test_deleted_entry_is_really_gone(self, env: Env) -> None:
        """A deleted entry can no longer be used."""
        task = env.journal.add_task("Temporaire", log_date=MONDAY)
        env.journal.delete_entry(task.id)

        with pytest.raises(EntryNotFoundError):
            env.journal.complete_task(task.id)

    def test_all_errors_share_the_library_base_class(
        self, env: Env
    ) -> None:
        """Callers can catch every library error with ``BujoError``."""
        with pytest.raises(BujoError):
            env.journal.add_task("", log_date=MONDAY)
        with pytest.raises(BujoError):
            env.journal.delete_entry("id-inexistant")


class TestLogFiles:
    """User actions and errors are traced in the right log files."""

    def test_actions_are_written_to_debug_log(self, env: Env) -> None:
        """Adding, completing and deleting are traced in ``debug.log``."""
        task = env.journal.add_task("Réviser", log_date=MONDAY)
        env.journal.complete_task(task.id)
        env.journal.delete_entry(task.id)

        content = env.debug_text()
        assert "Added task 'Réviser'" in content
        assert "Completed task 'Réviser'" in content
        assert "Deleted task 'Réviser'" in content
        assert task.id in content

    def test_successful_actions_do_not_reach_error_log(
        self, env: Env
    ) -> None:
        """A session without mistakes leaves ``errors.log`` empty."""
        task = env.journal.add_task("Tout va bien", log_date=MONDAY)
        env.journal.complete_task(task.id)

        assert env.error_text() == ""

    def test_errors_are_written_to_both_logs(self, env: Env) -> None:
        """Each error appears in ``errors.log`` and in ``debug.log``."""
        with pytest.raises(EntryNotFoundError):
            env.journal.delete_entry("id-inexistant")
        task = env.journal.add_task("Finie", log_date=MONDAY)
        env.journal.cancel_task(task.id)
        with pytest.raises(InvalidStateTransitionError):
            env.journal.complete_task(task.id)
        with pytest.raises(EmptyNameError):
            env.journal.add_task("", log_date=MONDAY)

        errors = env.error_text().splitlines()
        assert len(errors) == 3
        assert all("| ERROR" in line for line in errors)
        assert "id-inexistant" in errors[0]
        assert "Cannot complete task 'Finie'" in errors[1]
        assert "Cannot add task" in errors[2]
        for line in errors:
            assert line in env.debug_text()

    def test_log_files_are_utf8(self, env: Env) -> None:
        """Accented names are written without encoding errors."""
        env.journal.add_note("Café à 10h — réunion", log_date=MONDAY)

        assert "Café à 10h — réunion" in env.debug_text()
