"""Unit tests for the Markdown export of logs and months."""

import logging
from datetime import date, time
from pathlib import Path

import pytest

from bujo.exceptions import (
    InvalidDateError,
    PersistenceError,
    ValidationError,
)
from bujo.export import (
    EMPTY_LOG_MARKDOWN,
    entry_to_markdown,
    escape_markdown,
    log_to_markdown,
    month_to_markdown,
    write_markdown,
)
from bujo.journal import BulletJournal
from bujo.models import Event, Note, Signifier, Task

DAY: date = date(2026, 12, 7)


class TestMarkdownEntries:
    """Tests for the Markdown rendering of entries and logs."""

    def test_escape_markdown(self) -> None:
        """Formatting characters are escaped, plain text is kept."""
        assert escape_markdown("a*b_c|d") == r"a\*b\_c\|d"
        assert escape_markdown("[x](y) <b> ~~z~~") == (
            r"\[x\](y) \<b\> \~\~z\~\~"
        )
        assert escape_markdown("Chap. 2 - #1") == "Chap. 2 - #1"

    @pytest.mark.parametrize(
        ("method", "expected"),
        [
            (None, "- • A"),
            ("complete", "- × A"),
            ("migrate", r"- \> A"),
            ("schedule", r"- \< A"),
            ("cancel", r"- ~~A~~"),
        ],
    )
    def test_task_statuses(self, method: str | None, expected: str) -> None:
        """Each status keeps its symbol, escaped when needed."""
        task = Task("A", log_date=DAY)
        if method is not None:
            getattr(task, method)()
        assert entry_to_markdown(task) == expected

    def test_details(self) -> None:
        """Signifiers, event time and description are exported."""
        event = Event(
            "Review",
            DAY,
            "Room *B*",
            event_time=time(18, 30),
            signifiers=[Signifier.IDEA, Signifier.PRIORITY],
        )
        assert entry_to_markdown(event) == (
            r"- \*! ○ Review (18:30) — Room \*B\*"
        )
        assert entry_to_markdown(Note("PEP 8", log_date=DAY)) == "- – PEP 8"

    def test_log(self) -> None:
        """A log becomes a heading followed by its entries."""
        journal = BulletJournal()
        journal.add_task("Write", log_date=DAY)
        journal.add_note("Idea", log_date=DAY)
        assert log_to_markdown(journal.get_daily_log(DAY)) == (
            "# Daily Log — 2026-12-07\n\n- • Write\n- – Idea\n"
        )

    def test_empty_log_and_level(self) -> None:
        """An empty log says so, and the heading level can change."""
        text = log_to_markdown(BulletJournal().get_monthly_log(2026, 12), 3)
        assert text == f"### Monthly Log — 2026-12\n\n{EMPTY_LOG_MARKDOWN}\n"

    @pytest.mark.parametrize("level", [0, 7])
    def test_invalid_level(self, level: int) -> None:
        """Heading levels outside 1 to 6 are refused."""
        with pytest.raises(ValueError):
            log_to_markdown(BulletJournal().get_daily_log(DAY), level)


class TestMarkdownMonth:
    """Tests for ``month_to_markdown``."""

    def test_full_month(self) -> None:
        """Calendar, monthly log and daily logs of the month only."""
        journal = BulletJournal()
        journal.add_monthly_task("Pay rent", 2026, 12)
        journal.add_task("Write", log_date=date(2026, 12, 8))
        journal.add_task("Read", log_date=DAY)
        journal.add_event(
            "Exam", date(2026, 12, 15), event_time=time(9, 0), log_date=DAY
        )
        journal.add_event("Party", date(2026, 12, 15), log_date=DAY)
        journal.add_note("Other month", log_date=date(2027, 1, 2))
        journal.add_monthly_task("Next month", 2027, 1)
        assert month_to_markdown(journal, 2026, 12) == (
            "# 2026-12\n\n"
            "## Calendar\n\n"
            "| Day | Events |\n"
            "| --- | --- |\n"
            "| 15 | ○ Party, ○ Exam (09:00) |\n\n"
            "## Monthly Log — 2026-12\n\n- • Pay rent\n\n"
            "## Daily Log — 2026-12-07\n\n"
            "- • Read\n- ○ Exam (09:00)\n- ○ Party\n\n"
            "## Daily Log — 2026-12-08\n\n- • Write\n"
        )

    def test_empty_month_creates_nothing(self) -> None:
        """An empty month is exported without creating logs."""
        journal = BulletJournal()
        assert month_to_markdown(journal, 2026, 12) == (
            "# 2026-12\n\n## Calendar\n\n_No events._\n"
        )
        assert journal.daily_logs == []
        assert journal.monthly_logs == []

    def test_invalid_month(self) -> None:
        """An invalid month raises ``InvalidDateError``."""
        with pytest.raises(InvalidDateError):
            month_to_markdown(BulletJournal(), 2026, 13)


class TestWriteMarkdown:
    """Tests for ``write_markdown``."""

    def test_writes_utf8_file(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The file is created with its folders, in UTF-8."""
        caplog.set_level(logging.INFO, logger="bujo")
        target = tmp_path / "exports" / "december.md"
        assert write_markdown("# Décembre •\n", target) == target
        assert target.read_text(encoding="utf-8") == "# Décembre •\n"
        assert f"Exported Markdown to {target}." in caplog.messages

    def test_replaces_existing_file(self, tmp_path: Path) -> None:
        """Writing twice keeps only the last content."""
        target = tmp_path / "log.MD"
        write_markdown("old", str(target))
        write_markdown("new", target)
        assert target.read_text(encoding="utf-8") == "new"

    def test_refuses_other_extension(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Only ``.md`` files can be written."""
        with pytest.raises(ValidationError):
            write_markdown("x", tmp_path / "log.txt")
        assert not (tmp_path / "log.txt").exists()
        assert any(r.levelno == logging.ERROR for r in caplog.records)

    def test_write_error(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A system error becomes a logged ``PersistenceError``."""
        folder = tmp_path / "taken.md"
        folder.mkdir()
        with pytest.raises(PersistenceError):
            write_markdown("x", folder)
        assert any(r.levelno == logging.ERROR for r in caplog.records)


class TestMarkdownFutureLog:
    """Tests for ``log_to_markdown`` on the future log."""

    def test_grouped_by_month(self) -> None:
        """Each month gets its own sub-heading."""
        journal = BulletJournal()
        journal.add_future_task("Holidays", 2027, 7)
        journal.add_future_task("Taxes", 2027, 3)
        assert log_to_markdown(journal.get_future_log(), level=2) == (
            "## Future Log\n\n"
            "### 2027-03\n\n- • Taxes\n\n"
            "### 2027-07\n\n- • Holidays\n"
        )

    def test_empty(self) -> None:
        """An empty future log says it has no entries."""
        text = log_to_markdown(BulletJournal().get_future_log())
        assert text == f"# Future Log\n\n{EMPTY_LOG_MARKDOWN}\n"

    def test_level_six_refused(self) -> None:
        """Months need a sub-heading, so level 6 is refused."""
        with pytest.raises(ValueError):
            log_to_markdown(BulletJournal().get_future_log(), 6)
