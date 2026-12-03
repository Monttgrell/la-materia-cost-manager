"""Custom exception hierarchy for La Matería Cost Manager."""

from dataclasses import dataclass, field


class LaMateriaError(Exception):
    """Base application exception."""


class ValidationError(LaMateriaError):
    """Raised when input data violates business or format rules."""


class FinancialCalculationError(ValidationError):
    """Raised when proration or commercial calculation cannot be completed safely."""


class AuthorizationError(LaMateriaError):
    """Raised when the current user lacks permission for an action."""


class AuthenticationError(LaMateriaError):
    """Raised on invalid credentials or inactive user login."""


class NotFoundError(LaMateriaError):
    """Raised when a referenced entity does not exist."""


class ConflictError(LaMateriaError):
    """Raised on uniqueness conflicts or referential deletion protection."""


class ConcurrencyError(LaMateriaError):
    """Raised on stale optimistic lock version or single-instance lock contention."""


@dataclass(frozen=True)
class ExcelCellError:
    sheet: str
    row: int
    column: str
    reason: str


class ExcelImportError(ValidationError):
    """Raised when an Excel workbook fails validation."""

    def __init__(self, message: str, errors: list[ExcelCellError] | None = None) -> None:
        super().__init__(message)
        self.errors: list[ExcelCellError] = errors or []


class BackupError(LaMateriaError):
    """Raised when backup creation or restore validation fails."""


@dataclass
class OperationWarning:
    code: str
    message: str
    details: dict[str, str] = field(default_factory=dict)
