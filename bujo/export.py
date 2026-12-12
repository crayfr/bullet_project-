"""Markdown export of logs and months of the Bullet Journal."""

import re

from bujo.logs import BaseLog
from bujo.models import Entry, Event, Signifier, Task, TaskStatus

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
    """Return a daily or monthly log as a Markdown section.

    Args:
        log: The log to export.
        level: Heading level of the title, from 1 to 6.

    Returns:
        A heading with the log title, then one list item per entry.

    Raises:
        ValueError: If ``level`` is not between 1 and 6.
    """
    if not 1 <= level <= 6:
        raise ValueError(f"Heading level must be between 1 and 6: {level}.")
    lines = [entry_to_markdown(entry) for entry in log]
    body = "\n".join(lines) if lines else EMPTY_LOG_MARKDOWN
    return f"{'#' * level} {escape_markdown(log.title)}\n\n{body}\n"
