"""Core package for the Python Bullet Journal (`bujo`) library."""

from bujo.exceptions import (
    BujoError,
    EmptyNameError,
    EntryNotFoundError,
    InvalidDateError,
    InvalidSignifierError,
    InvalidStateTransitionError,
    PersistenceError,
    ValidationError,
)
from bujo.models import (
    Collection,
    Entry,
    EntryContainer,
    Event,
    Index,
    IndexItem,
    IndexKind,
    Note,
    Signifier,
    Task,
    TaskStatus,
)
from bujo.search import search_entries

__version__: str = "0.1.0"

__all__: list[str] = [
    "__version__",
    "BujoError",
    "ValidationError",
    "EmptyNameError",
    "InvalidDateError",
    "InvalidSignifierError",
    "EntryNotFoundError",
    "InvalidStateTransitionError",
    "PersistenceError",
    "Collection",
    "Entry",
    "EntryContainer",
    "Event",
    "Index",
    "IndexItem",
    "IndexKind",
    "Note",
    "Signifier",
    "Task",
    "TaskStatus",
    "search_entries",
]
