"""End-to-end scenarios of the Bullet Journal library (Levels 1 to 3).

Unlike unit tests, these tests drive the whole stack through the public
``BulletJournal`` facade, with real file logging enabled, to check that
models, logs, migration, collections, display, export, persistence and
logging work together.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path

import pytest

from bujo.display import (
    format_calendar,
    format_collection,
    format_index,
    format_log,
)
from bujo.exceptions import (
    BujoError,
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidStateTransitionError,
    PersistenceError,
)
from bujo.export import month_to_markdown, write_markdown
from bujo.journal import BulletJournal
from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    reset_logging,
    setup_logging,
)
from bujo.models import Entry, Event, IndexKind, Note, Signifier, TaskStatus
from bujo.persistence import FORMAT_VERSION, JsonStorage
from bujo.search import search_entries

MONDAY: date = date(2026, 12, 7)
TUESDAY: date = date(2026, 12, 8)
WEDNESDAY: date = date(2026, 12, 9)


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


# ---------------------------------------------------------------------------
# Level 2: monthly logs, migration, signifiers and display
# ---------------------------------------------------------------------------


def _all_entries(journal: BulletJournal) -> list[Entry]:
    """Return every entry of the journal, log by log."""
    logs = [*journal.daily_logs, *journal.monthly_logs]
    if journal.index.items(IndexKind.FUTURE):
        logs.append(journal.get_future_log())
    return [entry for log in logs for entry in log]


class TestMigration:
    """Unfinished tasks are carried over from day to day and month to month."""

    def test_end_of_day_migration(self, env: Env) -> None:
        """Pending tasks move to the next day, the rest stays behind."""
        journal = env.journal
        done = journal.add_task("Rendre le TP", log_date=MONDAY)
        late = journal.add_task("Lire le chapitre 3", log_date=MONDAY)
        note = journal.add_note("Penser au parapluie", log_date=MONDAY)
        journal.complete_task(done.id)

        (moved,) = journal.migrate_day(MONDAY, TUESDAY)

        assert late.status is TaskStatus.MIGRATED
        assert (moved.name, moved.log_date) == (late.name, TUESDAY)
        assert moved.status is TaskStatus.TODO and moved.id != late.id
        assert journal.get_daily_log(MONDAY).entries == [done, late, note]
        assert journal.pending_tasks() == [moved]
        assert "Migrated task 'Lire le chapitre 3'" in env.debug_text()

    def test_task_can_be_carried_over_several_times(self, env: Env) -> None:
        """A task postponed twice keeps only one pending copy."""
        journal = env.journal
        task = journal.add_task("Appeler le stage", log_date=MONDAY)
        second = journal.migrate_task(task.id, TUESDAY)
        third = journal.migrate_task(second.id, WEDNESDAY)

        assert [t.status for t in (task, second)] == [TaskStatus.MIGRATED] * 2
        assert journal.pending_tasks() == [third]

    def test_monthly_tasks_roll_over_to_next_month(self, env: Env) -> None:
        """At the end of the month, pending monthly tasks move on."""
        journal = env.journal
        rent = journal.add_monthly_task("Payer le loyer", 2026, 12)
        gifts = journal.add_monthly_task("Acheter les cadeaux", 2026, 12)
        journal.complete_task(rent.id)

        (moved,) = journal.migrate_month(2026, 12)

        assert gifts.status is TaskStatus.MIGRATED
        assert moved.log_date == date(2027, 1, 1)
        assert [log.label for log in journal.monthly_logs] == [
            "2026-12",
            "2027-01",
        ]

    def test_daily_task_can_go_to_a_monthly_log(self, env: Env) -> None:
        """A task with no precise day can be moved to the month."""
        journal = env.journal
        task = journal.add_task("Trier les photos", log_date=MONDAY)
        moved = journal.migrate_task_to_month(task.id, 2027, 1)

        assert moved.id in journal.get_monthly_log(2027, 1)
        assert journal.pending_tasks() == [moved]

    def test_refused_migration_changes_nothing(self, env: Env) -> None:
        """Migrating a finished task fails, is logged and has no effect."""
        journal = env.journal
        task = journal.add_task("Déjà fait", log_date=MONDAY)
        journal.complete_task(task.id)

        with pytest.raises(InvalidStateTransitionError):
            journal.migrate_task(task.id, TUESDAY)

        assert task.status is TaskStatus.DONE
        assert len(journal.get_daily_log(TUESDAY)) == 0
        assert "Cannot migrate entry" in env.error_text()


class TestRapidLogging:
    """Signifiers and statuses are shown with the Rapid Logging symbols."""

    def test_day_is_rendered_with_every_symbol(self, env: Env) -> None:
        """Each status and signifier gets its own symbol."""
        journal = env.journal
        todo = journal.add_task("À faire", log_date=MONDAY)
        done = journal.add_task("Fait", log_date=MONDAY)
        moved = journal.add_task("Reporté", log_date=MONDAY)
        idea = journal.add_note("Lancer un blog", log_date=MONDAY)
        journal.add_event(
            "Réunion", MONDAY, event_time=time(14, 0), log_date=MONDAY
        )
        journal.complete_task(done.id)
        journal.migrate_task(moved.id, TUESDAY)
        journal.add_signifier(todo.id, Signifier.PRIORITY)
        journal.add_signifier(idea.id, Signifier.IDEA)

        lines = format_log(journal.get_daily_log(MONDAY)).splitlines()

        assert lines[0] == "Daily Log — 2026-12-07"
        assert lines[2:] == [
            "* • À faire",
            "× Fait",
            "> Reporté",
            "! – Lancer un blog",
            "○ Réunion (14:00)",
        ]

    def test_signifier_follows_a_migrated_task(self, env: Env) -> None:
        """The copy keeps the priority of the original."""
        journal = env.journal
        task = journal.add_task("Urgent", log_date=MONDAY)
        journal.add_signifier(task.id, Signifier.PRIORITY)
        moved = journal.migrate_task(task.id, TUESDAY)

        assert Signifier.PRIORITY in moved.signifiers
        journal.remove_signifier(moved.id, Signifier.PRIORITY)
        assert format_log(journal.get_daily_log(TUESDAY)).endswith("• Urgent")

    def test_month_calendar_shows_events_of_every_log(self, env: Env) -> None:
        """Events written on any day appear on their own date."""
        journal = env.journal
        journal.add_event(
            "Partiel", date(2026, 12, 15), "Amphi A", time(9, 30), MONDAY
        )
        journal.add_event("Noël", date(2026, 12, 25), log_date=TUESDAY)

        calendar = journal.get_month_calendar(2026, 12)
        lines = format_calendar(calendar).splitlines()

        assert len(lines) == 31
        assert "○ Partiel (09:30)" in lines[14]
        assert "○ Noël" in lines[24]


# ---------------------------------------------------------------------------
# Level 3: future log, collections, search, export and persistence
# ---------------------------------------------------------------------------


class TestFutureLog:
    """Tasks are planned for later months, then brought back in time."""

    def test_schedule_then_start_the_month(self, env: Env) -> None:
        """A scheduled task waits in the future log until its month."""
        journal = env.journal
        task = journal.add_task("Renouveler le passeport", log_date=MONDAY)
        planned = journal.schedule_task(task.id, 2027, 3)

        assert task.status is TaskStatus.SCHEDULED
        assert format_log(journal.get_daily_log(MONDAY)).endswith(
            "< Renouveler le passeport"
        )
        assert journal.get_future_log().months() == [(2027, 3)]

        (arrived,) = journal.migrate_future_month(2027, 3)

        assert planned.status is TaskStatus.MIGRATED
        assert arrived.id in journal.get_monthly_log(2027, 3)
        assert journal.pending_tasks() == [arrived]
        assert "Scheduled task 'Renouveler le passeport'" in env.debug_text()

    def test_cannot_schedule_in_the_past(self, env: Env) -> None:
        """Scheduling to the current or an earlier month is refused."""
        journal = env.journal
        task = journal.add_task("Trop tard", log_date=MONDAY)

        with pytest.raises(InvalidDateError):
            journal.schedule_task(task.id, 2026, 12)

        assert task.status is TaskStatus.TODO
        assert "Cannot schedule entry" in env.error_text()


class TestCollections:
    """Thematic pages gather entries from any log."""

    def test_project_collection(self, env: Env) -> None:
        """A collection follows its tasks across migration and deletion."""
        journal = env.journal
        project = journal.create_collection("Projet Python", "Rendu le 15")
        code = journal.add_task("Coder la persistance", log_date=MONDAY)
        slides = journal.add_task("Faire les slides", log_date=MONDAY)
        journal.add_to_collection(project.id, code.id)
        journal.add_to_collection(project.id, slides.id)

        moved = journal.migrate_task(code.id, TUESDAY)
        journal.delete_entry(slides.id)

        assert project.entries == [code, moved]
        assert format_collection(project).splitlines()[2:] == [
            "> Coder la persistance",
            "• Coder la persistance",
        ]

    def test_index_lists_every_page(self, env: Env) -> None:
        """The index is kept up to date by the journal."""
        journal = env.journal
        journal.add_task("Lire", log_date=MONDAY)
        journal.add_monthly_task("Budget", 2026, 12)
        journal.add_future_task("Vacances", 2027, 7)
        journal.create_collection("Livres")

        assert format_index(journal.index).splitlines() == [
            "Future:",
            "  Future Log",
            "Monthly:",
            "  Monthly Log — 2026-12",
            "Daily:",
            "  Daily Log — 2026-12-07",
            "Collection:",
            "  Livres",
        ]


class TestSearch:
    """Entries of the whole journal can be filtered."""

    def test_search_across_logs(self, env: Env) -> None:
        """Criteria combine over daily, monthly and future entries."""
        journal = env.journal
        python = journal.add_task("Réviser Python", log_date=MONDAY)
        journal.add_task("Réviser l'anglais", log_date=TUESDAY)
        journal.add_note("Python 3.13 est sorti", log_date=TUESDAY)
        journal.add_monthly_task("Projet Python", 2026, 12)
        journal.add_signifier(python.id, Signifier.PRIORITY)
        journal.complete_task(python.id)
        entries = _all_entries(journal)

        names = [e.name for e in search_entries(entries, keyword="python")]
        assert names == [
            "Réviser Python",
            "Python 3.13 est sorti",
            "Projet Python",
        ]
        assert search_entries(
            entries,
            entry_type="task",
            status=TaskStatus.DONE,
            signifiers=[Signifier.PRIORITY],
        ) == [python]
        assert len(
            search_entries(entries, start_date=TUESDAY, end_date=TUESDAY)
        ) == 2


class TestExport:
    """A month can be exported as a Markdown file."""

    def test_month_is_written_to_a_markdown_file(
        self, env: Env, tmp_path: Path
    ) -> None:
        """The file holds the calendar, the monthly and the daily logs."""
        journal = env.journal
        journal.add_event("Partiel", date(2026, 12, 15), log_date=MONDAY)
        journal.add_monthly_task("Payer le loyer", 2026, 12)
        journal.add_task("Réviser", log_date=MONDAY)

        path = write_markdown(
            month_to_markdown(journal, 2026, 12), tmp_path / "decembre.md"
        )

        content = path.read_text(encoding="utf-8")
        assert content.startswith("# 2026-12")
        for heading in (
            "## Calendar",
            "## Monthly Log — 2026-12",
            "## Daily Log — 2026-12-07",
        ):
            assert heading in content
        assert "Payer le loyer" in content and "Réviser" in content


class TestPersistence:
    """A complete journal is saved, closed and reopened without loss."""

    @staticmethod
    def _rendered(journal: BulletJournal) -> list[str]:
        """Return the text rendering of every page of the journal."""
        pages = [format_log(log) for log in journal.daily_logs]
        pages += [format_log(log) for log in journal.monthly_logs]
        pages.append(format_log(journal.get_future_log()))
        pages += [format_collection(c) for c in journal.collections]
        pages.append(format_index(journal.index))
        return pages

    def test_full_journal_round_trip(self, env: Env, tmp_path: Path) -> None:
        """Every page looks the same and keeps working after a reload."""
        journal = env.journal
        task = journal.add_task("Réviser", "Chapitre POO", MONDAY)
        journal.add_signifier(task.id, Signifier.PRIORITY)
        journal.migrate_day(MONDAY, TUESDAY)
        journal.add_event(
            "Partiel", date(2026, 12, 15), "Amphi A", time(9, 30), TUESDAY
        )
        journal.add_note("Idée", "Ajouter une CLI", TUESDAY)
        journal.add_monthly_task("Payer le loyer", 2026, 12)
        passport = journal.add_task("Passeport", log_date=TUESDAY)
        planned = journal.schedule_task(passport.id, 2027, 3)
        trip = journal.create_collection("Voyage")
        journal.add_to_collection(trip.id, planned.id)
        storage = JsonStorage(tmp_path / "data" / "journal.json")

        storage.save(journal)
        loaded = storage.load()

        assert self._rendered(loaded) == self._rendered(journal)
        (reloaded_trip,) = loaded.collections
        assert reloaded_trip.entries == [loaded.get_entry(planned.id)]
        (arrived,) = loaded.migrate_future_month(2027, 3)
        assert arrived.name == "Passeport"
        assert "Saved journal to" in env.debug_text()
        assert "Loaded journal from" in env.debug_text()
        assert env.error_text() == ""

    def test_corrupted_file_is_refused_and_logged(
        self, env: Env, tmp_path: Path
    ) -> None:
        """A tampered save is refused with a clear error."""
        storage = JsonStorage(tmp_path / "journal.json")
        storage.save(env.journal)
        saved = storage.path.read_text(encoding="utf-8")
        version = f'"version": {FORMAT_VERSION}'
        assert version in saved
        storage.path.write_text(
            saved.replace(version, f'"version": "{FORMAT_VERSION}"'),
            encoding="utf-8",
        )

        with pytest.raises(PersistenceError, match="unsupported version"):
            storage.load()
        assert "Cannot load journal from" in env.error_text()
