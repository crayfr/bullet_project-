"""Markdown export of logs and months of the Bullet Journal."""

import logging
import re
from pathlib import Path

from bujo.exceptions import PersistenceError, ValidationError
from bujo.journal import BulletJournal
from bujo.logs import BaseLog, FutureLog
from bujo.models import Entry, Event, Signifier, Task, TaskStatus

logger = logging.getLogger(__name__)

EMPTY_LOG_MARKDOWN: str = "_No entries._"

# Caractères qui changent la mise en forme au milieu d'une ligne (gras,
# lien, citation, tableau...). Les lignes commencent toujours par "- " et
# un symbole, donc "-", "." ou "#" n'ont pas besoin d'être échappés.
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_\[\]<>~|])")


def escape_markdown(text: str) -> str:
    """Return ``text`` with Markdown special characters escaped.

    Args:
        text: Raw text, such as an entry name.

    Returns:
        The text, displayed as is once rendered.
    """
    return _MARKDOWN_SPECIAL.sub(r"\\\1", text)


def entry_to_markdown(entry: Entry) -> str:
    """Return one Markdown list item for ``entry``.

    Example: ``- • Revise — Chapter 2``.

    Args:
        entry: The task, event or note to export.

    Returns:
        The list item, without trailing newline.
    """
    name = escape_markdown(entry.name)
    if isinstance(entry, Task) and entry.status is TaskStatus.CANCELLED:
        text = f"~~{name}~~"
    else:
        text = f"{escape_markdown(entry.symbol)} {name}"
    if isinstance(entry, Event) and entry.event_time is not None:
        text += f" ({entry.event_time:%H:%M})"
    if entry.description:
        text += f" — {escape_markdown(entry.description)}"
    signifiers = "".join(
        escape_markdown(signifier.value)
        for signifier in Signifier
        if signifier in entry.signifiers
    )
    return f"- {signifiers} {text}" if signifiers else f"- {text}"


def log_to_markdown(log: BaseLog, level: int = 1) -> str:
    """Return a log as a Markdown section.

    The entries of a future log are grouped under one sub-heading per
    month, so its ``level`` can only go up to 5.

    Args:
        log: The log to export.
        level: Heading level of the title, from 1 to 6.

    Returns:
        A heading with the log title, then one list item per entry.

    Raises:
        ValueError: If ``level`` is not between 1 and 6, or 5 for a
            future log.
    """
    max_level = 5 if isinstance(log, FutureLog) else 6
    if not 1 <= level <= max_level:
        raise ValueError(
            f"Heading level must be between 1 and {max_level}: {level}."
        )
    heading = f"{'#' * level} {escape_markdown(log.title)}\n\n"
    if isinstance(log, FutureLog) and len(log):
        months = [
            f"{'#' * (level + 1)} {year:04d}-{month:02d}\n\n"
            + "\n".join(entry_to_markdown(entry) for entry in entries)
            + "\n"
            for (year, month), entries in log.by_month().items()
        ]
        return heading + "\n".join(months)
    lines = [entry_to_markdown(entry) for entry in log]
    body = "\n".join(lines) if lines else EMPTY_LOG_MARKDOWN
    return f"{heading}{body}\n"


def month_to_markdown(journal: BulletJournal, year: int, month: int) -> str:
    """Return a whole month of the journal as a Markdown document.

    The document has the calendar of the events, the monthly log, then
    every daily log of the month. No log is created by the export.

    Args:
        journal: The journal to export from.
        year: Year of the month.
        month: Month, from 1 to 12.

    Returns:
        The Markdown document.

    Raises:
        InvalidDateError: If ``year`` and ``month`` are not a valid month.
    """
    calendar = journal.get_month_calendar(year, month)
    label = f"{next(iter(calendar)):%Y-%m}"
    rows = [
        f"| {day:%d} | "
        + ", ".join(
            entry_to_markdown(event).removeprefix("- ") for event in events
        )
        + " |"
        for day, events in calendar.items()
        if events
    ]
    if rows:
        calendar_md = "\n".join(["| Day | Events |", "| --- | --- |", *rows])
    else:
        calendar_md = "_No events._"
    sections = [f"# {label}\n", f"## Calendar\n\n{calendar_md}\n"]
    sections += [
        log_to_markdown(log, level=2)
        for log in journal.monthly_logs
        if log.label == label
    ]
    sections += [
        log_to_markdown(log, level=2)
        for log in journal.daily_logs
        if log.label.startswith(f"{label}-")
    ]
    return "\n".join(sections)


def write_markdown(markdown: str, path: str | Path) -> Path:
    """Write a Markdown document to a ``.md`` file and return its path.

    Missing parent directories are created and an existing file is
    replaced.

    Args:
        markdown: The document, as returned by the functions above.
        path: Destination file, which must end with ``.md``.

    Returns:
        The path of the written file.

    Raises:
        ValidationError: If ``path`` does not end with ``.md``.
        PersistenceError: If the file cannot be written.
    """
    target = Path(path)
    if target.suffix.lower() != ".md":
        logger.error("Markdown export refused, not a .md file: %s", target)
        raise ValidationError(f"Export file must end with .md: {target}.")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(markdown, encoding="utf-8")
    except OSError as error:
        logger.error("Cannot export Markdown to %s: %s", target, error)
        raise PersistenceError(
            f"Cannot write Markdown file {target}: {error}"
        ) from error
    logger.info("Exported Markdown to %s.", target)
    return target
