"""Transactions: balanced movements of money between accounts."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from enum import StrEnum, auto
from typing import NewType
from uuid import UUID

from tally.accounts import AccountId
from tally.errors import InvalidTransactionError
from tally.exchange_rates import ExchangeRate
from tally.money import Currency, Money

TransactionId = NewType("TransactionId", UUID)
"""Unique identifier of a transaction, created with uuid4()."""


class TransactionType(StrEnum):
    """Why money moved."""

    DEPOSIT = auto()
    WITHDRAWAL = auto()
    TRANSFER = auto()
    HOLD_CAPTURE = auto()
    OVERDRAFT_FEE = auto()
    INTEREST = auto()
    REVERSAL = auto()


@dataclass(frozen=True, slots=True)
class AccountPosting:
    """One line of a transaction: an amount added to or taken from one account.

    A positive amount raises the account's balance; a negative amount lowers it.
    """

    account_id: AccountId
    amount: Money

    def __post_init__(self) -> None:
        """Reject postings of zero, which move nothing."""
        if self.amount.is_zero():
            raise InvalidTransactionError(f"posting to {self.account_id} is zero")


@dataclass(frozen=True, slots=True)
class Transaction:
    """A movement of money between accounts that always balances.

    For each currency, the postings add up to zero: whatever leaves one
    account enters another. A transaction that mixes currencies must carry
    the exchange rate it used.
    """

    transaction_id: TransactionId
    transaction_type: TransactionType
    value_date: date
    postings: tuple[AccountPosting, ...]
    reversed_transaction_id: TransactionId | None = None
    exchange_rate: ExchangeRate | None = None

    def __post_init__(self) -> None:
        """Check rules every transaction must follow."""
        object.__setattr__(self, "postings", tuple(self.postings))
        if len(self.postings) < 2:
            raise InvalidTransactionError("a transaction needs at least two postings")

        total_per_currency: dict[Currency, int] = defaultdict(int)
        for posting in self.postings:
            total_per_currency[posting.amount.currency] += posting.amount.minor_units
        unbalanced = {currency.code: total for currency, total in total_per_currency.items() if total}
        if unbalanced:
            raise InvalidTransactionError(f"postings don't add up to zero: {unbalanced}")

        currencies_used = set(total_per_currency)
        if len(currencies_used) > 1 and (
            self.exchange_rate is None or not self.exchange_rate.includes_currencies(currencies_used)
        ):
            raise InvalidTransactionError("a transaction that mixes currencies needs a matching exchange rate")
        if len(currencies_used) > 1:
            self._require_amounts_match_exchange_rate()

        is_reversal = self.transaction_type is TransactionType.REVERSAL
        if is_reversal != (self.reversed_transaction_id is not None):
            raise InvalidTransactionError("a reversal must name the transaction it reverses, and only a reversal may")

    def _require_amounts_match_exchange_rate(self) -> None:
        """Check that the amount moved in one currency converts exactly to the amount moved in the other.

        Either side may be the starting amount, so converting in either direction is accepted.
        """
        rate = self.exchange_rate
        assert rate is not None
        from_side = self._amount_moved_in(rate.from_currency)
        to_side = self._amount_moved_in(rate.to_currency)
        if rate.convert(from_side) != to_side and rate.convert(to_side) != from_side:
            exchange_rate = f"1 {rate.from_currency} = {rate.rate} {rate.to_currency}"
            raise InvalidTransactionError(f"{from_side} and {to_side} don't match the exchange rate {exchange_rate}")

    def _amount_moved_in(self, currency: Currency) -> Money:
        """Return the total amount moved in one currency (the sum of its positive postings)."""
        total = Money.zero(currency)
        for posting in self.postings:
            if posting.amount.currency is currency and posting.amount.is_positive():
                total = total + posting.amount
        return total

    def postings_for_account(self, account_id: AccountId) -> tuple[AccountPosting, ...]:
        """Return the postings that affect the given account."""
        return tuple(posting for posting in self.postings if posting.account_id == account_id)

    def create_reversal(self, reversal_id: TransactionId, value_date: date) -> Transaction:
        """Return a new transaction that undoes this one."""
        return Transaction(
            transaction_id=reversal_id,
            transaction_type=TransactionType.REVERSAL,
            value_date=value_date,
            postings=tuple(AccountPosting(posting.account_id, -posting.amount) for posting in self.postings),
            reversed_transaction_id=self.transaction_id,
            exchange_rate=self.exchange_rate,
        )
