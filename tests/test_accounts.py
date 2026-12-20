"""Tests for tally/accounts.py: one class per method."""

from datetime import datetime
from uuid import uuid4

import pytest

from tally.accounts import Account, AccountId, AccountType
from tally.money import Currency
from tests.helpers import OPENED_AT, day


class TestAccountPostInit:
    def test_rejects_an_opening_time_without_a_timezone(self) -> None:
        with pytest.raises(ValueError):
            Account(AccountId(uuid4()), AccountType.CUSTOMER, Currency.AED, datetime(2026, 1, 1))


def make_account() -> Account:
    return Account(AccountId(uuid4()), AccountType.CUSTOMER, Currency.AED, OPENED_AT)


class TestDayNumberOn:
    def test_opening_day_is_day_one(self) -> None:
        assert make_account().day_number_on(day(1)) == 1

    def test_counts_days_after_the_opening_day(self) -> None:
        assert make_account().day_number_on(day(6)) == 6

    def test_rejects_a_date_before_the_account_opened(self) -> None:
        with pytest.raises(ValueError):
            make_account().day_number_on(day(0))
