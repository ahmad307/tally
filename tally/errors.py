"""Errors the ledger raises when a rule is broken."""


class CurrencyMismatchError(ValueError):
    """Raised when amounts in two different currencies are combined."""


class InvalidTransactionError(ValueError):
    """Raised when a transaction breaks a bookkeeping rule."""
