from fastapi import HTTPException, status


class PTOSException(Exception):
    """Base exception for all PTOS-specific errors."""
    def __init__(self, message: str, code: str = "PTOS_ERROR"):
        self.message = message
        self.code = code
        super().__init__(message)


class AuthenticationError(PTOSException):
    """Raised when authentication fails (bad credentials, expired token)."""
    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, code="AUTH_ERROR")


class AuthorizationError(PTOSException):
    """Raised when a user tries to access something they're not allowed to."""
    def __init__(self, message: str = "Insufficient permissions"):
        super().__init__(message, code="AUTHORIZATION_ERROR")


class NotFoundError(PTOSException):
    """Raised when a requested resource doesn't exist."""
    def __init__(self, resource: str, identifier: str):
        super().__init__(
            f"{resource} with identifier '{identifier}' not found",
            code="NOT_FOUND"
        )


class DuplicateError(PTOSException):
    """Raised when trying to create a resource that already exists."""
    def __init__(self, resource: str, field: str, value: str):
        super().__init__(
            f"{resource} with {field} '{value}' already exists",
            code="DUPLICATE_ERROR"
        )


class ValidationError(PTOSException):
    """Raised when business logic validation fails."""
    def __init__(self, message: str):
        super().__init__(message, code="VALIDATION_ERROR")


class DatabaseError(PTOSException):
    """Raised when a database operation fails unexpectedly."""
    def __init__(self, message: str = "Database operation failed"):
        super().__init__(message, code="DB_ERROR")


# ── HTTP Exception helpers ─────────────────────────────────────────────
# These convert our custom exceptions to FastAPI HTTP responses

def raise_unauthorized(message: str = "Not authenticated") -> None:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def raise_forbidden(message: str = "Access forbidden") -> None:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=message,
    )


def raise_not_found(resource: str, identifier: str = "") -> None:
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"{resource}{f' ({identifier})' if identifier else ''} not found",
    )


def raise_conflict(message: str) -> None:
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=message,
    )