"""Thematic collection model for grouping Bullet Journal entries."""

import logging
from datetime import datetime
from typing import Any

from bujo.models.container import EntryContainer
from bujo.models.validators import (
    validate_created_at,
    validate_identifier,
    validate_non_empty_str,
    validate_str,
)

# Traces DEBUG uniquement : errors.log reste réservé à la façade BulletJournal.
logger = logging.getLogger(__name__)


class Collection(EntryContainer):
    """Represent a thematic Bullet Journal page indexing entries by ID."""

    def __init__(
        self,
        name: str,
        description: str = "",
        collection_id: str | None = None,
        created_at: datetime | None = None,
    ) -> None:
        """Initialize a thematic collection with validated metadata.

        Args:
            name: Non-empty title of the collection.
            description: Optional description of the collection.
            collection_id: Optional explicit identifier (UUID4 by default).
            created_at: Optional creation timestamp (now by default).
        """
        super().__init__()
        self._id: str = validate_identifier(collection_id, "Collection ID")
        self._name: str = validate_non_empty_str(name, "Collection name")
        self._description: str = validate_str(
            description, "Collection description"
        )
        self._created_at: datetime = validate_created_at(created_at)
        logger.debug("Created collection '%s' (%s).", self._name, self._id)

    @property
    def container_label(self) -> str:
        """Return the readable label used in logs and error messages."""
        return f"collection '{self._name}'"

    @property
    def id(self) -> str:
        """Return the unique identifier of the collection."""
        return self._id

    @property
    def name(self) -> str:
        """Return the title of the collection."""
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        """Update the collection name after validating it is non-empty."""
        validated = validate_non_empty_str(value, "Collection name")
        previous = self._name
        self._name = validated
        logger.debug(
            "Renamed collection '%s' (%s) to '%s'.",
            previous,
            self._id,
            validated,
        )

    @property
    def description(self) -> str:
        """Return the description of the collection."""
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        """Update the collection description after validation."""
        self._description = validate_str(value, "Collection description")

    @property
    def created_at(self) -> datetime:
        """Return the creation timestamp of the collection."""
        return self._created_at

    def __repr__(self) -> str:
        """Return a debug representation of the collection."""
        return (
            f"Collection(id={self._id!r}, name={self._name!r}, "
            f"entries={len(self)})"
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize collection metadata and referenced entry IDs.

        Returns:
            A dictionary matching the JSON persistence v2 contract.
        """
        # Choix recommandé (revue PR #8) : stocker uniquement les IDs d'entrées
        # plutôt que leurs dicts complets pour éviter de dupliquer une même
        # entrée (log + collection) en deux objets distincts au rechargement.
        return {
            "id": self._id,
            "name": self._name,
            "description": self._description,
            "created_at": self._created_at.isoformat(),
            "entry_ids": self.entry_ids,
        }
