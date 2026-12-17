"""Secure JSON persistence of a ``BulletJournal``.

The module is split into three layers:

1. ``entry_from_dict`` rebuilds one entry from the dictionary produced by
   ``Entry.to_dict()``.
2. ``journal_to_dict`` / ``journal_from_dict`` convert a whole journal to
   and from a JSON-compatible document.
3. ``JsonStorage`` reads and writes that document on disk.

Only JSON is used (never ``pickle``, which can execute arbitrary code
when loading). Every loaded value is validated, and any problem is
reported as a single ``PersistenceError``.
"""

import json
import logging
import os
import tempfile
from collections.abc import Callable
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, NoReturn, TypeVar

from bujo.exceptions import BujoError, PersistenceError
from bujo.journal import BulletJournal
from bujo.logs import BaseLog, FutureLog, MonthlyLog
from bujo.models import (
    Collection,
    Entry,
    Event,
    IndexKind,
    Note,
    Signifier,
    Task,
    TaskStatus,
)

logger = logging.getLogger(__name__)

FORMAT_NAME: str = "bujo-journal"
FORMAT_VERSION: int = 4
# Versions encore lisibles : 1 (avant les Monthly Logs), 2 (avant les
# collections) et 3 (avant le Future Log) restent chargeables pour qu'une
# ancienne sauvegarde ne soit pas perdue après une mise à jour.
SUPPORTED_VERSIONS: frozenset[int] = frozenset({1, 2, 3, 4})
MAX_FILE_SIZE: int = 10 * 1024 * 1024  # 10 Mio
FILE_PERMISSIONS: int = 0o600  # lecture/écriture pour le propriétaire seul

_COMMON_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "entry_type",
        "name",
        "description",
        "created_at",
        "log_date",
        "category",
        "signifiers",
    }
)
_ENTRY_KEYS: dict[str, frozenset[str]] = {
    "task": _COMMON_KEYS | {"status"},
    "event": _COMMON_KEYS | {"event_date", "event_time"},
    "note": _COMMON_KEYS,
}
_V1_DOCUMENT_KEYS: frozenset[str] = frozenset(
    {"format", "version", "saved_at", "daily_logs"}
)
_V2_DOCUMENT_KEYS: frozenset[str] = _V1_DOCUMENT_KEYS | {"monthly_logs"}
_DOCUMENT_KEYS: dict[int, frozenset[str]] = {
    1: _V1_DOCUMENT_KEYS,
    2: _V2_DOCUMENT_KEYS,
    3: _V2_DOCUMENT_KEYS | {"collections"},
    4: _V2_DOCUMENT_KEYS | {"collections", "future_log"},
}
_DAILY_LOG_KEYS: frozenset[str] = frozenset({"date", "entries"})
_MONTHLY_LOG_KEYS: frozenset[str] = frozenset({"year", "month", "entries"})
_FUTURE_LOG_KEYS: frozenset[str] = frozenset({"entries"})
_COLLECTION_KEYS: frozenset[str] = frozenset(
    {"id", "name", "description", "created_at", "entry_ids"}
)

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Low-level validation helpers
# ---------------------------------------------------------------------------


def _fail(where: str, message: str) -> NoReturn:
    """Raise a ``PersistenceError`` locating the problem in the document."""
    raise PersistenceError(f"Invalid journal data at {where}: {message}")


def _check_keys(
    data: dict[str, Any], expected: frozenset[str], where: str
) -> None:
    """Ensure ``data`` has exactly the ``expected`` keys."""
    missing = expected - data.keys()
    if missing:
        _fail(where, f"missing field(s) {sorted(missing)}.")
    unknown = data.keys() - expected
    if unknown:
        _fail(where, f"unknown field(s) {sorted(unknown)}.")


def _require_dict(value: Any, where: str) -> dict[str, Any]:
    """Return ``value`` if it is a JSON object, else fail."""
    if not isinstance(value, dict):
        _fail(where, f"expected an object, got {type(value).__name__}.")
    return value


def _require_list(value: Any, where: str) -> list[Any]:
    """Return ``value`` if it is a JSON array, else fail."""
    if not isinstance(value, list):
        _fail(where, f"expected a list, got {type(value).__name__}.")
    return value


def _require_str(value: Any, where: str) -> str:
    """Return ``value`` if it is a string, else fail."""
    if not isinstance(value, str):
        _fail(where, f"expected a string, got {type(value).__name__}.")
    return value


def _require_int(value: Any, where: str) -> int:
    """Return ``value`` if it is an integer, else fail."""
    # bool hérite de int : True ne doit pas passer pour l'entier 1.
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(where, f"expected an integer, got {type(value).__name__}.")
    return value


def _optional_str(value: Any, where: str) -> str | None:
    """Return ``value`` if it is a string or ``None``, else fail."""
    return None if value is None else _require_str(value, where)


def _parse(
    value: Any, parser: Callable[[str], T], kind: str, where: str
) -> T:
    """Parse a string with ``parser`` (ISO date, enum...), else fail."""
    text = _require_str(value, where)
    try:
        return parser(text)
    except ValueError:
        _fail(where, f"{text!r} is not a valid {kind}.")


def _parse_date(value: Any, where: str) -> date:
    """Parse a strict ``YYYY-MM-DD`` date."""
    parsed = _parse(value, date.fromisoformat, "ISO date", where)
    # fromisoformat accepte aussi "20261210" : on impose la forme canonique.
    if parsed.isoformat() != value:
        _fail(where, f"{value!r} is not in YYYY-MM-DD format.")
    return parsed


# ---------------------------------------------------------------------------
# Layer 1: entry <-> dict
# ---------------------------------------------------------------------------


def entry_from_dict(data: Any, where: str = "entry") -> Entry:
    """Rebuild a ``Task``, ``Event`` or ``Note`` from its dictionary.

    The dictionary must follow the format of ``Entry.to_dict()``: every
    field present, no unknown field, and values of the right type.

    Args:
        data: Dictionary produced by ``Entry.to_dict()``.
        where: Location of ``data`` in the document, used in error
            messages.

    Returns:
        The rebuilt entry, with its original ID and creation date.

    Raises:
        PersistenceError: If ``data`` is not a valid serialized entry.
    """
    data = _require_dict(data, where)
    entry_type = data.get("entry_type")
    # isinstance d'abord : une liste n'est pas hashable et ferait planter
    # le test "in" avec une TypeError au lieu d'une PersistenceError.
    if not isinstance(entry_type, str) or entry_type not in _ENTRY_KEYS:
        _fail(f"{where}.entry_type", f"unknown entry type {entry_type!r}.")
    _check_keys(data, _ENTRY_KEYS[entry_type], where)

    signifiers = [
        _parse(raw, Signifier, "signifier", f"{where}.signifiers[{i}]")
        for i, raw in enumerate(
            _require_list(data["signifiers"], f"{where}.signifiers")
        )
    ]
    common: dict[str, Any] = {
        "name": _require_str(data["name"], f"{where}.name"),
        "description": _require_str(
            data["description"], f"{where}.description"
        ),
        "log_date": _parse_date(data["log_date"], f"{where}.log_date"),
        "category": _optional_str(data["category"], f"{where}.category"),
        "signifiers": signifiers,
        "entry_id": _require_str(data["id"], f"{where}.id"),
        "created_at": _parse(
            data["created_at"],
            datetime.fromisoformat,
            "ISO datetime",
            f"{where}.created_at",
        ),
    }

    try:
        # Les constructeurs des modèles (Pôle A) appliquent leurs propres
        # règles métier (nom non vide, etc.) : on les réutilise.
        if entry_type == "task":
            status = _parse(
                data["status"], TaskStatus, "task status", f"{where}.status"
            )
            return Task(status=status, **common)
        if entry_type == "event":
            event_time = data["event_time"]
            return Event(
                event_date=_parse_date(
                    data["event_date"], f"{where}.event_date"
                ),
                event_time=(
                    None
                    if event_time is None
                    else _parse(
                        event_time,
                        time.fromisoformat,
                        "ISO time",
                        f"{where}.event_time",
                    )
                ),
                **common,
            )
        return Note(**common)
    except BujoError as error:
        # Une erreur métier sur des données lues = fichier invalide.
        raise PersistenceError(
            f"Invalid journal data at {where}: {error}"
        ) from error


# ---------------------------------------------------------------------------
# Layer 2: journal <-> document
# ---------------------------------------------------------------------------


def _future_log(journal: BulletJournal) -> FutureLog | None:
    """Return the future log of ``journal``, or ``None`` if never opened.

    ``get_future_log()`` would create it: the index tells whether it
    exists, so saving does not change the journal.
    """
    if journal.index.items(IndexKind.FUTURE):
        return journal.get_future_log()
    return None


def _check_collections(journal: BulletJournal) -> None:
    """Ensure every collection only references entries of the logs.

    Raises:
        PersistenceError: If an entry of a collection is in no log.
    """
    logs: list[BaseLog] = [*journal.daily_logs, *journal.monthly_logs]
    future_log = _future_log(journal)
    if future_log is not None:
        logs.append(future_log)
    for collection in journal.collections:
        for entry_id in collection.entry_ids:
            if not any(entry_id in log for log in logs):
                raise PersistenceError(
                    f"Collection '{collection.name}' references entry "
                    f"'{entry_id}', which is not in any saved log."
                )


def journal_to_dict(journal: BulletJournal) -> dict[str, Any]:
    """Convert a journal into a JSON-compatible document.

    Collections only store the IDs of their entries. The index is not
    saved: the journal rebuilds it when logs and collections are loaded.

    Args:
        journal: Journal to serialize.

    Returns:
        A dictionary with the format name, the format version, the save
        timestamp, the daily logs sorted by date, the monthly logs
        sorted by month, the collections sorted by name and the future
        log (``None`` if it was never opened).

    Raises:
        PersistenceError: If a collection references an entry that is in
            no log, since the document could not be loaded back.
    """
    _check_collections(journal)
    return {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "daily_logs": [
            {
                "date": daily_log.log_date.isoformat(),
                "entries": [entry.to_dict() for entry in daily_log.entries],
            }
            for daily_log in journal.daily_logs
        ],
        "monthly_logs": [
            {
                "year": monthly_log.year,
                "month": monthly_log.month,
                "entries": [entry.to_dict() for entry in monthly_log.entries],
            }
            for monthly_log in journal.monthly_logs
        ],
        "collections": [
            collection.to_dict() for collection in journal.collections
        ],
        # null si le Future Log n'a jamais été ouvert : le recharger vide
        # l'ajouterait à l'index, qui ne serait plus identique.
        "future_log": (
            None
            if (future_log := _future_log(journal)) is None
            else {"entries": [entry.to_dict() for entry in future_log]}
        ),
    }


def _load_entries(
    raw_entries: Any, log: BaseLog, where: str, loaded: dict[str, Entry]
) -> None:
    """Rebuild the entries of one log and add them to ``log``.

    Args:
        raw_entries: Serialized entries of the log.
        log: Daily or monthly log receiving the entries.
        where: Location of the log in the document, for error messages.
        loaded: Entries of the whole journal by ID, updated in place.

    Raises:
        PersistenceError: If an entry is invalid, has an ID already used
            elsewhere in the journal, or is dated outside ``log``.
    """
    for j, raw_entry in enumerate(
        _require_list(raw_entries, f"{where}.entries")
    ):
        entry_where = f"{where}.entries[{j}]"
        entry = entry_from_dict(raw_entry, entry_where)
        # Un ID doit être unique dans tout le journal (jours ET mois) :
        # sinon la recherche par ID devient ambiguë.
        if entry.id in loaded:
            _fail(f"{entry_where}.id", f"duplicate ID {entry.id!r}.")
        if not log.covers(entry.log_date):
            _fail(
                f"{entry_where}.log_date",
                f"{entry.log_date} does not match the {log.kind} log "
                f"{log.label}.",
            )
        loaded[entry.id] = log.add_entry(entry)


def _load_daily_logs(
    raw_logs: Any, journal: BulletJournal, loaded: dict[str, Entry]
) -> None:
    """Rebuild the daily logs of the document into ``journal``."""
    seen_dates: set[date] = set()
    for i, raw_log in enumerate(
        _require_list(raw_logs, "document.daily_logs")
    ):
        where = f"daily_logs[{i}]"
        raw_log = _require_dict(raw_log, where)
        _check_keys(raw_log, _DAILY_LOG_KEYS, where)
        log_date = _parse_date(raw_log["date"], f"{where}.date")
        if log_date in seen_dates:
            _fail(f"{where}.date", f"duplicate daily log {log_date}.")
        seen_dates.add(log_date)
        _load_entries(
            raw_log["entries"], journal.get_daily_log(log_date), where, loaded
        )


def _load_monthly_logs(
    raw_logs: Any, journal: BulletJournal, loaded: dict[str, Entry]
) -> None:
    """Rebuild the monthly logs of the document into ``journal``."""
    seen_months: set[tuple[int, int]] = set()
    for i, raw_log in enumerate(
        _require_list(raw_logs, "document.monthly_logs")
    ):
        where = f"monthly_logs[{i}]"
        raw_log = _require_dict(raw_log, where)
        _check_keys(raw_log, _MONTHLY_LOG_KEYS, where)
        year = _require_int(raw_log["year"], f"{where}.year")
        month = _require_int(raw_log["month"], f"{where}.month")
        try:
            # Validation par le modèle (Pôle B) avant de toucher au journal,
            # pour ne pas écrire d'erreur dans errors.log via le journal.
            MonthlyLog(year, month)
        except BujoError as error:
            raise PersistenceError(
                f"Invalid journal data at {where}: {error}"
            ) from error
        if (year, month) in seen_months:
            _fail(where, f"duplicate monthly log {year:04d}-{month:02d}.")
        seen_months.add((year, month))
        _load_entries(
            raw_log["entries"],
            journal.get_monthly_log(year, month),
            where,
            loaded,
        )


def _load_future_log(
    raw_log: Any, journal: BulletJournal, loaded: dict[str, Entry]
) -> None:
    """Rebuild the future log of the document into ``journal``."""
    if raw_log is None:
        return
    raw_log = _require_dict(raw_log, "future_log")
    _check_keys(raw_log, _FUTURE_LOG_KEYS, "future_log")
    _load_entries(
        raw_log["entries"], journal.get_future_log(), "future_log", loaded
    )


def _load_collections(
    raw_collections: Any, journal: BulletJournal, loaded: dict[str, Entry]
) -> None:
    """Rebuild the collections of the document into ``journal``.

    Args:
        raw_collections: Serialized collections of the document.
        journal: Journal whose logs are already loaded.
        loaded: Entries of the logs by ID, referenced by the collections.

    Raises:
        PersistenceError: If a collection is invalid, has an ID already
            used, or references an unknown entry or twice the same one.
    """
    seen_ids: set[str] = set()
    for i, raw in enumerate(
        _require_list(raw_collections, "document.collections")
    ):
        where = f"collections[{i}]"
        raw = _require_dict(raw, where)
        _check_keys(raw, _COLLECTION_KEYS, where)
        fields: dict[str, Any] = {
            "name": _require_str(raw["name"], f"{where}.name"),
            "description": _require_str(
                raw["description"], f"{where}.description"
            ),
            "collection_id": _require_str(raw["id"], f"{where}.id"),
            "created_at": _parse(
                raw["created_at"],
                datetime.fromisoformat,
                "ISO datetime",
                f"{where}.created_at",
            ),
        }
        try:
            collection = Collection(**fields)
        except BujoError as error:
            raise PersistenceError(
                f"Invalid journal data at {where}: {error}"
            ) from error
        if collection.id in seen_ids:
            _fail(f"{where}.id", f"duplicate collection {collection.id!r}.")
        seen_ids.add(collection.id)

        for j, raw_id in enumerate(
            _require_list(raw["entry_ids"], f"{where}.entry_ids")
        ):
            id_where = f"{where}.entry_ids[{j}]"
            entry_id = _require_str(raw_id, id_where)
            if entry_id not in loaded:
                _fail(id_where, f"unknown entry {entry_id!r}.")
            if entry_id in collection:
                _fail(id_where, f"duplicate entry {entry_id!r}.")
            # Même objet que dans le log, pas une copie : terminer la tâche
            # dans le log la termine aussi dans la collection.
            collection.add_entry(loaded[entry_id])
        journal.add_collection(collection)


def _check_envelope(data: dict[str, Any]) -> int:
    """Validate the format, version and save time; return the version."""
    if "version" not in data:
        _fail("document", "missing field(s) ['version'].")
    version = data["version"]
    # type() et pas isinstance : bool hérite de int (True passerait pour la
    # version 1), et une liste ferait planter le test "in" (non hashable).
    if type(version) is not int or version not in SUPPORTED_VERSIONS:
        _fail(
            "document.version",
            f"unsupported version {version!r} "
            f"(expected one of {sorted(SUPPORTED_VERSIONS)}).",
        )
    _check_keys(data, _DOCUMENT_KEYS[version], "document")
    if data["format"] != FORMAT_NAME:
        _fail("document.format", f"expected {FORMAT_NAME!r}.")
    _parse(
        data["saved_at"],
        datetime.fromisoformat,
        "ISO datetime",
        "document.saved_at",
    )
    return version


def journal_from_dict(data: Any) -> BulletJournal:
    """Rebuild a journal from a document made by ``journal_to_dict``.

    Older documents are still accepted: version 1 has no monthly logs,
    versions 1 and 2 have no collections and versions 1 to 3 have no
    future log.

    Args:
        data: Decoded JSON document.

    Returns:
        A new ``BulletJournal`` containing every saved entry.

    Raises:
        PersistenceError: If the document is invalid, from an unsupported
            version, contains duplicate logs or IDs, or has a collection
            referencing an unknown entry.
    """
    data = _require_dict(data, "document")
    version = _check_envelope(data)

    journal = BulletJournal()
    loaded: dict[str, Entry] = {}
    _load_daily_logs(data["daily_logs"], journal, loaded)
    if version >= 2:
        _load_monthly_logs(data["monthly_logs"], journal, loaded)
    if version >= 4:
        _load_future_log(data["future_log"], journal, loaded)
    if version >= 3:
        # En dernier : les collections référencent les entrées des logs.
        _load_collections(data["collections"], journal, loaded)
    return journal


# ---------------------------------------------------------------------------
# Layer 3: document <-> file
# ---------------------------------------------------------------------------


def _reject_constant(constant: str) -> NoReturn:
    """Refuse ``NaN`` and ``Infinity``, which are not valid JSON."""
    raise PersistenceError(f"Invalid JSON value {constant!r}.")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a JSON object, refusing duplicate keys.

    With duplicate keys, ``json`` silently keeps the last value: a
    tampered file could hide a value behind another one.
    """
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PersistenceError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


class JsonStorage:
    """Save and load a ``BulletJournal`` to and from a JSON file.

    Example:
        >>> storage = JsonStorage("journal.json")  # doctest: +SKIP
        >>> storage.save(journal)  # doctest: +SKIP
        >>> journal = storage.load()  # doctest: +SKIP
    """

    def __init__(self, path: str | Path) -> None:
        """Bind the storage to a ``.json`` file path.

        Args:
            path: Location of the JSON file. Parent directories are
                created on the first save.

        Raises:
            PersistenceError: If ``path`` does not end with ``.json``.
        """
        self._path: Path = Path(path)
        if self._path.suffix.lower() != ".json":
            raise PersistenceError(
                f"Journal file must have a .json extension: {self._path}."
            )

    @property
    def path(self) -> Path:
        """Return the path of the JSON file."""
        return self._path

    def exists(self) -> bool:
        """Return whether a saved journal file exists at ``path``."""
        return self._path.is_file()

    def save(self, journal: BulletJournal) -> None:
        """Write ``journal`` to the file atomically.

        The document is first written to a temporary file in the same
        directory, then moved over the target in one step
        (``os.replace``). If anything fails midway, the previous save is
        left untouched.

        Args:
            journal: Journal to save.

        Raises:
            PersistenceError: If the file cannot be written, or if a
                collection references an entry that is in no log.
        """
        try:
            document = journal_to_dict(journal)
        except PersistenceError as error:
            logger.error("Cannot save journal to %s: %s", self._path, error)
            raise
        text = json.dumps(
            document,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        temp_path: Path | None = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            # Même dossier que la cible : os.replace est alors atomique.
            fd, temp_name = tempfile.mkstemp(
                dir=self._path.parent,
                prefix=f".{self._path.name}.",
                suffix=".tmp",
            )
            temp_path = Path(temp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as temp_file:
                temp_file.write(text)
                temp_file.flush()
                os.fsync(temp_file.fileno())
            os.chmod(temp_path, FILE_PERMISSIONS)
            os.replace(temp_path, self._path)
        except OSError as error:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            logger.error("Cannot save journal to %s: %s", self._path, error)
            raise PersistenceError(
                f"Cannot save journal to {self._path}: {error}"
            ) from error
        logger.info(
            "Saved journal to %s "
            "(%d daily logs, %d monthly logs, %d collections).",
            self._path,
            len(journal.daily_logs),
            len(journal.monthly_logs),
            len(journal.collections),
        )

    def load(self) -> BulletJournal:
        """Read, validate and rebuild the journal stored in the file.

        Returns:
            A new ``BulletJournal`` equal to the one that was saved.

        Raises:
            PersistenceError: If the file is missing, too large, not UTF-8,
                not valid JSON, or does not describe a valid journal.
        """
        try:
            journal = journal_from_dict(self._read_document())
        except PersistenceError as error:
            logger.error("Cannot load journal from %s: %s", self._path, error)
            raise
        logger.info(
            "Loaded journal from %s "
            "(%d daily logs, %d monthly logs, %d collections).",
            self._path,
            len(journal.daily_logs),
            len(journal.monthly_logs),
            len(journal.collections),
        )
        return journal

    def _read_document(self) -> Any:
        """Return the decoded JSON content of the file.

        Raises:
            PersistenceError: If the file cannot be read or decoded.
        """
        try:
            if not self._path.is_file():
                raise PersistenceError(
                    f"No journal file at {self._path}."
                )
            # Taille vérifiée AVANT lecture : un fichier énorme ne doit
            # pas saturer la mémoire.
            size = self._path.stat().st_size
            if size > MAX_FILE_SIZE:
                raise PersistenceError(
                    f"Journal file is too large ({size} bytes, "
                    f"max {MAX_FILE_SIZE})."
                )
            text = self._path.read_text(encoding="utf-8")
        except OSError as error:
            raise PersistenceError(
                f"Cannot read journal file {self._path}: {error}"
            ) from error
        except UnicodeDecodeError as error:
            raise PersistenceError(
                f"Journal file {self._path} is not valid UTF-8."
            ) from error
        try:
            return json.loads(
                text,
                parse_constant=_reject_constant,
                object_pairs_hook=_reject_duplicate_keys,
            )
        except json.JSONDecodeError as error:
            raise PersistenceError(
                f"Journal file {self._path} is not valid JSON: {error}"
            ) from error
