"""Everything that can happen in the ledger. Events are facts: once recorded, they never change."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import NewType
from uuid import UUID

from tally.accounts import Account, AccountId
from tally.money import Money
from tally.transactions import Transaction, TransactionId

HoldId = NewType("HoldId", UUID)
"""Unique identifier of a hold placed by an authorization, created with uuid4()."""


@dataclass(frozen=True, slots=True)
class Event:
    """Base class for everything that can be recorded in the ledger."""


@dataclass(frozen=True, slots=True)
class AccountOpened(Event):
    """A new account was opened."""

    account: Account


@dataclass(frozen=True, slots=True)
class TransactionPosted(Event):
    """Money moved between accounts. This is the only event that changes balances."""

    transaction: Transaction


@dataclass(frozen=True, slots=True)
class HoldPlaced(Event):
    """An authorization was approved and money was reserved, without moving it yet."""

    hold_id: HoldId
    account_id: AccountId
    amount: Money
    placed_date: date
    expiry_date: date


@dataclass(frozen=True, slots=True)
class AuthorizationDeclined(Event):
    """An authorization was refused because the account didn't have enough available money."""

    account_id: AccountId
    requested_amount: Money
    available_balance: Money
    declined_date: date


@dataclass(frozen=True, slots=True)
class HoldCaptured(Event):
    """A hold was used in full, and its money was moved by the given transaction."""

    hold_id: HoldId
    capture_transaction_id: TransactionId


@dataclass(frozen=True, slots=True)
class HoldReleased(Event):
    """A hold was cancelled before its expiry, freeing the reserved money."""

    hold_id: HoldId


@dataclass(frozen=True, slots=True)
class HoldExpired(Event):
    """A hold reached the close of its expiry day without being captured."""

    hold_id: HoldId
    expired_date: date


@dataclass(frozen=True, slots=True)
class InterestAccrued(Event):
    """A day's interest was worked out and noted, but not paid yet."""

    account_id: AccountId
    accrual_date: date
    closing_balance: Money
    interest_amount: Money


@dataclass(frozen=True, slots=True)
class DayClosed(Event):
    """An account's day was closed, with the balance used for that day's fee and interest."""

    account_id: AccountId
    closed_date: date
    closing_balance: Money


@dataclass(frozen=True, slots=True)
class RecordedEvent:
    """An event as it is stored in the ledger's history.

    `sequence_number` is its position in the history, starting at 1.
    `recorded_at` is the system time it was recorded.
    `idempotency_key` is an optional caller-chosen key that stops the same
    request from being recorded twice.
    """

    sequence_number: int
    recorded_at: datetime
    idempotency_key: str | None
    event: Event
