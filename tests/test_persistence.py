"""Tests for the secure JSON persistence of the journal."""

import copy
import json
import os
import stat
import sys
from collections.abc import Callable, Iterator
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import pytest

from bujo.exceptions import BujoError, PersistenceError
from bujo.journal import BulletJournal
from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    reset_logging,
    setup_logging,
)
from bujo.models import Event, IndexKind, Note, Signifier, Task, TaskStatus
from bujo.persistence import (
    FORMAT_NAME,
    FORMAT_VERSION,
    SUPPORTED_VERSIONS,
    JsonStorage,
    entry_from_dict,
    journal_from_dict,
    journal_to_dict,
)
from bujo.persistence import json_storage

MONDAY: date = date(2026, 12, 7)
TUESDAY: date = date(2026, 12, 8)

Document = dict[str, Any]


def _snapshot(journal: BulletJournal) -> list[list[dict[str, Any]]]:
    """Return the serialized entries of every daily then monthly log."""
    return [
        [entry.to_dict() for entry in log.entries]
        for log in [*journal.daily_logs, *journal.monthly_logs]
    ]


@pytest.fixture
def journal() -> BulletJournal:
    """Build a journal using every entry type and task status."""
    journal = BulletJournal()
    revise = journal.add_task("Réviser Python", "Chapitre POO", MONDAY)
    revise.add_signifier(Signifier.PRIORITY)
    journal.complete_task(revise.id)
    old = journal.add_task("Vieille idée", log_date=MONDAY)
    journal.cancel_task(old.id)
    journal.add_task("Courses", log_date=TUESDAY)
    journal.add_event(
        "Partiel", date(2026, 12, 15), "Amphi A", time(9, 30), TUESDAY
    )
    journal.add_event("Anniversaire", date(2026, 12, 20), log_date=TUESDAY)
    note = journal.add_note("Idée", "Ajouter une CLI", TUESDAY)
    note.add_signifier(Signifier.IDEA)
    # Monthly Logs : une tâche faite en décembre, une autre migrée en janvier.
    rent = journal.add_monthly_task("Payer le loyer", 2026, 12)
    journal.complete_task(rent.id)
    journal.add_monthly_task("Réserver le train", 2026, 12, "Pour Noël")
    journal.migrate_month(2026, 12)
    # Collections : une avec des entrées d'un jour et d'un mois, une vide.
    python = journal.create_collection("Projet Python", "À rendre le 15")
    journal.add_to_collection(python.id, note.id)
    journal.add_to_collection(python.id, revise.id)
    journal.add_to_collection(python.id, rent.id)
    journal.create_collection("Lecture")
    # Future Log : une tâche notée directement pour mars 2027.
    journal.add_future_task("Renouveler le passeport", 2027, 3)
    return journal


@pytest.fixture
def document(journal: BulletJournal) -> Document:
    """Return a valid serialized document of the sample journal."""
    return journal_to_dict(journal)


@pytest.fixture
def storage(tmp_path: Path) -> JsonStorage:
    """Return a storage pointing to a file in a temporary directory."""
    return JsonStorage(tmp_path / "journal.json")


@pytest.fixture
def log_dir(tmp_path: Path) -> Iterator[Path]:
    """Enable file logging in a temporary directory."""
    directory = tmp_path / "logs"
    setup_logging(directory)
    yield directory
    reset_logging()


def _write(storage: JsonStorage, content: str | bytes) -> None:
    """Write raw content to the storage file, bypassing ``save``."""
    if isinstance(content, bytes):
        storage.path.write_bytes(content)
    else:
        storage.path.write_text(content, encoding="utf-8")


def _first_entry(document: Document) -> dict[str, Any]:
    """Return the first serialized entry of the document."""
    return document["daily_logs"][0]["entries"][0]


def _event_entry(document: Document) -> dict[str, Any]:
    """Return the serialized ``Partiel`` event of the document."""
    return document["daily_logs"][1]["entries"][1]


# ---------------------------------------------------------------------------
# Round trip
# ---------------------------------------------------------------------------


class TestRoundTrip:
    """Saving then loading gives back an identical journal."""

    def test_save_then_load_restores_everything(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """IDs, dates, statuses, signifiers and events are preserved."""
        storage.save(journal)
        loaded = storage.load()

        assert loaded is not journal
        assert _snapshot(loaded) == _snapshot(journal)

    def test_loaded_objects_have_the_right_types(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Each entry is rebuilt with its concrete class and values."""
        storage.save(journal)
        loaded = storage.load()

        monday, tuesday = loaded.daily_logs
        revise, old = monday.entries
        assert isinstance(revise, Task) and revise.status is TaskStatus.DONE
        assert Signifier.PRIORITY in revise.signifiers
        assert old.status is TaskStatus.CANCELLED
        exam = tuesday.entries[1]
        assert isinstance(exam, Event)
        assert exam.event_time == time(9, 30)
        assert isinstance(tuesday.entries[3], Note)

    def test_loaded_journal_is_fully_usable(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Operations by ID keep working on the reloaded journal."""
        storage.save(journal)
        loaded = storage.load()

        pending = loaded.pending_tasks()
        assert [task.name for task in pending] == [
            "Courses",
            "Réserver le train",
            "Renouveler le passeport",
        ]
        for task in pending:
            loaded.complete_task(task.id)
        assert loaded.pending_tasks() == []

    def test_empty_journal_round_trip(self, storage: JsonStorage) -> None:
        """An empty journal can be saved and reloaded."""
        storage.save(BulletJournal())
        loaded = storage.load()
        assert loaded.daily_logs == []
        assert loaded.monthly_logs == []
        assert loaded.collections == []

    def test_second_save_replaces_the_first(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Saving again overwrites the previous content."""
        storage.save(BulletJournal())
        storage.save(journal)
        assert _snapshot(storage.load()) == _snapshot(journal)

    def test_document_is_json_serializable(self, document: Document) -> None:
        """The document goes through ``json`` without loss."""
        assert json.loads(json.dumps(document)) == document

    def test_document_envelope(self, document: Document) -> None:
        """The document carries its format name, version and save time."""
        assert document["format"] == FORMAT_NAME
        assert document["version"] == FORMAT_VERSION
        datetime.fromisoformat(document["saved_at"])
        dates = [log["date"] for log in document["daily_logs"]]
        assert dates == ["2026-12-07", "2026-12-08"]
        months = [
            (log["year"], log["month"]) for log in document["monthly_logs"]
        ]
        assert months == [(2026, 12), (2027, 1)]


# ---------------------------------------------------------------------------
# File handling and security
# ---------------------------------------------------------------------------


class TestFileHandling:
    """Behaviour of ``JsonStorage`` on the file system."""

    def test_file_is_readable_json_in_utf8(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Accents are written as is, in a human-readable JSON file."""
        storage.save(journal)
        content = storage.path.read_text(encoding="utf-8")
        assert "Réviser Python" in content
        assert json.loads(content)["format"] == FORMAT_NAME

    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="Windows ne gère pas les permissions POSIX (0o600).",
    )
    def test_file_is_private_to_its_owner(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """The saved file is only readable and writable by its owner."""
        storage.save(journal)
        mode = stat.S_IMODE(storage.path.stat().st_mode)
        assert mode == json_storage.FILE_PERMISSIONS

    def test_parent_directories_are_created(self, tmp_path: Path) -> None:
        """Saving into a missing directory creates it."""
        storage = JsonStorage(tmp_path / "a" / "b" / "journal.json")
        storage.save(BulletJournal())
        assert storage.exists()

    def test_no_temporary_file_is_left(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Only the final file remains after a save."""
        storage.save(journal)
        assert os.listdir(storage.path.parent) == ["journal.json"]

    def test_exists_and_path(self, storage: JsonStorage) -> None:
        """``exists`` is false before the first save, true after."""
        assert storage.path.name == "journal.json"
        assert not storage.exists()
        storage.save(BulletJournal())
        assert storage.exists()

    @pytest.mark.parametrize(
        "name", ["journal.txt", "journal.pkl", "journal", "journal.json.bak"]
    )
    def test_non_json_extension_is_refused(
        self, tmp_path: Path, name: str
    ) -> None:
        """Only ``.json`` files can be used."""
        with pytest.raises(PersistenceError, match=r"\.json extension"):
            JsonStorage(tmp_path / name)

    def test_extension_check_ignores_case(self, tmp_path: Path) -> None:
        """``.JSON`` is accepted."""
        assert JsonStorage(tmp_path / "JOURNAL.JSON").path.suffix == ".JSON"

    def test_failed_save_keeps_previous_file(
        self,
        journal: BulletJournal,
        storage: JsonStorage,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """If the final move fails, the old save and folder stay clean."""
        storage.save(journal)
        before = storage.path.read_text(encoding="utf-8")

        def broken_replace(src: Any, dst: Any) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(json_storage.os, "replace", broken_replace)
        with pytest.raises(PersistenceError, match="disk full"):
            storage.save(BulletJournal())
        assert storage.path.read_text(encoding="utf-8") == before
        assert os.listdir(storage.path.parent) == ["journal.json"]

    def test_save_into_unusable_directory_fails(
        self, tmp_path: Path
    ) -> None:
        """A parent path that is a file makes the save fail cleanly."""
        blocker = tmp_path / "not_a_dir"
        blocker.write_text("x", encoding="utf-8")
        storage = JsonStorage(blocker / "journal.json")
        with pytest.raises(PersistenceError, match="Cannot save"):
            storage.save(BulletJournal())

    def test_missing_file(self, storage: JsonStorage) -> None:
        """Loading a file that does not exist raises PersistenceError."""
        with pytest.raises(PersistenceError, match="No journal file"):
            storage.load()

    def test_directory_instead_of_file(self, tmp_path: Path) -> None:
        """A directory named like the file is not loaded."""
        (tmp_path / "journal.json").mkdir()
        with pytest.raises(PersistenceError, match="No journal file"):
            JsonStorage(tmp_path / "journal.json").load()

    def test_too_large_file_is_refused_before_reading(
        self,
        storage: JsonStorage,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Files above the size limit are rejected."""
        storage.save(BulletJournal())
        monkeypatch.setattr(json_storage, "MAX_FILE_SIZE", 10)
        with pytest.raises(PersistenceError, match="too large"):
            storage.load()

    def test_unreadable_file(
        self,
        storage: JsonStorage,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """An OS error while reading becomes a PersistenceError."""
        storage.save(BulletJournal())

        def broken_read(self: Path, encoding: str) -> str:
            raise PermissionError("permission denied")

        monkeypatch.setattr(Path, "read_text", broken_read)
        with pytest.raises(PersistenceError, match="Cannot read"):
            storage.load()

    def test_not_utf8(self, storage: JsonStorage) -> None:
        """Bytes that are not UTF-8 are refused."""
        _write(storage, b"\xff\xfe\x00{}")
        with pytest.raises(PersistenceError, match="UTF-8"):
            storage.load()

    @pytest.mark.parametrize(
        "content", ["", "{", "not json", "{'format': 1}", "[1, 2,]"]
    )
    def test_malformed_json(self, storage: JsonStorage, content: str) -> None:
        """Syntactically invalid JSON is refused."""
        _write(storage, content)
        with pytest.raises(PersistenceError, match="not valid JSON"):
            storage.load()

    @pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
    def test_non_standard_constants_are_refused(
        self, storage: JsonStorage, constant: str
    ) -> None:
        """``NaN`` and ``Infinity`` are not accepted."""
        _write(storage, f'{{"version": {constant}}}')
        with pytest.raises(PersistenceError, match="Invalid JSON value"):
            storage.load()

    def test_duplicate_keys_are_refused(self, storage: JsonStorage) -> None:
        """A key repeated in an object could hide a tampered value."""
        _write(storage, '{"version": 1, "version": 2}')
        with pytest.raises(PersistenceError, match="Duplicate JSON key"):
            storage.load()

    def test_pickle_payload_is_just_invalid_json(
        self, storage: JsonStorage
    ) -> None:
        """A pickle file is never executed: it is simply not JSON."""
        _write(storage, b"\x80\x04\x95\x15\x00\x00\x00\x00\x00\x00\x00.")
        with pytest.raises(PersistenceError):
            storage.load()

    def test_errors_are_bujo_errors(self, storage: JsonStorage) -> None:
        """Callers can catch persistence errors with ``BujoError``."""
        with pytest.raises(BujoError):
            storage.load()


# ---------------------------------------------------------------------------
# Strict validation of the document
# ---------------------------------------------------------------------------


def _set(path: list[Any], value: Any) -> Callable[[Document], None]:
    """Return a mutator setting ``document[path...] = value``."""

    def mutate(document: Document) -> None:
        target: Any = document
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _delete(path: list[Any]) -> Callable[[Document], None]:
    """Return a mutator deleting ``document[path...]``."""

    def mutate(document: Document) -> None:
        target: Any = document
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]

    return mutate


ENTRY = ["daily_logs", 0, "entries", 0]
EVENT = ["daily_logs", 1, "entries", 1]
MONTH = ["monthly_logs", 0]
MONTH_ENTRY = [*MONTH, "entries", 0]
COLLECTION = ["collections", 1]  # "Projet Python", après "Lecture"

INVALID_DOCUMENTS: dict[str, tuple[Callable[[Document], None], str]] = {
    # Enveloppe
    "unknown format": (_set(["format"], "other-app"), "document.format"),
    "future version": (_set(["version"], 5), "unsupported version"),
    "missing version": (_delete(["version"]), "missing field"),
    "version as text": (_set(["version"], "1"), "unsupported version"),
    "version as bool": (_set(["version"], True), "unsupported version"),
    "version as list": (_set(["version"], [3]), "unsupported version"),
    "missing daily_logs": (_delete(["daily_logs"]), "missing field"),
    "extra top field": (_set(["admin"], True), "unknown field"),
    "bad saved_at": (_set(["saved_at"], "hier"), "saved_at"),
    "daily_logs not list": (_set(["daily_logs"], {}), "expected a list"),
    # Logs quotidiens
    "log not object": (_set(["daily_logs", 0], "x"), "expected an object"),
    "log missing date": (_delete(["daily_logs", 0, "date"]), "missing"),
    "log bad date": (_set(["daily_logs", 0, "date"], "07/12/2026"), "date"),
    "log compact date": (
        _set(["daily_logs", 0, "date"], "20261207"),
        "YYYY-MM-DD",
    ),
    "log date not text": (
        _set(["daily_logs", 0, "date"], 20261207),
        "expected a string",
    ),
    "entries not list": (
        _set(["daily_logs", 0, "entries"], "x"),
        "expected a list",
    ),
    # Entrées : structure
    "entry not object": (_set(ENTRY, ["x"]), "expected an object"),
    "unknown entry type": (
        _set([*ENTRY, "entry_type"], "reminder"),
        "unknown entry type",
    ),
    "entry type as list": (
        _set([*ENTRY, "entry_type"], ["task"]),
        "unknown entry type",
    ),
    "missing name": (_delete([*ENTRY, "name"]), "missing field"),
    "extra entry field": (_set([*ENTRY, "owner"], "x"), "unknown field"),
    # Entrées : types et valeurs
    "name not text": (_set([*ENTRY, "name"], 42), "expected a string"),
    "empty name": (_set([*ENTRY, "name"], "   "), "name"),
    "id not text": (_set([*ENTRY, "id"], None), "expected a string"),
    "empty id": (_set([*ENTRY, "id"], ""), "ID"),
    "description null": (_set([*ENTRY, "description"], None), "string"),
    "category not text": (_set([*ENTRY, "category"], 3), "category"),
    "bad created_at": (_set([*ENTRY, "created_at"], "now"), "created_at"),
    "bad log_date": (_set([*ENTRY, "log_date"], "2026-13-01"), "log_date"),
    "unknown status": (_set([*ENTRY, "status"], "paused"), "status"),
    "signifiers not list": (_set([*ENTRY, "signifiers"], "*"), "list"),
    "unknown signifier": (_set([*ENTRY, "signifiers"], ["#"]), "signifier"),
    "bad event_date": (_set([*EVENT, "event_date"], "x"), "event_date"),
    "bad event_time": (_set([*EVENT, "event_time"], "25:00"), "event_time"),
    "event_time number": (_set([*EVENT, "event_time"], 930), "string"),
    # Monthly Logs
    "missing monthly_logs": (_delete(["monthly_logs"]), "missing field"),
    "monthly_logs not list": (_set(["monthly_logs"], {}), "expected a list"),
    "month not object": (_set(MONTH, "2026-12"), "expected an object"),
    "month missing year": (_delete([*MONTH, "year"]), "missing field"),
    "month extra field": (_set([*MONTH, "days"], []), "unknown field"),
    "year as text": (_set([*MONTH, "year"], "2026"), "expected an integer"),
    "month as bool": (_set([*MONTH, "month"], True), "expected an integer"),
    "month 13": (_set([*MONTH, "month"], 13), "Invalid month"),
    "month 0": (_set([*MONTH, "month"], 0), "Invalid month"),
    "month entries not list": (
        _set([*MONTH, "entries"], None),
        "expected a list",
    ),
    "bad monthly entry": (
        _set([*MONTH_ENTRY, "status"], "paused"),
        r"monthly_logs\[0\]\.entries\[0\]\.status",
    ),
    # Collections
    "missing collections": (_delete(["collections"]), "missing field"),
    "collections not list": (_set(["collections"], {}), "expected a list"),
    "collection not object": (_set(COLLECTION, "x"), "expected an object"),
    "collection missing name": (
        _delete([*COLLECTION, "name"]),
        "missing field",
    ),
    "collection extra field": (
        _set([*COLLECTION, "entries"], []),
        "unknown field",
    ),
    "collection name not text": (
        _set([*COLLECTION, "name"], 3),
        r"collections\[1\]\.name",
    ),
    "collection empty name": (
        _set([*COLLECTION, "name"], " "),
        r"collections\[1\]: ",
    ),
    "collection id null": (
        _set([*COLLECTION, "id"], None),
        "expected a string",
    ),
    "collection bad created_at": (
        _set([*COLLECTION, "created_at"], "hier"),
        "ISO datetime",
    ),
    "entry_ids not list": (
        _set([*COLLECTION, "entry_ids"], "x"),
        "expected a list",
    ),
    "entry_id not text": (
        _set([*COLLECTION, "entry_ids", 0], ["x"]),
        "expected a string",
    ),
    "unknown entry_id": (
        _set([*COLLECTION, "entry_ids", 0], "inconnu"),
        r"collections\[1\]\.entry_ids\[0\]: unknown entry",
    ),
    # Future Log
    "future_log not object": (_set(["future_log"], []), "expected an object"),
    "future_log extra field": (
        _set(["future_log", "months"], []),
        "unknown field",
    ),
    "future entries not list": (
        _set(["future_log", "entries"], None),
        "expected a list",
    ),
    "future entry mid-month": (
        _set(["future_log", "entries", 0, "log_date"], "2027-03-15"),
        "does not match the future log",
    ),
    # Cohérence
    "entry in wrong log": (
        _set([*ENTRY, "log_date"], "2026-12-08"),
        "does not match",
    ),
    "entry in wrong month": (
        _set([*MONTH_ENTRY, "log_date"], "2027-01-01"),
        "does not match the monthly log 2026-12",
    ),
}


class TestStrictValidation:
    """Every corrupted or tampered document is refused."""

    @pytest.mark.parametrize(
        ("mutate", "message"),
        list(INVALID_DOCUMENTS.values()),
        ids=list(INVALID_DOCUMENTS),
    )
    def test_invalid_document_is_refused(
        self,
        document: Document,
        mutate: Callable[[Document], None],
        message: str,
    ) -> None:
        """``journal_from_dict`` raises a precise PersistenceError."""
        mutate(document)
        with pytest.raises(PersistenceError, match=message):
            journal_from_dict(document)

    @pytest.mark.parametrize("value", [None, [], "journal", 3])
    def test_document_must_be_an_object(self, value: Any) -> None:
        """The top-level JSON value must be an object."""
        with pytest.raises(PersistenceError, match="expected an object"):
            journal_from_dict(value)

    def test_duplicate_daily_log_is_refused(self, document: Document) -> None:
        """The same date cannot appear twice."""
        document["daily_logs"].append(
            {"date": "2026-12-07", "entries": []}
        )
        with pytest.raises(PersistenceError, match="duplicate daily log"):
            journal_from_dict(document)

    def test_duplicate_id_across_logs_is_refused(
        self, document: Document
    ) -> None:
        """An ID must be unique in the whole journal."""
        clone = copy.deepcopy(_first_entry(document))
        clone["log_date"] = "2026-12-08"
        document["daily_logs"][1]["entries"].append(clone)
        with pytest.raises(PersistenceError, match="duplicate ID"):
            journal_from_dict(document)

    def test_error_message_locates_the_problem(
        self, document: Document
    ) -> None:
        """The message says where the bad value is."""
        _event_entry(document)["event_time"] = "25:00"
        with pytest.raises(
            PersistenceError, match=r"daily_logs\[1\]\.entries\[1\]"
        ):
            journal_from_dict(document)

    def test_model_error_is_chained(self, document: Document) -> None:
        """A business rule violation keeps its original cause."""
        _first_entry(document)["name"] = ""
        with pytest.raises(PersistenceError) as info:
            journal_from_dict(document)
        assert isinstance(info.value.__cause__, BujoError)

    def test_tampered_file_is_refused_on_load(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """A valid save edited by hand into an invalid state is refused."""
        storage.save(journal)
        document = json.loads(storage.path.read_text(encoding="utf-8"))
        _first_entry(document)["status"] = "hacked"
        _write(storage, json.dumps(document))
        with pytest.raises(PersistenceError, match="status"):
            storage.load()


# ---------------------------------------------------------------------------
# Monthly Logs and format versions
# ---------------------------------------------------------------------------


class TestMonthlyLogs:
    """Monthly logs survive a save and a reload."""

    def test_monthly_tasks_are_not_lost(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Statuses and IDs of monthly tasks are restored."""
        storage.save(journal)
        december, january = storage.load().monthly_logs

        assert december.label == "2026-12"
        rent, train = december.entries
        assert rent.status is TaskStatus.DONE
        assert train.status is TaskStatus.MIGRATED
        (copy_in_january,) = january.entries
        assert copy_in_january.name == "Réserver le train"
        assert copy_in_january.description == "Pour Noël"
        assert copy_in_january.status is TaskStatus.TODO
        assert copy_in_january.log_date == date(2027, 1, 1)
        assert copy_in_january.id != train.id

    def test_migration_keeps_working_after_reload(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """A reloaded month can be migrated again."""
        storage.save(journal)
        loaded = storage.load()

        (moved,) = loaded.migrate_month(2027, 1)
        assert moved.log_date == date(2027, 2, 1)
        assert [log.label for log in loaded.monthly_logs] == [
            "2026-12",
            "2027-01",
            "2027-02",
        ]

    def test_empty_monthly_log_is_kept(self, storage: JsonStorage) -> None:
        """A month opened without any entry is saved too."""
        journal = BulletJournal()
        journal.get_monthly_log(2027, 3)
        storage.save(journal)
        (march,) = storage.load().monthly_logs
        assert (march.year, march.month, len(march)) == (2027, 3, 0)

    def test_duplicate_monthly_log_is_refused(
        self, document: Document
    ) -> None:
        """The same month cannot appear twice."""
        document["monthly_logs"].append(
            {"year": 2026, "month": 12, "entries": []}
        )
        with pytest.raises(
            PersistenceError, match="duplicate monthly log 2026-12"
        ):
            journal_from_dict(document)

    def test_duplicate_id_between_day_and_month_is_refused(
        self, document: Document
    ) -> None:
        """An ID used in a daily log cannot be reused in a monthly log."""
        clone = copy.deepcopy(_first_entry(document))
        clone["log_date"] = "2026-12-01"
        document["monthly_logs"][0]["entries"].append(clone)
        with pytest.raises(PersistenceError, match="duplicate ID"):
            journal_from_dict(document)

    def test_invalid_month_does_not_reach_error_log(
        self, document: Document, log_dir: Path
    ) -> None:
        """A bad month in a file is a file error, not a user error."""
        document["monthly_logs"][0]["month"] = 13
        with pytest.raises(PersistenceError) as info:
            journal_from_dict(document)
        assert isinstance(info.value.__cause__, BujoError)
        errors = (log_dir / ERROR_LOG_FILENAME).read_text(encoding="utf-8")
        assert "monthly log" not in errors


class TestCollections:
    """Collections survive a save and a reload."""

    def test_collections_are_not_lost(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Metadata and the order of the entries are restored."""
        storage.save(journal)
        loaded = storage.load()

        assert [c.to_dict() for c in loaded.collections] == [
            c.to_dict() for c in journal.collections
        ]
        reading, python = loaded.collections
        assert (reading.name, len(reading)) == ("Lecture", 0)
        assert [entry.name for entry in python] == [
            "Idée",
            "Réviser Python",
            "Payer le loyer",
        ]

    def test_entries_are_shared_with_the_logs(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """A collection holds the very same objects as the logs."""
        storage.save(journal)
        loaded = storage.load()

        python = loaded.collections[1]
        for entry in python:
            assert loaded.get_entry(entry.id) is entry

    def test_entries_are_written_once(self, document: Document) -> None:
        """Collections only store IDs, entries stay in the logs."""
        python = document["collections"][1]
        assert "entries" not in python
        assert len(python["entry_ids"]) == 3
        assert all(isinstance(item, str) for item in python["entry_ids"])

    def test_index_is_rebuilt(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """The index of the reloaded journal lists the same pages."""
        storage.save(journal)
        assert storage.load().index.to_dict() == journal.index.to_dict()

    def test_duplicate_collection_is_refused(self, document: Document) -> None:
        """Two collections cannot share an ID."""
        document["collections"].append(
            copy.deepcopy(document["collections"][0])
        )
        with pytest.raises(PersistenceError, match="duplicate collection"):
            journal_from_dict(document)

    def test_duplicate_entry_is_refused(self, document: Document) -> None:
        """A collection cannot reference the same entry twice."""
        entry_ids = document["collections"][1]["entry_ids"]
        entry_ids.append(entry_ids[0])
        with pytest.raises(PersistenceError, match="duplicate entry"):
            journal_from_dict(document)

    def test_unloadable_journal_is_not_saved(
        self, journal: BulletJournal, storage: JsonStorage, log_dir: Path
    ) -> None:
        """A dangling reference is refused and the last save is kept."""
        storage.save(journal)
        before = storage.path.read_bytes()
        # Retrait direct dans le log : la collection n'est pas prévenue,
        # contrairement à journal.delete_entry().
        monday = journal.get_daily_log(MONDAY)
        monday.remove_entry(monday.entries[0].id)

        with pytest.raises(PersistenceError, match="Projet Python"):
            storage.save(journal)
        assert storage.path.read_bytes() == before
        errors = (log_dir / ERROR_LOG_FILENAME).read_text(encoding="utf-8")
        assert "Cannot save journal to" in errors


class TestFutureLog:
    """The future log survives a save and a reload."""

    def test_planned_tasks_are_not_lost(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """Entries keep their month, status and ID."""
        task = journal.add_task("Réserver l'hôtel", log_date=TUESDAY)
        planned = journal.schedule_task(task.id, 2027, 7)
        storage.save(journal)
        loaded = storage.load()

        future_log = loaded.get_future_log()
        assert [e.to_dict() for e in future_log] == [
            e.to_dict() for e in journal.get_future_log()
        ]
        assert future_log.months() == [(2027, 3), (2027, 7)]
        assert loaded.get_entry(task.id).status is TaskStatus.SCHEDULED
        assert loaded.get_entry(planned.id).status is TaskStatus.TODO

    def test_reloaded_month_can_start(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """A planned month can still be moved to its monthly log."""
        storage.save(journal)
        loaded = storage.load()

        (moved,) = loaded.migrate_future_month(2027, 3)
        assert moved.name == "Renouveler le passeport"
        assert moved.id in loaded.get_monthly_log(2027, 3)

    def test_never_opened_future_log_stays_absent(
        self, storage: JsonStorage
    ) -> None:
        """Saving does not create a future log, nor add it to the index."""
        journal = BulletJournal()
        journal.add_task("Seule", log_date=MONDAY)
        storage.save(journal)

        saved = json.loads(storage.path.read_text(encoding="utf-8"))
        assert saved["future_log"] is None
        assert storage.load().index.to_dict() == journal.index.to_dict()

    def test_empty_future_log_is_kept(self, storage: JsonStorage) -> None:
        """An opened but empty future log stays in the index."""
        journal = BulletJournal()
        journal.get_future_log()
        storage.save(journal)

        loaded = storage.load()
        assert loaded.index.to_dict() == journal.index.to_dict()
        assert len(loaded.get_future_log()) == 0

    def test_collection_can_hold_a_planned_task(
        self, journal: BulletJournal, storage: JsonStorage
    ) -> None:
        """A collection may reference an entry of the future log."""
        trip = journal.create_collection("Voyage")
        (passport,) = journal.get_future_log().entries
        journal.add_to_collection(trip.id, passport.id)
        storage.save(journal)

        loaded = storage.load()
        (reloaded_trip,) = [c for c in loaded.collections if c.id == trip.id]
        assert reloaded_trip.entries == [loaded.get_entry(passport.id)]

    def test_duplicate_id_with_a_log_is_refused(
        self, document: Document
    ) -> None:
        """An ID of a daily log cannot be reused in the future log."""
        clone = copy.deepcopy(_first_entry(document))
        clone["log_date"] = "2027-05-01"
        document["future_log"]["entries"].append(clone)
        with pytest.raises(PersistenceError, match="duplicate ID"):
            journal_from_dict(document)


class TestFormatVersions:
    """Old saves stay readable after the format evolves."""

    @staticmethod
    def _as_version_1(document: Document) -> Document:
        """Turn a current document into a version 1 document."""
        del document["future_log"]
        del document["collections"]
        del document["monthly_logs"]
        document["version"] = 1
        return document

    @staticmethod
    def _as_version_2(document: Document) -> Document:
        """Turn a current document into a version 2 document."""
        del document["future_log"]
        del document["collections"]
        document["version"] = 2
        return document

    @staticmethod
    def _as_version_3(document: Document) -> Document:
        """Turn a current document into a version 3 document."""
        del document["future_log"]
        document["version"] = 3
        return document

    def test_current_version_is_supported(self) -> None:
        """The written version is one of the readable versions."""
        assert FORMAT_VERSION == 4
        assert FORMAT_VERSION in SUPPORTED_VERSIONS

    def test_version_1_file_still_loads(
        self, journal: BulletJournal, document: Document, storage: JsonStorage
    ) -> None:
        """A save made before monthly logs gives back its daily logs."""
        _write(storage, json.dumps(self._as_version_1(document)))
        loaded = storage.load()

        assert loaded.monthly_logs == []
        assert [
            [entry.to_dict() for entry in log.entries]
            for log in loaded.daily_logs
        ] == [
            [entry.to_dict() for entry in log.entries]
            for log in journal.daily_logs
        ]

    def test_version_1_is_upgraded_on_next_save(
        self, document: Document, storage: JsonStorage
    ) -> None:
        """Saving a journal loaded from version 1 writes the new version."""
        _write(storage, json.dumps(self._as_version_1(document)))
        storage.save(storage.load())
        saved = json.loads(storage.path.read_text(encoding="utf-8"))
        assert saved["version"] == FORMAT_VERSION
        assert saved["monthly_logs"] == []
        assert saved["collections"] == []
        assert saved["future_log"] is None

    def test_version_2_file_still_loads(
        self, journal: BulletJournal, document: Document, storage: JsonStorage
    ) -> None:
        """A save made before collections gives back every log."""
        _write(storage, json.dumps(self._as_version_2(document)))
        loaded = storage.load()
        assert _snapshot(loaded) == _snapshot(journal)
        assert loaded.collections == []

    def test_version_3_file_still_loads(
        self, journal: BulletJournal, document: Document, storage: JsonStorage
    ) -> None:
        """A save made before the future log keeps logs and collections."""
        _write(storage, json.dumps(self._as_version_3(document)))
        loaded = storage.load()
        assert _snapshot(loaded) == _snapshot(journal)
        assert [c.to_dict() for c in loaded.collections] == [
            c.to_dict() for c in journal.collections
        ]
        assert not loaded.index.items(IndexKind.FUTURE)

    def test_version_3_cannot_contain_a_future_log(
        self, document: Document
    ) -> None:
        """The future log did not exist in version 3."""
        document["version"] = 3
        with pytest.raises(PersistenceError, match="unknown field"):
            journal_from_dict(document)

    def test_version_2_cannot_contain_collections(
        self, document: Document
    ) -> None:
        """Collections did not exist in version 2."""
        document["version"] = 2
        with pytest.raises(PersistenceError, match="unknown field"):
            journal_from_dict(document)

    def test_version_1_cannot_contain_monthly_logs(
        self, document: Document
    ) -> None:
        """Monthly logs did not exist in version 1."""
        document["version"] = 1
        with pytest.raises(PersistenceError, match="unknown field"):
            journal_from_dict(document)


class TestEntryFromDict:
    """Direct use of ``entry_from_dict`` on single entries."""

    @pytest.mark.parametrize(
        "entry",
        [
            Task("Tâche", status=TaskStatus.MIGRATED, category="Pro"),
            Event("Concert", date(2026, 12, 31), event_time=time(21, 0)),
            Event("Férié", date(2026, 12, 25)),
            Note("Note", signifiers=[Signifier.IDEA, Signifier.PRIORITY]),
        ],
        ids=["task", "event", "event-without-time", "note"],
    )
    def test_round_trip_of_each_entry_type(self, entry: Any) -> None:
        """``entry_from_dict(entry.to_dict())`` rebuilds the same entry."""
        rebuilt = entry_from_dict(entry.to_dict())
        assert type(rebuilt) is type(entry)
        assert rebuilt.to_dict() == entry.to_dict()

    def test_default_location_in_message(self) -> None:
        """Without ``where``, errors refer to ``entry``."""
        with pytest.raises(PersistenceError, match="at entry"):
            entry_from_dict({"entry_type": "task"})


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


class TestLogging:
    """Saves and loads are traced in the log files."""

    def test_success_is_traced_in_debug_log(
        self, journal: BulletJournal, storage: JsonStorage, log_dir: Path
    ) -> None:
        """Save and load appear in ``debug.log``, not in ``errors.log``."""
        storage.save(journal)
        storage.load()

        debug = (log_dir / DEBUG_LOG_FILENAME).read_text(encoding="utf-8")
        errors = (log_dir / ERROR_LOG_FILENAME).read_text(encoding="utf-8")
        assert "Saved journal to" in debug
        assert "Loaded journal from" in debug
        assert "(2 daily logs, 2 monthly logs, 2 collections)" in debug
        assert "journal.json" not in errors

    def test_load_failure_is_traced_in_error_log(
        self, storage: JsonStorage, log_dir: Path
    ) -> None:
        """A failed load is written to ``errors.log``."""
        _write(storage, "{")
        with pytest.raises(PersistenceError):
            storage.load()

        errors = (log_dir / ERROR_LOG_FILENAME).read_text(encoding="utf-8")
        assert "Cannot load journal from" in errors

    def test_save_failure_is_traced_in_error_log(
        self, tmp_path: Path, log_dir: Path
    ) -> None:
        """A failed save is written to ``errors.log``."""
        blocker = tmp_path / "not_a_dir"
        blocker.write_text("x", encoding="utf-8")
        with pytest.raises(PersistenceError):
            JsonStorage(blocker / "journal.json").save(BulletJournal())

        errors = (log_dir / ERROR_LOG_FILENAME).read_text(encoding="utf-8")
        assert "Cannot save journal to" in errors
