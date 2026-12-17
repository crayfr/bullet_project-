"""Demonstration of the ``bujo`` library on a realistic week.

Run it from the root of the repository::

    python demo.py

It fills a journal (daily, monthly and future logs, collections), shows
it with the Rapid Logging symbols, searches it, exports a month to
Markdown, saves it to JSON and loads it back. A few mistakes are made on
purpose to show how errors are handled.

The log files ``logs/debug.log`` and ``logs/errors.log`` delivered with
the project are produced by this script: they are emptied at start so
that they only hold this scenario.
"""

from datetime import date, time
from pathlib import Path

from bujo.display import (
    format_calendar,
    format_collection,
    format_entries,
    format_index,
    format_log,
)
from bujo.exceptions import BujoError
from bujo.export import month_to_markdown, write_markdown
from bujo.journal import BulletJournal
from bujo.logging_config import (
    DEBUG_LOG_FILENAME,
    ERROR_LOG_FILENAME,
    reset_logging,
    setup_logging,
)
from bujo.models import Signifier, TaskStatus
from bujo.persistence import JsonStorage
from bujo.search import search_entries

LOG_DIR: Path = Path("logs")
OUTPUT_DIR: Path = Path("demo_output")

MONDAY: date = date(2026, 12, 7)
TUESDAY: date = date(2026, 12, 8)
WEDNESDAY: date = date(2026, 12, 9)


def title(text: str) -> None:
    """Print a section title."""
    print(f"\n=== {text} ===\n")


def attempt(description: str, action: object) -> None:
    """Run ``action``, expected to fail, and print the error."""
    try:
        action()  # type: ignore[operator]
    except BujoError as error:
        print(f"✗ {description} → {type(error).__name__} : {error}")


def fill_week(journal: BulletJournal) -> None:
    """Write a realistic week of a student in the journal."""
    title("1. Une semaine dans le journal")
    revise = journal.add_task("Réviser Python", "Chapitre POO", MONDAY)
    journal.add_signifier(revise.id, Signifier.PRIORITY)
    tp = journal.add_task("Rendre le TP de réseau", log_date=MONDAY)
    journal.add_task("Lire le chapitre 3", log_date=MONDAY)
    journal.add_event(
        "Partiel de Python",
        date(2026, 12, 15),
        "Amphi A",
        time(9, 30),
        MONDAY,
    )
    idea = journal.add_note("Idée", "Ajouter une CLI au projet", MONDAY)
    journal.add_signifier(idea.id, Signifier.IDEA)
    journal.complete_task(tp.id)

    # Fin de journée : ce qui n'est pas fait passe au lendemain.
    journal.migrate_day(MONDAY, TUESDAY)
    gym = journal.add_task("Séance de sport", log_date=TUESDAY)
    journal.cancel_task(gym.id)
    journal.add_event("Noël", date(2026, 12, 25), log_date=TUESDAY)
    passport = journal.add_task("Renouveler le passeport", log_date=WEDNESDAY)

    # Monthly Log et Future Log.
    rent = journal.add_monthly_task("Payer le loyer", 2026, 12)
    journal.complete_task(rent.id)
    journal.add_monthly_task("Acheter les cadeaux", 2026, 12)
    planned = journal.schedule_task(passport.id, 2027, 3)
    journal.add_future_task("Réserver les vacances", 2027, 7)

    # Collections : des pages thématiques qui regroupent des entrées.
    project = journal.create_collection("Projet Python", "Rendu le 15")
    for entry in journal.get_daily_log(TUESDAY).find_by_name(
        "Réviser Python"
    ):
        journal.add_to_collection(project.id, entry.id)
    journal.add_to_collection(project.id, idea.id)
    trip = journal.create_collection("Voyage")
    journal.add_to_collection(trip.id, planned.id)

    for log in [*journal.daily_logs, *journal.monthly_logs]:
        print(format_log(log), end="\n\n")
    print(format_log(journal.get_future_log()), end="\n\n")
    print(format_collection(project), end="\n\n")
    print(format_index(journal.index))


def show_calendar_and_search(journal: BulletJournal) -> None:
    """Show the month calendar and a few searches."""
    title("2. Calendrier de décembre")
    calendar = journal.get_month_calendar(2026, 12)
    print("\n".join(line for line in format_calendar(calendar).splitlines()
                    if "○" in line))

    title("3. Recherche")
    entries = [
        entry
        for log in [*journal.daily_logs, *journal.monthly_logs]
        for entry in log
    ]
    print("Mot-clé « python » :")
    print(format_entries(search_entries(entries, keyword="python")))
    print("\nTâches terminées :")
    print(format_entries(search_entries(entries, status=TaskStatus.DONE)))


def make_mistakes(journal: BulletJournal) -> None:
    """Make a few mistakes on purpose: they go to ``errors.log``."""
    title("4. Erreurs volontaires (écrites dans errors.log)")
    attempt(
        "Terminer une tâche inconnue",
        lambda: journal.complete_task("id-inexistant"),
    )
    attempt(
        "Ajouter une tâche sans nom",
        lambda: journal.add_task("   ", log_date=WEDNESDAY),
    )
    cancelled = journal.get_daily_log(TUESDAY).find_by_name(
        "Séance de sport"
    )[0]
    attempt(
        "Terminer une tâche abandonnée",
        lambda: journal.complete_task(cancelled.id),
    )
    late = journal.add_task("Trop tard", log_date=WEDNESDAY)
    attempt(
        "Planifier une tâche dans le passé",
        lambda: journal.schedule_task(late.id, 2026, 11),
    )


def save_export_and_reload(journal: BulletJournal) -> None:
    """Export a month, save the journal and load it back."""
    title("5. Export Markdown, sauvegarde et rechargement")
    markdown = write_markdown(
        month_to_markdown(journal, 2026, 12), OUTPUT_DIR / "decembre.md"
    )
    print(f"Mois exporté dans {markdown}")

    storage = JsonStorage(OUTPUT_DIR / "journal.json")
    storage.save(journal)
    loaded = storage.load()
    print(f"Journal sauvegardé dans {storage.path}, puis rechargé :")
    print(f"- {len(loaded.daily_logs)} Daily Logs")
    print(f"- {len(loaded.monthly_logs)} Monthly Logs")
    print(f"- {len(loaded.get_future_log())} tâches dans le Future Log")
    print(f"- {len(loaded.collections)} collections")
    print("Tâches en cours après rechargement :")
    print(format_entries(loaded.pending_tasks()))

    corrupted = JsonStorage(OUTPUT_DIR / "corrompu.json")
    corrupted.path.write_text('{"format": "bujo-journal"', encoding="utf-8")
    attempt("Charger un fichier corrompu", corrupted.load)


def main() -> None:
    """Run the whole demonstration."""
    # Mode "a" des handlers : on repart de fichiers vides.
    for name in (DEBUG_LOG_FILENAME, ERROR_LOG_FILENAME):
        (LOG_DIR / name).unlink(missing_ok=True)
    setup_logging(LOG_DIR)
    try:
        journal = BulletJournal()
        fill_week(journal)
        show_calendar_and_search(journal)
        make_mistakes(journal)
        save_export_and_reload(journal)
    finally:
        reset_logging()
    title("Fichiers de log")
    for name in (DEBUG_LOG_FILENAME, ERROR_LOG_FILENAME):
        lines = (LOG_DIR / name).read_text(encoding="utf-8").splitlines()
        print(f"{LOG_DIR / name} : {len(lines)} lignes")


if __name__ == "__main__":
    main()
