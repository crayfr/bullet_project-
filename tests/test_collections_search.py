"""Unit tests for Collection, Index, and multi-criteria search_entries."""

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

import bujo
from bujo.exceptions import (
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidSignifierError,
    ValidationError,
)
from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    reset_logging,
    setup_logging,
)
from bujo.logs import DailyLog
from bujo.models import (
    Collection,
    Entry,
    EntryContainer,
    Event,
    Index,
    IndexItem,
    IndexKind,
    Note,
    Signifier,
    Task,
    TaskStatus,
)
from bujo.search import search_entries

DAY_1 = date(2026, 12, 8)
DAY_2 = date(2026, 12, 9)
DAY_3 = date(2026, 12, 10)
FIXED_CREATED_AT = datetime(2026, 12, 10, 9, 0, 0)


class TestCollection:
    """Tests for thematic ``Collection`` pages."""

    def test_top_level_export_and_uuid_defaults(self) -> None:
        """Export ``Collection`` at top level and assign a UUID4 by default."""
        assert bujo.Collection is Collection
        assert bujo.EntryContainer is EntryContainer
        with pytest.raises(TypeError):
            EntryContainer()  # type: ignore[abstract]
        first = Collection("Reading list")
        second = Collection("Groceries")
        assert isinstance(first, EntryContainer)
        assert first.id != second.id
        assert UUID(first.id).version == 4
        assert first.name == "Reading list"
        assert first.description == ""
        assert isinstance(first.created_at, datetime)
        assert first.entries == []
        assert first.entry_ids == []

    def test_explicit_metadata_and_read_only_properties(self) -> None:
        """Preserve explicit metadata and forbid mutating read-only fields."""
        col = Collection(
            name="Project",
            description="CY Tech BuJo",
            collection_id="col-1",
            created_at=FIXED_CREATED_AT,
        )
        assert col.id == "col-1"
        assert col.description == "CY Tech BuJo"
        assert col.created_at == FIXED_CREATED_AT
        assert "Project" in repr(col)

        for attr in ("id", "created_at", "entries"):
            with pytest.raises(AttributeError):
                setattr(col, attr, None)

    def test_validated_setters(self) -> None:
        """Validate updates to ``name`` and ``description``."""
        col = Collection("Initial", description="Old")
        col.name = "Renamed"
        col.description = "New"
        assert col.name == "Renamed"
        assert col.description == "New"

        with pytest.raises(EmptyNameError):
            col.name = "   "
        with pytest.raises(ValidationError):
            col.description = 123  # type: ignore[assignment]

    @pytest.mark.parametrize("bad_name", ["", "   ", "\t", None, 42])
    def test_invalid_name_raises(self, bad_name: Any) -> None:
        """Raise ``EmptyNameError`` for empty or non-string names."""
        with pytest.raises(EmptyNameError):
            Collection(bad_name)

    @pytest.mark.parametrize("bad_desc", [None, 123, ["a"]])
    def test_invalid_description_raises(self, bad_desc: Any) -> None:
        """Raise ``ValidationError`` for non-string descriptions."""
        with pytest.raises(ValidationError):
            Collection("Valid", description=bad_desc)

    @pytest.mark.parametrize("bad_id", ["", "  ", 99])
    def test_invalid_collection_id_raises(self, bad_id: Any) -> None:
        """Raise ``ValidationError`` for empty or non-string IDs."""
        with pytest.raises(ValidationError):
            Collection("Valid", collection_id=bad_id)

    def test_invalid_created_at_raises(self) -> None:
        """Raise ``InvalidDateError`` for non-datetime ``created_at``."""
        with pytest.raises(InvalidDateError):
            Collection("Valid", created_at=DAY_1)  # type: ignore[arg-type]

    def test_add_get_remove_and_multi_date_entries(self) -> None:
        """Store entries from any date by ID and preserve insertion order."""
        col = Collection("Reading list")
        t1 = Task("Read Clean Code", log_date=DAY_1)
        n1 = Note("Quote", log_date=DAY_3)
        assert col.add_entry(t1) is t1
        assert col.add_entry(n1) is n1

        assert len(col) == 2
        assert t1.id in col
        assert "missing" not in col
        assert col.entries == [t1, n1]
        assert list(col) == [t1, n1]
        assert col.get_entry(t1.id) is t1

        assert col.remove_entry(t1.id) is t1
        assert t1.id not in col
        assert len(col) == 1

    def test_add_invalid_or_duplicate_entry_raises(self) -> None:
        """Reject non-Entry items and duplicate entry IDs."""
        col = Collection("Projects")
        with pytest.raises(ValidationError):
            col.add_entry("not-an-entry")  # type: ignore[arg-type]

        task = Task("Write docs", log_date=DAY_1)
        col.add_entry(task)
        with pytest.raises(ValidationError):
            col.add_entry(task)

    def test_get_and_remove_missing_raises(self) -> None:
        """Raise ``EntryNotFoundError`` when entry ID is absent."""
        col = Collection("Empty")
        with pytest.raises(EntryNotFoundError):
            col.get_entry("missing")
        with pytest.raises(EntryNotFoundError):
            col.remove_entry("missing")

    def test_find_by_name_and_get_tasks(self) -> None:
        """Support case-insensitive name lookup and task status filtering."""
        col = Collection("Sprint")
        t_todo = col.add_entry(Task("Review", log_date=DAY_1))
        t_done = col.add_entry(
            Task("Deploy", status=TaskStatus.DONE, log_date=DAY_2)
        )
        n_other = col.add_entry(Note(" review ", log_date=DAY_3))

        assert col.find_by_name("REVIEW") == [t_todo, n_other]
        assert col.find_by_name("unknown") == []
        with pytest.raises(ValidationError):
            col.find_by_name(123)  # type: ignore[arg-type]

        assert col.get_tasks() == [t_todo, t_done]
        assert col.get_tasks(TaskStatus.DONE) == [t_done]
        with pytest.raises(ValidationError):
            col.get_tasks("done")  # type: ignore[arg-type]

    def test_to_dict_is_json_serializable(self) -> None:
        """Serialize collection metadata and referenced entry IDs to JSON."""
        col = Collection(
            name="Reading",
            description="Tech books",
            collection_id="col-read",
            created_at=FIXED_CREATED_AT,
        )
        note = Note(
            "DDIA",
            log_date=DAY_3,
            entry_id="note-1",
            created_at=FIXED_CREATED_AT,
        )
        col.add_entry(note)
        assert col.entry_ids == ["note-1"]
        payload = col.to_dict()
        assert payload == {
            "id": "col-read",
            "name": "Reading",
            "description": "Tech books",
            "created_at": "2026-12-10T09:00:00",
            "entry_ids": ["note-1"],
        }
        assert json.loads(json.dumps(payload)) == payload


class TestIndex:
    """Tests for the journal ``Index`` table of contents."""

    def test_top_level_exports_and_empty_index(self) -> None:
        """Export index types at top level and start empty."""
        assert bujo.Index is Index
        assert bujo.IndexItem is IndexItem
        assert bujo.IndexKind is IndexKind

        index = Index()
        assert len(index) == 0
        assert index.items() == []
        assert list(index) == []
        assert repr(index) == "Index(items=0)"

    def test_register_helpers_canonical_order_and_idempotence(self) -> None:
        """Sort items by section kind then key and update duplicates."""
        index = Index()
        col = Collection("Books", collection_id="col-b")

        index.add_daily_log(DAY_2)
        index.add_daily_log(DAY_1, title="Monday")
        index.add_collection(col)
        index.add_monthly_log(2026, 12)
        index.add_future_log()
        # Re-registering the same collection updates its title idempotently.
        col.name = "Books & Articles"
        updated = index.add_collection(col)

        assert updated == IndexItem(
            kind=IndexKind.COLLECTION,
            key="col-b",
            title="Books & Articles",
        )
        assert len(index) == 5
        assert (IndexKind.DAILY, "2026-12-08") in index
        assert (IndexKind.DAILY, "2026-01-01") not in index

        ordered = index.items()
        assert [(item.kind, item.key) for item in ordered] == [
            (IndexKind.FUTURE, "future"),
            (IndexKind.MONTHLY, "2026-12"),
            (IndexKind.DAILY, "2026-12-08"),
            (IndexKind.DAILY, "2026-12-09"),
            (IndexKind.COLLECTION, "col-b"),
        ]
        assert ordered[2].title == "Monday"
        assert list(index) == ordered
        assert index.items(IndexKind.DAILY) == [ordered[2], ordered[3]]

    def test_get_and_remove_items(self) -> None:
        """Retrieve and remove registered items, raising if missing."""
        index = Index()
        item = index.add_future_log("2027 Plans")
        assert index.get(IndexKind.FUTURE, "future") == item
        assert index.remove(IndexKind.FUTURE, "future") == item
        assert len(index) == 0

        with pytest.raises(EntryNotFoundError):
            index.get(IndexKind.FUTURE, "future")
        with pytest.raises(EntryNotFoundError):
            index.remove(IndexKind.DAILY, "2026-12-09")

    @pytest.mark.parametrize(
        ("bad_kind", "key", "title", "exc_cls"),
        [
            ("daily", "k", "t", ValidationError),
            (IndexKind.DAILY, "", "Title", EmptyNameError),
            (IndexKind.DAILY, "   ", "Title", EmptyNameError),
            (IndexKind.DAILY, "k", "", EmptyNameError),
            (IndexKind.DAILY, "k", None, EmptyNameError),
        ],
    )
    def test_register_validation_errors(
        self,
        bad_kind: Any,
        key: Any,
        title: Any,
        exc_cls: type[Exception],
    ) -> None:
        """Reject invalid kind, key, or title values."""
        index = Index()
        with pytest.raises(exc_cls):
            index.register(bad_kind, key, title)

    @pytest.mark.parametrize("bad_date", ["2026-12-09", FIXED_CREATED_AT, 1])
    def test_add_daily_log_invalid_date_raises(self, bad_date: Any) -> None:
        """Reject non-date or datetime values in ``add_daily_log``."""
        index = Index()
        with pytest.raises(InvalidDateError):
            index.add_daily_log(bad_date)

    @pytest.mark.parametrize(
        ("year", "month"),
        [
            (2026, 0),
            (2026, 13),
            (0, 5),
            (10000, 5),
            (True, 5),
            (2026, False),
            ("2026", 5),
            (2026, "12"),
        ],
    )
    def test_add_monthly_log_invalid_values_raise(
        self,
        year: Any,
        month: Any,
    ) -> None:
        """Reject invalid years or months (including bools)."""
        index = Index()
        with pytest.raises(InvalidDateError):
            index.add_monthly_log(year, month)

    def test_other_index_validation_errors(self) -> None:
        """Validate ``add_collection`` and ``items`` kind parameter."""
        index = Index()
        with pytest.raises(ValidationError):
            index.add_collection("not-a-collection")  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            index.items("daily")  # type: ignore[arg-type]

    def test_to_dict_is_json_serializable(self) -> None:
        """Serialize the index into a JSON-compatible dictionary."""
        index = Index()
        index.add_daily_log(DAY_3)
        index.add_future_log()
        payload = index.to_dict()
        assert payload == {
            "items": [
                {"kind": "future", "key": "future", "title": "Future Log"},
                {
                    "kind": "daily",
                    "key": "2026-12-10",
                    "title": "Daily Log — 2026-12-10",
                },
            ]
        }
        assert json.loads(json.dumps(payload)) == payload

    def test_collection_rename_sync_and_title_sorting(self) -> None:
        """Sync renamed collections live and sort collections by title."""
        index = Index()
        col_z = Collection("Zéro", collection_id="000-uuid")
        col_a = Collection("alpha", collection_id="fff-uuid")
        col_b = Collection("Lecture", collection_id="mmm-uuid")

        index.add_collection(col_z)
        index.add_collection(col_a)
        index.add_collection(col_b)
        index.register(IndexKind.COLLECTION, "static-id", "Bêta")

        # Renaming col_b updates the index dynamically on every read path.
        col_b.name = "Livres 2027"
        assert index.get(IndexKind.COLLECTION, "mmm-uuid").title == (
            "Livres 2027"
        )
        titles = [item.title for item in index.items(IndexKind.COLLECTION)]
        assert titles == ["alpha", "Bêta", "Livres 2027", "Zéro"]
        assert index.to_dict()["items"][2]["title"] == "Livres 2027"

        removed = index.remove(IndexKind.COLLECTION, "mmm-uuid")
        assert removed.key == "mmm-uuid"
        assert len(index.items(IndexKind.COLLECTION)) == 3


class TestSearchEntries:
    """Tests for multi-criteria ``search_entries``."""

    @pytest.fixture
    def sample_entries(self) -> list[Entry]:
        """Build a representative list of tasks, events, and notes."""
        t_todo_prio = Task(
            "Finish report",
            description="Include Q4 metrics",
            status=TaskStatus.TODO,
            log_date=DAY_1,
            signifiers=[Signifier.PRIORITY],
        )
        t_done_both = Task(
            "Prepare slides",
            description="Design architecture diagram",
            status=TaskStatus.DONE,
            log_date=DAY_2,
            signifiers=[Signifier.PRIORITY, Signifier.IDEA],
        )
        e_defense = Event(
            "Project defense",
            event_date=date(2026, 12, 16),
            description="CY Tech presentation",
            log_date=DAY_2,
            signifiers=[Signifier.PRIORITY],
        )
        n_idea = Note(
            "CLI idea",
            description="Add argparse report command",
            log_date=DAY_3,
            signifiers=[Signifier.IDEA],
        )
        return [t_todo_prio, t_done_both, e_defense, n_idea]

    def test_top_level_export_and_no_filters(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Return all entries in order when no filters are supplied."""
        assert bujo.search_entries is search_entries
        assert search_entries(sample_entries) == sample_entries
        assert search_entries([]) == []

    def test_filter_by_entry_type_class_and_string(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Filter by concrete Entry subclass or canonical string name."""
        assert search_entries(sample_entries, entry_type=Task) == [
            sample_entries[0],
            sample_entries[1],
        ]
        assert search_entries(sample_entries, entry_type=" EVENT ") == [
            sample_entries[2]
        ]
        assert search_entries(sample_entries, entry_type="note") == [
            sample_entries[3]
        ]

    def test_filter_by_status_restricts_to_tasks(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Filter by ``TaskStatus``, excluding events and notes."""
        assert search_entries(sample_entries, status=TaskStatus.DONE) == [
            sample_entries[1]
        ]
        assert search_entries(sample_entries, status=TaskStatus.TODO) == [
            sample_entries[0]
        ]

    def test_filter_by_signifiers_uses_logical_and(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Require every requested signifier to be present on the entry."""
        assert search_entries(
            sample_entries,
            signifiers=[Signifier.PRIORITY],
        ) == [sample_entries[0], sample_entries[1], sample_entries[2]]
        assert search_entries(
            sample_entries,
            signifiers=[Signifier.PRIORITY, Signifier.IDEA],
        ) == [sample_entries[1]]

    def test_filter_by_period_on_log_date(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Filter inclusively on ``entry.log_date`` for all entry types."""
        assert search_entries(sample_entries, start_date=DAY_2) == [
            sample_entries[1],
            sample_entries[2],
            sample_entries[3],
        ]
        assert search_entries(sample_entries, end_date=DAY_1) == [
            sample_entries[0]
        ]
        # Event has event_date=2026-12-16, but log_date=DAY_2 (2026-12-09).
        assert search_entries(
            sample_entries,
            start_date=DAY_2,
            end_date=DAY_2,
        ) == [sample_entries[1], sample_entries[2]]

    def test_filter_by_keyword_in_name_or_description(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Match keyword case-insensitively in name or description."""
        assert search_entries(sample_entries, keyword=" REPORT ") == [
            sample_entries[0],
            sample_entries[3],
        ]
        assert search_entries(sample_entries, keyword="diagram") == [
            sample_entries[1]
        ]
        assert search_entries(sample_entries, keyword="nonexistent") == []

    def test_combined_criteria_on_daily_log_and_collection(
        self,
        sample_entries: list[Entry],
    ) -> None:
        """Combine criteria across ``DailyLog`` and ``Collection`` inputs."""
        daily_log = DailyLog(DAY_2)
        daily_log.add_entry(sample_entries[1])
        daily_log.add_entry(sample_entries[2])
        assert search_entries(
            daily_log,
            entry_type=Task,
            status=TaskStatus.DONE,
            signifiers=[Signifier.PRIORITY, Signifier.IDEA],
            keyword="architecture",
        ) == [sample_entries[1]]

        col = Collection("All items")
        for entry in sample_entries:
            col.add_entry(entry)
        assert search_entries(
            col,
            entry_type="task",
            signifiers=[Signifier.PRIORITY],
            start_date=DAY_1,
            end_date=DAY_2,
            keyword="report",
        ) == [sample_entries[0]]

    @pytest.mark.parametrize(
        ("kwargs", "exc_cls"),
        [
            ({"entry_type": "unknown"}, ValidationError),
            ({"entry_type": Entry}, ValidationError),
            ({"entry_type": 123}, ValidationError),
            ({"status": "todo"}, ValidationError),
            ({"signifiers": ["*"]}, InvalidSignifierError),
            ({"signifiers": "*"}, InvalidSignifierError),
            ({"start_date": FIXED_CREATED_AT}, InvalidDateError),
            ({"end_date": "2026-12-10"}, InvalidDateError),
            (
                {"start_date": DAY_3, "end_date": DAY_1},
                InvalidDateError,
            ),
            ({"keyword": ""}, ValidationError),
            ({"keyword": "   "}, ValidationError),
            ({"keyword": 42}, ValidationError),
        ],
    )
    def test_search_validation_errors(
        self,
        sample_entries: list[Entry],
        kwargs: dict[str, Any],
        exc_cls: type[Exception],
    ) -> None:
        """Raise explicit validation errors on invalid filter parameters."""
        with pytest.raises(exc_cls):
            search_entries(sample_entries, **kwargs)

    @pytest.mark.parametrize(
        "bad_entries",
        ["not-entries", b"abc", 123, ["invalid-item"]],
    )
    def test_invalid_entries_iterable_raises(self, bad_entries: Any) -> None:
        """Raise ``ValidationError`` when ``entries`` is invalid."""
        with pytest.raises(ValidationError):
            search_entries(bad_entries)


class TestDebugLogging:
    """Tests ensuring Collection, Index, and search log only at DEBUG."""

    def test_operations_logged_to_debug_only(self, tmp_path: Path) -> None:
        """Trace collection, index, and search actions in ``debug.log``."""
        log_dir = tmp_path / "logs"
        setup_logging(log_dir)
        try:
            col = Collection("Reading")
            col.name = "Books"
            note = Note("Clean Code", log_date=DAY_3)
            col.add_entry(note)
            search_entries(col, keyword="clean")
            col.remove_entry(note.id)

            index = Index()
            index.add_collection(col)
            index.remove(IndexKind.COLLECTION, col.id)
        finally:
            reset_logging()

        debug_text = (log_dir / DEBUG_LOG_FILENAME).read_text(
            encoding="utf-8"
        )
        error_text = (log_dir / ERROR_LOG_FILENAME).read_text(
            encoding="utf-8"
        )
        assert "Created collection 'Reading'" in debug_text
        assert "Renamed collection 'Reading'" in debug_text
        assert "Added note 'Clean Code'" in debug_text
        assert "Searched 1 entries, returning 1 match(es)." in debug_text
        assert "Removed note 'Clean Code'" in debug_text
        assert "Registered index item (collection" in debug_text
        assert "Removed index item (collection" in debug_text
        assert error_text == ""
