"""Migration and scheduling of unfinished tasks between logs."""

from bujo.exceptions import InvalidDateError, InvalidStateTransitionError
from bujo.logs.base_log import BaseLog
from bujo.logs.future_log import FutureLog
from bujo.logs.monthly_log import month_start
from bujo.models import Task


def migrate_task(source: BaseLog, target: BaseLog, task_id: str) -> Task:
    """Migrate a task to another log and return the new task.

    The original stays in ``source`` with the status ``MIGRATED``. A copy
    to do, with its own ID, is added to ``target``. If the migration is
    refused, neither log is modified.

    Args:
        source: Log containing the task.
        target: Log receiving the new task.
        task_id: ID of the task to migrate.

    Returns:
        The task created in ``target``.

    Raises:
        EntryNotFoundError: If ``source`` does not contain the ID.
        InvalidDateError: If ``source`` and ``target`` are the same log.
        InvalidStateTransitionError: If the entry is a note or an event,
            or if the task is not ``TODO``.
    """
    entry = source.get_entry(task_id)
    if source is target:
        raise InvalidDateError(
            f"Task '{task_id}' is already in the {target.kind} log of "
            f"{target.label}."
        )
    if not isinstance(entry, Task):
        raise InvalidStateTransitionError(
            f"Entry '{task_id}' is a {entry.entry_type}, only tasks can be "
            f"migrated."
        )
    # En premier : si la transition est interdite, rien n'est ajouté.
    entry.migrate()
    copy = Task(
        entry.name,
        entry.description,
        log_date=target.start_date,
        category=entry.category,
        signifiers=entry.signifiers,
    )
    target.add_entry(copy)
    return copy


def schedule_task(
    source: BaseLog,
    future_log: FutureLog,
    task_id: str,
    year: int,
    month: int,
) -> Task:
    """Plan a task for a later month and return the new task.

    The original stays in ``source`` with the status ``SCHEDULED``. A
    copy to do, with its own ID, is added to ``future_log`` under the
    given month. If the scheduling is refused, neither log is modified.

    Args:
        source: Log containing the task.
        future_log: Future log receiving the new task.
        task_id: ID of the task to schedule.
        year: Year of the target month.
        month: Target month, from 1 to 12.

    Returns:
        The task created in ``future_log``.

    Raises:
        EntryNotFoundError: If ``source`` does not contain the ID.
        InvalidDateError: If the month is invalid or is not after the
            month of the task.
        InvalidStateTransitionError: If the entry is a note or an event,
            or if the task is not ``TODO``.
    """
    entry = source.get_entry(task_id)
    first_day = month_start(year, month)
    if not isinstance(entry, Task):
        raise InvalidStateTransitionError(
            f"Entry '{task_id}' is a {entry.entry_type}, only tasks can be "
            f"scheduled."
        )
    if first_day <= entry.log_date.replace(day=1):
        raise InvalidDateError(
            f"Task '{task_id}' of {entry.log_date} can only be scheduled "
            f"to a later month, not {first_day:%Y-%m}."
        )
    entry.schedule()
    copy = Task(
        entry.name,
        entry.description,
        log_date=first_day,
        category=entry.category,
        signifiers=entry.signifiers,
    )
    future_log.add_entry(copy)
    return copy
