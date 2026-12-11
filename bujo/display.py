"""Text rendering of entries and logs with the Rapid Logging symbols."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date

from bujo.logs import BaseLog
from bujo.models import Entry, Event, Signifier, Task, TaskStatus

EMPTY_LIST_TEXT: str = "No entries."
# Noms fixes : strftime("%a") dépendrait de la langue du système.
WEEKDAYS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def format_entry(entry: Entry) -> str:
    """Return one Rapid Logging line for ``entry``.

    Examples: ``• Buy bread``, ``* • Revise``, ``○ Meeting (18:30)``,
    ``~~Old idea~~`` for a cancelled task.

    Args:
        entry: The task, event or note to render.

    Returns:
        The formatted line, without trailing newline.
    """
    if isinstance(entry, Task) and entry.status is TaskStatus.CANCELLED:
        # Tâche abandonnée : barrée, sans symbole.
        text = f"~~{entry.name}~~"
    else:
        text = f"{entry.symbol} {entry.name}"
    if isinstance(entry, Event) and entry.event_time is not None:
        text += f" ({entry.event_time:%H:%M})"
    # Ordre fixe des signifiants (ordre de l'Enum), car le set n'est pas trié.
    signifiers = "".join(
        signifier.value
        for signifier in Signifier
        if signifier in entry.signifiers
    )
    return f"{signifiers} {text}" if signifiers else text


def format_entries(entries: Iterable[Entry]) -> str:
    """Return the entries as Rapid Logging lines, one per line.

    Args:
        entries: Entries to render, in the order they are given.

    Returns:
        The formatted lines, or ``EMPTY_LIST_TEXT`` if there are none.
    """
    lines = [format_entry(entry) for entry in entries]
    return "\n".join(lines) if lines else EMPTY_LIST_TEXT


def format_log(log: BaseLog) -> str:
    """Return a daily or monthly log as text: its title, then its entries.

    Args:
        log: The log to render.

    Returns:
        The title, a line of dashes and one line per entry.
    """
    return f"{log.title}\n{'-' * len(log.title)}\n{format_entries(log)}"


def format_calendar(calendar: Mapping[date, Sequence[Event]]) -> str:
    """Return a month calendar with one line per day.

    Example: ``07 Mon  ○ Review (18:30), ○ Dinner (20:00)``.

    Args:
        calendar: Events grouped by day, as returned by
            ``BulletJournal.get_month_calendar``.

    Returns:
        The formatted lines, including days without event.
    """
    lines = []
    for day, events in calendar.items():
        text = ", ".join(format_entry(event) for event in events)
        line = f"{day.day:02d} {WEEKDAYS[day.weekday()]}  {text}"
        lines.append(line.rstrip())
    return "\n".join(lines)
