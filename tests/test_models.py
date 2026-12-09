"""Unit tests for domain exceptions, models, lifecycle, and serialization."""

import json
from datetime import date, datetime, time
from typing import Any
from uuid import UUID

import pytest

import bujo
from bujo.exceptions import (
    BujoError,
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidSignifierError,
    InvalidStateTransitionError,
    PersistenceError,
    ValidationError,
)
from bujo.models import (
    ALLOWED_TRANSITIONS,
    Entry,
    Event,
    Note,
    Signifier,
    Task,
    TaskStatus,
)

FIXED_DATE = date(2026, 12, 9)
OTHER_DATE = date(2026, 12, 10)
FIXED_CREATED_AT = datetime(2026, 12, 9, 10, 15, 30)

FORBIDDEN_TRANSITIONS: list[tuple[TaskStatus, TaskStatus]] = [
    (source, target)
    for source in TaskStatus
    for target in TaskStatus
    if target not in ALLOWED_TRANSITIONS[source]
]


class TestExceptions:
    """Tests for the custom Bullet Journal exception hierarchy."""

    @pytest.mark.parametrize(
        ("exc_cls", "parent_cls"),
        [
            (ValidationError, BujoError),
            (EmptyNameError, ValidationError),
            (InvalidDateError, ValidationError),
            (InvalidSignifierError, ValidationError),
            (EntryNotFoundError, BujoError),
            (InvalidStateTransitionError, BujoError),
            (PersistenceError, BujoError),
        ],
    )
    def test_exception_inheritance(
        self,
        exc_cls: type[BujoError],
        parent_cls: type[Exception],
    ) -> None:
        """Each domain exception inherits from the expected base class."""
        assert issubclass(exc_cls, parent_cls)
        assert issubclass(exc_cls, BujoError)

    @pytest.mark.parametrize(
        "exc_cls",
        [
            BujoError,
            ValidationError,
            EmptyNameError,
            InvalidDateError,
            InvalidSignifierError,
            EntryNotFoundError,
            InvalidStateTransitionError,
            PersistenceError,
        ],
    )
    def test_default_and_custom_messages(
        self,
        exc_cls: type[BujoError],
    ) -> None:
        """Exceptions support both default and custom messages."""
        default_exc = exc_cls()
        assert str(default_exc)
        custom_exc = exc_cls("custom detail")
        assert str(custom_exc) == "custom detail"


class TestEntryBaseAndValidation:
    """Tests for Entry abstraction, encapsulation, and input validation."""

    def test_entry_is_abstract(self) -> None:
        """Entry cannot be instantiated directly."""
        with pytest.raises(TypeError):
            Entry("Abstract")  # type: ignore[abstract]

    def test_top_level_package_exports(self) -> None:
        """Core models and exceptions are re-exported at top level."""
        assert bujo.Entry is Entry
        assert bujo.Task is Task
        assert bujo.TaskStatus is TaskStatus
        assert bujo.Event is Event
        assert bujo.Note is Note
        assert bujo.Signifier is Signifier

    def test_uuid_generation_and_uniqueness(self) -> None:
        """Each entry receives a unique valid UUID4 identifier by default."""
        first = Task("Task 1")
        second = Task("Task 2")
        assert first.id != second.id
        assert UUID(first.id).version == 4
        assert UUID(second.id).version == 4

    def test_defaults_and_explicit_metadata(self) -> None:
        """Defaults apply when omitted and explicit metadata is preserved."""
        default_note = Note("Default")
        assert default_note.description == ""
        assert default_note.log_date == date.today()
        assert default_note.category is None
        assert default_note.signifiers == frozenset()
        assert isinstance(default_note.created_at, datetime)

        custom_note = Note(
            name=" read ",
            description="Chapters 1-3",
            log_date=FIXED_DATE,
            category="Study",
            entry_id="custom-id-1",
            created_at=FIXED_CREATED_AT,
        )
        assert custom_note.id == "custom-id-1"
        assert custom_note.name == " read "
        assert custom_note.description == "Chapters 1-3"
        assert custom_note.log_date == FIXED_DATE
        assert custom_note.category == "Study"
        assert custom_note.created_at == FIXED_CREATED_AT

    def test_read_only_properties_reject_assignment(self) -> None:
        """Immutable entry properties cannot be reassigned directly."""
        task = Task("Immutable check", log_date=FIXED_DATE)
        read_only_attrs = [
            "id",
            "created_at",
            "log_date",
            "signifiers",
            "symbol",
            "entry_type",
            "status",
        ]
        for attr in read_only_attrs:
            with pytest.raises(AttributeError):
                setattr(task, attr, None)

    def test_validated_setters(self) -> None:
        """Mutable properties validate new values on assignment."""
        note = Note("Initial", description="Old", category="Work")
        note.name = "Updated"
        note.description = "New"
        note.category = None
        assert note.name == "Updated"
        assert note.description == "New"
        assert note.category is None

        note.category = "Personal"
        assert note.category == "Personal"

        with pytest.raises(EmptyNameError):
            note.name = "   "
        with pytest.raises(EmptyNameError):
            note.category = ""
        with pytest.raises(ValidationError):
            note.description = 42  # type: ignore[assignment]

    @pytest.mark.parametrize("bad_name", ["", "   ", "\n\t", None, 123])
    def test_invalid_name_raises_empty_name_error(
        self,
        bad_name: Any,
    ) -> None:
        """Empty, whitespace-only, or non-string names raise EmptyNameError."""
        with pytest.raises(EmptyNameError):
            Task(bad_name)

    @pytest.mark.parametrize("bad_category", ["", "   ", 123])
    def test_invalid_category_raises_empty_name_error(
        self,
        bad_category: Any,
    ) -> None:
        """Empty or non-string categories raise EmptyNameError."""
        with pytest.raises(EmptyNameError):
            Note("Valid", category=bad_category)

    @pytest.mark.parametrize("bad_description", [None, 123, ["line"]])
    def test_invalid_description_raises_validation_error(
        self,
        bad_description: Any,
    ) -> None:
        """Non-string descriptions raise ValidationError."""
        with pytest.raises(ValidationError):
            Note("Valid", description=bad_description)

    @pytest.mark.parametrize("bad_id", ["", "   ", 99])
    def test_invalid_entry_id_raises_validation_error(
        self,
        bad_id: Any,
    ) -> None:
        """Empty or non-string explicit entry IDs raise ValidationError."""
        with pytest.raises(ValidationError):
            Note("Valid", entry_id=bad_id)

    @pytest.mark.parametrize(
        "bad_log_date",
        ["2026-12-09", FIXED_CREATED_AT, 20261209],
    )
    def test_invalid_log_date_raises_invalid_date_error(
        self,
        bad_log_date: Any,
    ) -> None:
        """Invalid log_date values raise InvalidDateError."""
        with pytest.raises(InvalidDateError):
            Note("Valid", log_date=bad_log_date)

    @pytest.mark.parametrize(
        "bad_created_at",
        ["2026-12-09T10:00:00", FIXED_DATE, 12345],
    )
    def test_invalid_created_at_raises_invalid_date_error(
        self,
        bad_created_at: Any,
    ) -> None:
        """Non-datetime created_at values raise InvalidDateError."""
        with pytest.raises(InvalidDateError):
            Note("Valid", created_at=bad_created_at)

    def test_invalid_initial_task_status_raises(self) -> None:
        """Passing a non-TaskStatus initial status raises ValidationError."""
        with pytest.raises(ValidationError):
            Task("Invalid", status="todo")  # type: ignore[arg-type]


class TestTaskLifecycle:
    """Tests for Task statuses, symbols, and allowed/forbidden transitions."""

    @pytest.mark.parametrize(
        ("status", "expected_symbol"),
        [
            (TaskStatus.TODO, "•"),
            (TaskStatus.DONE, "×"),
            (TaskStatus.MIGRATED, ">"),
            (TaskStatus.SCHEDULED, "<"),
            (TaskStatus.CANCELLED, "~"),
        ],
    )
    def test_status_symbols_and_entry_type(
        self,
        status: TaskStatus,
        expected_symbol: str,
    ) -> None:
        """Each TaskStatus maps to its Rapid Logging symbol."""
        task = Task("Write code", status=status)
        assert task.status is status
        assert task.symbol == expected_symbol
        assert task.entry_type == "task"

    def test_complete_and_reopen(self) -> None:
        """A TODO task can be completed and reopened back to TODO."""
        task = Task("Review PR")
        assert task.status is TaskStatus.TODO
        task.complete()
        assert task.status is TaskStatus.DONE
        assert task.symbol == "×"
        task.reopen()
        assert task.status is TaskStatus.TODO
        assert task.symbol == "•"

    @pytest.mark.parametrize(
        ("method_name", "expected_status", "expected_symbol"),
        [
            ("migrate", TaskStatus.MIGRATED, ">"),
            ("schedule", TaskStatus.SCHEDULED, "<"),
            ("cancel", TaskStatus.CANCELLED, "~"),
        ],
    )
    def test_terminal_transitions_from_todo(
        self,
        method_name: str,
        expected_status: TaskStatus,
        expected_symbol: str,
    ) -> None:
        """A TODO task can transition to MIGRATED, SCHEDULED, or CANCELLED."""
        task = Task("Plan sprint")
        getattr(task, method_name)()
        assert task.status is expected_status
        assert task.symbol == expected_symbol

    @pytest.mark.parametrize(("source", "target"), FORBIDDEN_TRANSITIONS)
    def test_all_forbidden_transitions_raise(
        self,
        source: TaskStatus,
        target: TaskStatus,
    ) -> None:
        """Every disallowed transition raises and keeps status unchanged."""
        task = Task("Check transition", status=source)
        with pytest.raises(InvalidStateTransitionError):
            task.transition_to(target)
        assert task.status is source

    def test_transition_to_non_enum_raises(self) -> None:
        """Passing a non-TaskStatus to transition_to raises."""
        task = Task("Bad target")
        with pytest.raises(InvalidStateTransitionError):
            task.transition_to("done")  # type: ignore[arg-type]
        assert task.status is TaskStatus.TODO


class TestEventAndNote:
    """Tests for Event and Note models and date/time validation."""

    def test_event_defaults_log_date_to_event_date(self) -> None:
        """When log_date is omitted, Event uses event_date."""
        event = Event("Defense", event_date=OTHER_DATE)
        assert event.event_date == OTHER_DATE
        assert event.log_date == OTHER_DATE
        assert event.event_time is None
        assert event.symbol == "○"
        assert event.entry_type == "event"

    def test_event_with_explicit_log_date_and_time(self) -> None:
        """Event preserves distinct log_date and optional event_time."""
        meeting_time = time(14, 30)
        event = Event(
            "Team sync",
            event_date=OTHER_DATE,
            description="Milestone check",
            event_time=meeting_time,
            log_date=FIXED_DATE,
        )
        assert event.event_date == OTHER_DATE
        assert event.log_date == FIXED_DATE
        assert event.event_time == meeting_time

    @pytest.mark.parametrize(
        "bad_event_date",
        ["2026-12-10", FIXED_CREATED_AT, None, 123],
    )
    def test_invalid_event_date_raises(self, bad_event_date: Any) -> None:
        """Invalid event_date (including datetime) raises InvalidDateError."""
        with pytest.raises(InvalidDateError):
            Event("Meeting", event_date=bad_event_date)

    @pytest.mark.parametrize("bad_event_time", ["14:30", 1430, FIXED_DATE])
    def test_invalid_event_time_raises(self, bad_event_time: Any) -> None:
        """Invalid event_time raises InvalidDateError."""
        with pytest.raises(InvalidDateError):
            Event(
                "Meeting",
                event_date=OTHER_DATE,
                event_time=bad_event_time,
            )

    def test_note_symbol_and_entry_type(self) -> None:
        """Note exposes the Rapid Logging dash symbol and type."""
        note = Note("Architecture idea", log_date=FIXED_DATE)
        assert note.symbol == "–"
        assert note.entry_type == "note"


class TestSignifiers:
    """Tests for Rapid Logging signifier management on entries."""

    def test_initial_signifiers_deduplication_and_immutability(self) -> None:
        """Initial signifiers are deduplicated and exposed as frozenset."""
        note = Note(
            "Key point",
            signifiers=[Signifier.IDEA, Signifier.IDEA, Signifier.PRIORITY],
        )
        assert note.signifiers == frozenset(
            {Signifier.PRIORITY, Signifier.IDEA}
        )
        assert isinstance(note.signifiers, frozenset)

    def test_add_and_remove_signifier(self) -> None:
        """Signifiers can be added idempotently and removed safely."""
        task = Task("Ship v0.1.0")
        task.add_signifier(Signifier.PRIORITY)
        task.add_signifier(Signifier.PRIORITY)
        task.add_signifier(Signifier.IDEA)
        assert task.signifiers == frozenset(
            {Signifier.PRIORITY, Signifier.IDEA}
        )

        task.remove_signifier(Signifier.PRIORITY)
        assert task.signifiers == frozenset({Signifier.IDEA})
        # Removing an absent valid signifier is a no-op.
        task.remove_signifier(Signifier.PRIORITY)
        assert task.signifiers == frozenset({Signifier.IDEA})

    @pytest.mark.parametrize("bad_signifiers", ["*", b"!", 123, ["*"], [None]])
    def test_invalid_initial_signifiers_raise(
        self,
        bad_signifiers: Any,
    ) -> None:
        """Invalid initial signifier inputs raise InvalidSignifierError."""
        with pytest.raises(InvalidSignifierError):
            Task("Bad signifier", signifiers=bad_signifiers)

    @pytest.mark.parametrize("bad_value", ["*", "!", None, 1])
    def test_add_and_remove_invalid_signifier_raise(
        self,
        bad_value: Any,
    ) -> None:
        """Adding or removing a non-Signifier raises InvalidSignifierError."""
        note = Note("Check")
        with pytest.raises(InvalidSignifierError):
            note.add_signifier(bad_value)
        with pytest.raises(InvalidSignifierError):
            note.remove_signifier(bad_value)


class TestSerialization:
    """Tests for JSON-compatible to_dict() serialization."""

    def test_task_to_dict_is_json_serializable(self) -> None:
        """Task.to_dict() matches the persistence JSON contract."""
        task = Task(
            name="Write tests",
            description="Cover transitions",
            status=TaskStatus.DONE,
            log_date=FIXED_DATE,
            category="QA",
            signifiers=[Signifier.PRIORITY, Signifier.IDEA],
            entry_id="task-1",
            created_at=FIXED_CREATED_AT,
        )
        payload = task.to_dict()
        assert payload == {
            "id": "task-1",
            "entry_type": "task",
            "name": "Write tests",
            "description": "Cover transitions",
            "created_at": "2026-12-09T10:15:30",
            "log_date": "2026-12-09",
            "category": "QA",
            "signifiers": ["!", "*"],
            "status": "done",
        }
        assert json.loads(json.dumps(payload)) == payload

    def test_event_to_dict_with_and_without_time(self) -> None:
        """Event.to_dict() includes ISO event_date and optional event_time."""
        timed_event = Event(
            name="Demo",
            event_date=OTHER_DATE,
            event_time=time(18, 30),
            log_date=FIXED_DATE,
            entry_id="event-1",
            created_at=FIXED_CREATED_AT,
        )
        assert timed_event.to_dict() == {
            "id": "event-1",
            "entry_type": "event",
            "name": "Demo",
            "description": "",
            "created_at": "2026-12-09T10:15:30",
            "log_date": "2026-12-09",
            "category": None,
            "signifiers": [],
            "event_date": "2026-12-10",
            "event_time": "18:30:00",
        }

        all_day_event = Event(
            name="Hackathon",
            event_date=OTHER_DATE,
            entry_id="event-2",
            created_at=FIXED_CREATED_AT,
        )
        payload = all_day_event.to_dict()
        assert payload["event_time"] is None
        assert json.loads(json.dumps(payload)) == payload

    def test_note_to_dict(self) -> None:
        """Note.to_dict() serializes common entry fields cleanly."""
        note = Note(
            name="PEP 8",
            description="Max 79 chars",
            log_date=FIXED_DATE,
            signifiers=[Signifier.IDEA],
            entry_id="note-1",
            created_at=FIXED_CREATED_AT,
        )
        payload = note.to_dict()
        assert payload == {
            "id": "note-1",
            "entry_type": "note",
            "name": "PEP 8",
            "description": "Max 79 chars",
            "created_at": "2026-12-09T10:15:30",
            "log_date": "2026-12-09",
            "category": None,
            "signifiers": ["!"],
        }
        assert json.loads(json.dumps(payload)) == payload
