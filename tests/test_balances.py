"""Tests for tally/balances.py: one class per method."""

from uuid import uuid4

import pytest

from tally.accounts import AccountId
from tally.errors import UnknownAccountError
from tally.money import Currency
from tests.helpers import OPENED_AT, aed, day, new_ledger


class TestAccount:
    def test_returns_the_opened_account(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.BHD, OPENED_AT)
        account = ledger.balances.account(account_id)
        assert account.account_id == account_id and account.currency is Currency.BHD

    def test_raises_unknown_account_for_an_id_that_was_never_opened(self) -> None:
        with pytest.raises(UnknownAccountError):
            new_ledger().balances.account(AccountId(uuid4()))


class TestLedgerBalance:
    def test_adds_credits_and_subtracts_debits(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.withdraw(account_id, aed("30"), day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == aed("70")

    def test_ignores_postings_dated_after_the_given_date(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.deposit(account_id, aed("50"), day(3))
        assert ledger.balances.ledger_balance(account_id, day(2)) == aed("100")


class TestActiveHolds:
    def test_lists_a_placed_hold_with_its_amount(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        hold_id = ledger.authorize(account_id, aed("40"), day(1))
        assert ledger.balances.active_holds(account_id) == {hold_id: aed("40")}

    def test_leaves_out_released_and_captured_holds(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.release(ledger.authorize(account_id, aed("10"), day(1)))
        ledger.capture(ledger.authorize(account_id, aed("20"), day(1)), aed("20"), day(1))
        assert ledger.balances.active_holds(account_id) == {}


class TestAvailableBalance:
    def test_subtracts_active_holds_from_the_ledger_balance(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.authorize(account_id, aed("30"), day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == aed("100")
        assert ledger.balances.available_balance(account_id, day(1)) == aed("70")
