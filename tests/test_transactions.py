"""Tests for tally/transactions.py: one class per method."""

from uuid import uuid4

import pytest

from tally.accounts import AccountId
from tally.errors import InvalidTransactionError
from tally.exchange_rates import ExchangeRate
from tally.money import Currency, Money
from tally.transactions import AccountPosting, Transaction, TransactionId, TransactionType
from tests.helpers import BHD_TO_AED_RATE, aed, bhd, day


class TestAccountPostingPostInit:
    def test_rejects_a_posting_of_zero(self) -> None:
        with pytest.raises(InvalidTransactionError):
            AccountPosting(AccountId(uuid4()), Money.zero(Currency.AED))


def posting(amount: Money) -> AccountPosting:
    return AccountPosting(AccountId(uuid4()), amount)


def transaction(*postings: AccountPosting, exchange_rate: ExchangeRate | None = None) -> Transaction:
    return Transaction(TransactionId(uuid4()), TransactionType.TRANSFER, day(1), postings, exchange_rate=exchange_rate)


class TestTransactionPostInit:
    def test_accepts_postings_that_add_up_to_zero(self) -> None:
        transaction(posting(aed("100")), posting(-aed("100")))

    def test_rejects_postings_that_do_not_add_up_to_zero(self) -> None:
        with pytest.raises(InvalidTransactionError):
            transaction(posting(aed("100")), posting(-aed("90")))

    def test_rejects_a_single_posting(self) -> None:
        with pytest.raises(InvalidTransactionError):
            transaction(posting(aed("100")))

    def test_rejects_mixed_currencies_without_an_exchange_rate(self) -> None:
        with pytest.raises(InvalidTransactionError):
            transaction(posting(-aed("100")), posting(aed("100")), posting(-bhd("10.238")), posting(bhd("10.238")))

    def test_accepts_mixed_currencies_that_match_the_exchange_rate(self) -> None:
        transaction(
            posting(-aed("100")),
            posting(aed("100")),
            posting(-bhd("10.238")),
            posting(bhd("10.238")),
            exchange_rate=BHD_TO_AED_RATE,
        )

    def test_rejects_mixed_currencies_that_do_not_match_the_exchange_rate(self) -> None:
        with pytest.raises(InvalidTransactionError):
            transaction(
                posting(-aed("100")),
                posting(aed("100")),
                posting(-bhd("10.300")),
                posting(bhd("10.300")),
                exchange_rate=BHD_TO_AED_RATE,
            )

    def test_rejects_a_reversal_that_does_not_name_the_transaction_it_reverses(self) -> None:
        with pytest.raises(InvalidTransactionError):
            Transaction(
                TransactionId(uuid4()),
                TransactionType.REVERSAL,
                day(1),
                (posting(aed("1")), posting(-aed("1"))),
            )


class TestPostingsForAccount:
    def test_returns_only_the_postings_of_the_given_account(self) -> None:
        customer, settlement = AccountId(uuid4()), AccountId(uuid4())
        customer_posting = AccountPosting(customer, aed("100"))
        transaction = Transaction(
            TransactionId(uuid4()),
            TransactionType.DEPOSIT,
            day(1),
            (customer_posting, AccountPosting(settlement, -aed("100"))),
        )
        assert transaction.postings_for_account(customer) == (customer_posting,)


def deposit() -> Transaction:
    postings = (AccountPosting(AccountId(uuid4()), aed("100")), AccountPosting(AccountId(uuid4()), -aed("100")))
    return Transaction(TransactionId(uuid4()), TransactionType.DEPOSIT, day(1), postings)


class TestCreateReversal:
    def test_flips_the_sign_of_every_posting(self) -> None:
        original = deposit()
        reversal = original.create_reversal(TransactionId(uuid4()), day(2))
        assert [p.amount for p in reversal.postings] == [-p.amount for p in original.postings]

    def test_links_the_reversal_to_the_original_transaction(self) -> None:
        original = deposit()
        reversal = original.create_reversal(TransactionId(uuid4()), day(2))
        assert reversal.transaction_type is TransactionType.REVERSAL
        assert reversal.reversed_transaction_id == original.transaction_id
