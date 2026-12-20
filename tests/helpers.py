"""Shared helpers for the tests."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from tally.accounts import AccountId
from tally.exchange_rates import ExchangeRate
from tally.ledger import Ledger
from tally.money import Currency
from tally.simulation import FixedExchangeRateProvider, aed, bhd

__all__ = ["OPENED_AT", "BHD_TO_AED_RATE", "aed", "bhd", "day", "new_ledger", "close_days"]

OPENED_AT = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
"""When test accounts open: Day 1."""

BHD_TO_AED_RATE = ExchangeRate(Currency.BHD, Currency.AED, Decimal("9.7673"), "test", OPENED_AT)
"""1 BHD = 9.7673 AED, the same rate the fixed provider returns."""


def day(number: int) -> date:
    """Return the date of a test day. Day 1 is the day test accounts open."""
    return OPENED_AT.date() + timedelta(days=number - 1)


def new_ledger() -> Ledger:
    """Return an empty ledger that uses the fixed exchange rate."""
    return Ledger(FixedExchangeRateProvider())


def close_days(ledger: Ledger, account_id: AccountId, through_day: int) -> None:
    """Close the account's days in order, from Day 1 up to and including `through_day`."""
    for number in range(1, through_day + 1):
        ledger.close_day(account_id, day(number))
