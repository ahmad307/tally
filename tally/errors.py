"""Errors the ledger raises when a rule is broken."""


class LedgerError(Exception):
    """Base class for every error the ledger raises, so callers can catch them all at once."""


class CurrencyMismatchError(LedgerError, ValueError):
    """Raised when amounts in two different currencies are combined."""


class InvalidTransactionError(LedgerError, ValueError):
    """Raised when a transaction breaks a bookkeeping rule."""


class UnknownAccountError(LedgerError, LookupError):
    """Raised when an account ID doesn't match any opened account."""


class IdempotencyKeyConflictError(LedgerError, ValueError):
    """Raised when an idempotency key that was already used is sent again with a different event."""


class UnknownTransactionError(LedgerError, LookupError):
    """Raised when a transaction ID doesn't match any posted transaction."""


class InvalidAmountError(LedgerError, ValueError):
    """Raised when an amount is zero or negative where a positive amount is required."""


class ValueDateClosedError(LedgerError, ValueError):
    """Raised when a value date falls on or before a day that has already been closed."""


class AuthorizationDeclinedError(LedgerError):
    """Raised when an authorization would leave the available balance below zero."""


class HoldNotActiveError(LedgerError, ValueError):
    """Raised when a hold doesn't exist, or was already captured, released or expired."""


class DayCloseOutOfOrderError(LedgerError, ValueError):
    """Raised when a day is closed out of order: days are closed one by one, starting with the opening day."""


class SettlementAmountMismatchError(LedgerError, ValueError):
    """Raised when a hold is settled for an amount other than the amount it reserved."""
