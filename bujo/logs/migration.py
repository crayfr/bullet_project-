"""Migration of unfinished tasks from one log to another."""

from bujo.exceptions import InvalidDateError, InvalidStateTransitionError
from bujo.logs.base_log import BaseLog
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
