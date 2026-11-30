"""Custom domain exceptions for the Bullet Journal library."""


class BujoError(Exception):
    """Represent the base exception for all Bullet Journal errors."""

    def __init__(
        self,
        message: str = "A Bullet Journal error occurred.",
    ) -> None:
        """Initialize the base Bullet Journal exception."""
        super().__init__(message)


class ValidationError(BujoError):
    """Represent an error raised when input validation fails."""

    def __init__(self, message: str = "Validation failed.") -> None:
        """Initialize the validation exception."""
        super().__init__(message)


class EmptyNameError(ValidationError):
    """Represent an error raised when an entry or collection name is empty."""

    def __init__(
        self,
        message: str = "Name must be a non-empty string.",
    ) -> None:
        """Initialize the empty-name validation exception."""
        super().__init__(message)


class InvalidDateError(ValidationError):
    """Represent an error raised when a date or time value is invalid."""

    def __init__(
        self,
        message: str = "Provided date or time value is invalid.",
    ) -> None:
        """Initialize the invalid-date validation exception."""
        super().__init__(message)


class InvalidSignifierError(ValidationError):
    """Represent an error raised when an unsupported signifier is provided."""

    def __init__(
        self,
        message: str = "Provided signifier is not valid.",
    ) -> None:
        """Initialize the invalid-signifier validation exception."""
        super().__init__(message)


class EntryNotFoundError(BujoError):
    """Represent an error raised when a requested entry cannot be found."""

    def __init__(
        self,
        message: str = "Requested entry was not found.",
    ) -> None:
        """Initialize the entry-not-found exception."""
        super().__init__(message)


class InvalidStateTransitionError(BujoError):
    """Represent an error raised on an illegal state transition."""

    def __init__(
        self,
        message: str = "Requested state transition is not allowed.",
    ) -> None:
        """Initialize the invalid-state-transition exception."""
        super().__init__(message)


class PersistenceError(BujoError):
    """Represent an error raised while saving or loading journal data."""

    def __init__(
        self,
        message: str = "Failed to persist or load journal data.",
    ) -> None:
        """Initialize the persistence exception."""
        super().__init__(message)
