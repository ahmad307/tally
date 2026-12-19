"""Accounts and their types."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum, auto
from typing import NewType
from uuid import UUID

from tally.money import Currency

AccountId = NewType("AccountId", UUID)
"""Unique identifier of an account, created with uuid4()."""


class AccountType(StrEnum):
    """What an account is used for."""

    CUSTOMER = auto()
    """A customer's own account."""

    FEE_INCOME = auto()
    """Receives the overdraft fees charged to customers."""

    INTEREST_EXPENSE = auto()
    """Pays the interest credited to customers."""

    SETTLEMENT = auto()
    """Where money enters or leaves the ledger, e.g. deposits and withdrawals."""

    CURRENCY_EXCHANGE = auto()
    """Records each conversion from a currency to another."""


@dataclass(frozen=True, slots=True)
class Account:
    """An account's fixed details.

    An account doesn't store its balance; the balance is always worked out
    from the recorded history.
    """

    account_id: AccountId
    account_type: AccountType
    currency: Currency
    opened_at: datetime

    def __post_init__(self) -> None:
        """Reject an opening time without a timezone."""
        if self.opened_at.tzinfo is None:
            raise ValueError("opened_at must include a timezone")

    def day_number_on(self, on_date: date) -> int:
        """Return which day of the account's life a date is. The opening day is Day 1."""
        opening_day = self.opened_at.date()
        if on_date < opening_day:
            raise ValueError(f"{on_date} is before account {self.account_id} opened on {opening_day}")
        return (on_date - opening_day).days + 1
