"""Task entry model and lifecycle state definitions."""

from collections.abc import Iterable
from datetime import date, datetime
from enum import Enum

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
        """Transition the task to a new validated status (Level 1 contract)."""
        raise NotImplementedError(
            "Task state transitions will be implemented in Level 1."
        )

    def complete(self) -> None:
        """Mark the task as done (TODO -> DONE, Level 1 contract)."""
        raise NotImplementedError(
            "Task completion will be implemented in Level 1."
        )

    def reopen(self) -> None:
        """Reopen a completed task (DONE -> TODO, Level 1 contract)."""
        raise NotImplementedError(
            "Task reopening will be implemented in Level 1."
        )

    def migrate(self) -> None:
        """Mark the task as migrated (TODO -> MIGRATED, Level 1 contract)."""
        raise NotImplementedError(
            "Task migration state will be implemented in Level 1."
        )

    def schedule(self) -> None:
        """Mark the task as scheduled (TODO -> SCHEDULED, Level 1 contract)."""
        raise NotImplementedError(
            "Task scheduling state will be implemented in Level 1."
        )

    def cancel(self) -> None:
        """Mark the task as cancelled (TODO -> CANCELLED, Level 1 contract)."""
        raise NotImplementedError(
            "Task cancellation will be implemented in Level 1."
        )
