"""Tests for tally/ledger.py: one class per method."""

from uuid import uuid4

import pytest

from tally.accounts import AccountId, AccountType
from tally.errors import (
    AuthorizationDeclinedError,
    CurrencyMismatchError,
    DayCloseOutOfOrderError,
    HoldNotActiveError,
    InvalidAmountError,
    InvalidTransactionError,
    SettlementAmountMismatchError,
    UnknownAccountError,
    UnknownTransactionError,
)
from tally.events import AuthorizationDeclined, DayClosed, HoldId, HoldPlaced, TransactionPosted
from tally.ledger import Ledger
from tally.money import Currency
from tally.transactions import Transaction, TransactionId
from tests.helpers import OPENED_AT, aed, bhd, close_days, day, new_ledger


class TestOpenAccount:
    def test_opens_a_customer_account_in_the_given_currency_at_the_given_time(self) -> None:
        ledger = new_ledger()
        account = ledger.balances.account(ledger.open_account(Currency.BHD, OPENED_AT))
        assert account.account_type is AccountType.CUSTOMER
        assert account.currency is Currency.BHD
        assert account.opened_at == OPENED_AT


class TestDeposit:
    def test_raises_the_balance_and_lowers_the_settlement_account(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        settlement_id = ledger.system_account(AccountType.SETTLEMENT, Currency.AED)
        assert ledger.balances.ledger_balance(account_id, day(1)) == aed("100")
        assert ledger.balances.ledger_balance(settlement_id, day(1)) == -aed("100")

    def test_rejects_a_zero_amount(self) -> None:
        ledger = new_ledger()
        with pytest.raises(InvalidAmountError):
            ledger.deposit(ledger.open_account(Currency.AED, OPENED_AT), aed("0"), day(1))

    def test_rejects_an_amount_in_another_currency(self) -> None:
        ledger = new_ledger()
        with pytest.raises(CurrencyMismatchError):
            ledger.deposit(ledger.open_account(Currency.AED, OPENED_AT), bhd("1"), day(1))

    def test_rejects_depositing_into_a_system_account(self) -> None:
        ledger = new_ledger()
        with pytest.raises(UnknownAccountError):
            ledger.deposit(ledger.system_account(AccountType.SETTLEMENT, Currency.AED), aed("1"), day(1))

    def test_accepts_a_backdated_value_date_on_a_day_that_was_already_closed(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.close_day(account_id, day(1))
        ledger.deposit(account_id, aed("1"), day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == aed("1")


class TestWithdraw:
    def test_lowers_the_balance(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.withdraw(account_id, aed("40"), day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == aed("60")

    def test_allows_the_balance_to_go_negative_because_there_is_no_overdraft_limit(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.withdraw(account_id, aed("1000"), day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == -aed("1000")


class TestTransfer:
    def test_moves_money_between_accounts_in_the_same_currency(self) -> None:
        ledger = new_ledger()
        sender, receiver = ledger.open_account(Currency.AED, OPENED_AT), ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(sender, aed("100"), day(1))
        ledger.transfer(sender, receiver, aed("40"), day(1))
        assert ledger.balances.ledger_balance(sender, day(1)) == aed("60")
        assert ledger.balances.ledger_balance(receiver, day(1)) == aed("40")

    def test_converts_aed_to_bhd_at_the_provider_rate(self) -> None:
        ledger = new_ledger()
        sender, receiver = ledger.open_account(Currency.AED, OPENED_AT), ledger.open_account(Currency.BHD, OPENED_AT)
        ledger.transfer(sender, receiver, aed("100"), day(1))
        assert ledger.balances.ledger_balance(sender, day(1)) == -aed("100")
        assert ledger.balances.ledger_balance(receiver, day(1)) == bhd("10.238")

    def test_saves_the_exchange_rate_with_the_transaction(self) -> None:
        ledger = new_ledger()
        sender, receiver = ledger.open_account(Currency.AED, OPENED_AT), ledger.open_account(Currency.BHD, OPENED_AT)
        transaction_id = ledger.transfer(sender, receiver, aed("100"), day(1))
        transactions: list[Transaction] = [
            recorded.event.transaction
            for recorded in ledger.event_store.read()
            if isinstance(recorded.event, TransactionPosted)
        ]
        transfer = next(t for t in transactions if t.transaction_id == transaction_id)
        assert transfer.exchange_rate is not None


class TestReverse:
    def test_undoes_the_original_transaction(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        withdrawal_id = ledger.withdraw(account_id, aed("30"), day(1))
        ledger.reverse(withdrawal_id, day(2))
        assert ledger.balances.ledger_balance(account_id, day(2)) == aed("100")

    def test_rejects_reversing_the_same_transaction_twice(self) -> None:
        ledger = new_ledger()
        deposit_id = ledger.deposit(ledger.open_account(Currency.AED, OPENED_AT), aed("100"), day(1))
        ledger.reverse(deposit_id, day(1))
        with pytest.raises(InvalidTransactionError):
            ledger.reverse(deposit_id, day(1))

    def test_rejects_an_unknown_transaction(self) -> None:
        with pytest.raises(UnknownTransactionError):
            new_ledger().reverse(TransactionId(uuid4()), day(1))


class TestAuthorize:
    def test_approves_when_the_available_balance_stays_at_exactly_zero(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.authorize(account_id, aed("100"), day(1))
        assert ledger.balances.available_balance(account_id, day(1)) == aed("0")

    def test_declines_and_records_the_decline_when_the_available_balance_would_go_below_zero(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        with pytest.raises(AuthorizationDeclinedError):
            ledger.authorize(account_id, aed("100.01"), day(1))
        assert isinstance(ledger.event_store.read()[-1].event, AuthorizationDeclined)

    def test_rejects_a_zero_amount(self) -> None:
        ledger = new_ledger()
        with pytest.raises(InvalidAmountError):
            ledger.authorize(ledger.open_account(Currency.AED, OPENED_AT), aed("0"), day(1))

    def test_sets_the_hold_to_expire_six_days_after_it_is_placed(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.authorize(account_id, aed("10"), day(1))
        hold = ledger.event_store.read()[-1].event
        assert isinstance(hold, HoldPlaced) and hold.expiry_date == day(7)


def ledger_with_hold(amount: str = "40") -> tuple[Ledger, AccountId, HoldId]:
    """Return a ledger with an AED account holding 100.00 and a hold on part of it."""
    ledger = new_ledger()
    account_id = ledger.open_account(Currency.AED, OPENED_AT)
    ledger.deposit(account_id, aed("100"), day(1))
    return ledger, account_id, ledger.authorize(account_id, aed(amount), day(1))


class TestCapture:
    def test_moves_the_held_amount_out_and_closes_the_hold(self) -> None:
        ledger, account_id, hold_id = ledger_with_hold()
        ledger.capture(hold_id, aed("40"), day(2))
        assert ledger.balances.ledger_balance(account_id, day(2)) == aed("60")
        assert ledger.balances.active_holds(account_id) == {}

    def test_rejects_settling_for_an_amount_other_than_the_held_amount(self) -> None:
        ledger, _, hold_id = ledger_with_hold()
        with pytest.raises(SettlementAmountMismatchError):
            ledger.capture(hold_id, aed("35"), day(2))

    @pytest.mark.xfail(
        raises=SettlementAmountMismatchError,
        strict=True,
        reason="The design only allows full captures; see REJECTED.md",
    )
    def test_settles_a_hold_for_less_than_the_held_amount_and_frees_the_rest(self) -> None:
        ledger, account_id, hold_id = ledger_with_hold()
        ledger.capture(hold_id, aed("35"), day(2))
        assert ledger.balances.ledger_balance(account_id, day(2)) == aed("65")
        assert ledger.balances.available_balance(account_id, day(2)) == aed("65")

    def test_rejects_capturing_after_the_expiry_day(self) -> None:
        ledger, _, hold_id = ledger_with_hold()
        with pytest.raises(HoldNotActiveError):
            ledger.capture(hold_id, aed("40"), day(8))

    def test_rejects_capturing_the_same_hold_twice(self) -> None:
        ledger, _, hold_id = ledger_with_hold()
        ledger.capture(hold_id, aed("40"), day(2))
        with pytest.raises(HoldNotActiveError):
            ledger.capture(hold_id, aed("40"), day(2))


class TestRelease:
    def test_frees_the_reserved_money(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.release(ledger.authorize(account_id, aed("40"), day(1)))
        assert ledger.balances.available_balance(account_id, day(1)) == aed("100")

    def test_rejects_releasing_a_hold_that_was_already_released(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        hold_id = ledger.authorize(account_id, aed("40"), day(1))
        ledger.release(hold_id)
        with pytest.raises(HoldNotActiveError):
            ledger.release(hold_id)


class TestCloseDay:
    def test_charges_the_aed_overdraft_fee_when_the_closing_balance_is_negative(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.withdraw(account_id, aed("10"), day(1))
        ledger.close_day(account_id, day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == -aed("35")

    def test_charges_a_bhd_account_the_overdraft_fee_converted_from_aed(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.BHD, OPENED_AT)
        ledger.withdraw(account_id, bhd("1"), day(1))
        ledger.close_day(account_id, day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == -bhd("3.560")

    def test_charges_no_fee_when_the_closing_balance_is_zero(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.close_day(account_id, day(1))
        assert ledger.balances.ledger_balance(account_id, day(1)) == aed("0")

    def test_credits_the_sum_of_the_daily_interest_at_the_end_of_day_six(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("1234.56"), day(1))
        close_days(ledger, account_id, through_day=6)
        assert ledger.balances.ledger_balance(account_id, day(6)) == aed("1237.50")  # 6 x 0.49

    def test_leaves_the_interest_credit_out_of_the_day_six_closing_balance(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("1234.56"), day(1))
        close_days(ledger, account_id, through_day=6)
        day_closed = ledger.event_store.read()[-1].event
        assert isinstance(day_closed, DayClosed) and day_closed.closing_balance == aed("1234.56")

    def test_expires_a_hold_at_the_close_of_its_expiry_day(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        ledger.authorize(account_id, aed("40"), day(1))
        close_days(ledger, account_id, through_day=6)
        assert ledger.balances.active_holds(account_id) != {}
        ledger.close_day(account_id, day(7))
        assert ledger.balances.active_holds(account_id) == {}

    def test_charges_a_late_fee_dated_on_an_earlier_day_a_backdated_debit_turned_negative(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.deposit(account_id, aed("100"), day(1))
        close_days(ledger, account_id, through_day=2)
        ledger.withdraw(account_id, aed("150"), day(1))
        ledger.close_day(account_id, day(3))
        assert ledger.balances.ledger_balance(account_id, day(1)) == -aed("75")  # -50 and one fee for Day 1

    def test_charges_a_day_at_most_once_even_if_it_stays_negative(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        ledger.withdraw(account_id, aed("10"), day(1))
        close_days(ledger, account_id, through_day=3)
        assert ledger.balances.ledger_balance(account_id, day(1)) == -aed("35")
        assert ledger.balances.ledger_balance(account_id, day(3)) == -aed("85")  # three fees, one per day

    def test_counts_backdated_entries_in_the_interest_for_the_day_they_belong_to(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        close_days(ledger, account_id, through_day=5)
        ledger.deposit(account_id, aed("1000"), day(1))
        ledger.close_day(account_id, day(6))
        assert ledger.balances.ledger_balance(account_id, day(6)) == aed("1002.40")  # 6 x 0.40

    def test_rejects_closing_days_out_of_order(self) -> None:
        ledger = new_ledger()
        account_id = ledger.open_account(Currency.AED, OPENED_AT)
        with pytest.raises(DayCloseOutOfOrderError):
            ledger.close_day(account_id, day(2))
