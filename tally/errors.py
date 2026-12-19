"""Errors the ledger raises when a rule is broken."""


class CurrencyMismatchError(ValueError):
    """Raised when amounts in two different currencies are combined."""


class InvalidTransactionError(ValueError):
    """Raised when a transaction breaks a bookkeeping rule."""


class IdempotencyKeyConflictError(ValueError):
    """Raised when an idempotency key that was already used is sent again with a different event."""
