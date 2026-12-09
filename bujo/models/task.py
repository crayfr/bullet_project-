"""Task entry model and lifecycle state definitions."""

from collections.abc import Iterable
from datetime import date, datetime
from enum import Enum
from typing import Any

from bujo.exceptions import InvalidStateTransitionError, ValidationError
from bujo.models.entry import Entry, Signifier


class TaskStatus(Enum):
    """Enumeration of lifecycle states for a Bullet Journal task."""

    TODO = "todo"
    DONE = "done"
    MIGRATED = "migrated"
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"


TASK_STATUS_SYMBOLS: dict[TaskStatus, str] = {
    TaskStatus.TODO: "•",
    TaskStatus.DONE: "×",
    TaskStatus.MIGRATED: ">",
    TaskStatus.SCHEDULED: "<",
    TaskStatus.CANCELLED: "~",
}

ALLOWED_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.TODO: frozenset(
        {
            TaskStatus.DONE,
            TaskStatus.MIGRATED,
            TaskStatus.SCHEDULED,
            TaskStatus.CANCELLED,
        }
    ),
    TaskStatus.DONE: frozenset({TaskStatus.TODO}),
    TaskStatus.MIGRATED: frozenset(),
    TaskStatus.SCHEDULED: frozenset(),
    TaskStatus.CANCELLED: frozenset(),
}


class Task(Entry):
    """Represent an actionable Bullet Journal task with a lifecycle state."""

    def __init__(
        self,
        name: str,
        description: str = "",
        status: TaskStatus = TaskStatus.TODO,
        log_date: date | None = None,
        category: str | None = None,
        signifiers: Iterable[Signifier] | None = None,
        entry_id: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        """Initialize a task entry and its initial lifecycle status."""
        super().__init__(
            name=name,
            description=description,
            log_date=log_date,
            category=category,
            signifiers=signifiers,
            entry_id=entry_id,
            created_at=created_at,
        )
        if not isinstance(status, TaskStatus):
            raise ValidationError(
                f"Expected a TaskStatus instance, got "
                f"{type(status).__name__}."
            )
        self._status: TaskStatus = status

    @property
    def status(self) -> TaskStatus:
        """Return the current lifecycle status of the task."""
        return self._status

    @property
    def symbol(self) -> str:
        """Return the Rapid Logging symbol matching the current task status."""
        return TASK_STATUS_SYMBOLS[self._status]

    @property
    def entry_type(self) -> str:
        """Return the canonical type identifier for a task."""
        return "task"

    def transition_to(self, new_status: TaskStatus) -> None:
        """Transition the task to a new lifecycle status if allowed.

        Args:
            new_status: Target ``TaskStatus`` state.

        Raises:
            InvalidStateTransitionError: If ``new_status`` is not a
                ``TaskStatus`` or the transition from the current status is
                forbidden.
        """
        if not isinstance(new_status, TaskStatus):
            raise InvalidStateTransitionError(
                f"Target status must be a TaskStatus, got "
                f"{type(new_status).__name__}."
            )
        if new_status not in ALLOWED_TRANSITIONS[self._status]:
            raise InvalidStateTransitionError(
                f"Cannot transition task '{self._name}' from "
                f"'{self._status.value}' to '{new_status.value}'."
            )
        self._status = new_status

    def complete(self) -> None:
        """Mark the task as done (``TODO`` -> ``DONE``)."""
        self.transition_to(TaskStatus.DONE)

    def reopen(self) -> None:
        """Reopen a completed task (``DONE`` -> ``TODO``)."""
        self.transition_to(TaskStatus.TODO)

    def migrate(self) -> None:
        """Mark the task as migrated (``TODO`` -> ``MIGRATED``)."""
        self.transition_to(TaskStatus.MIGRATED)

    def schedule(self) -> None:
        """Mark the task as scheduled (``TODO`` -> ``SCHEDULED``)."""
        self.transition_to(TaskStatus.SCHEDULED)

    def cancel(self) -> None:
        """Mark the task as cancelled (``TODO`` -> ``CANCELLED``)."""
        self.transition_to(TaskStatus.CANCELLED)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the task into a JSON-compatible dictionary."""
        data = super().to_dict()
        data["status"] = self._status.value
        return data
