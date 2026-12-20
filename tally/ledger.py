"""The ledger: the operations used to open accounts, move money, reserve money and close days."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from tally.accounts import Account, AccountId, AccountType
from tally.balances import Balances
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
from tally.event_store import EventStore
from tally.events import (
    AccountOpened,
    AuthorizationDeclined,
    DayClosed,
    HoldCaptured,
    HoldExpired,
    HoldId,
    HoldPlaced,
    HoldReleased,
    InterestAccrued,
    TransactionPosted,
)
from tally.exchange_rates import ExchangeRate, ExchangeRateProvider
from tally.money import Currency, Money
from tally.transactions import AccountPosting, Transaction, TransactionId, TransactionType

HOLD_DURATION_DAYS = 6
"""A hold expires at the close of the day this many days after it was placed."""

OVERDRAFT_FEE = Money.from_amount("25.00", Currency.AED)
"""Charged at the close of each day an account's balance is negative. Converted for BHD accounts."""

DAILY_INTEREST_RATE = Decimal("0.0004")
"""0.04% per day, earned on a positive closing balance."""

INTEREST_CREDIT_DAY = 6
"""The day of the account's life at whose close the noted interest is credited."""

SYSTEM_ACCOUNT_TYPES = (
    AccountType.SETTLEMENT,
    AccountType.FEE_INCOME,
    AccountType.INTEREST_EXPENSE,
    AccountType.CURRENCY_EXCHANGE,
)
"""The ledger's own accounts, opened once for each currency."""


class Ledger:
    """Turns each operation into events and records them in the event store.

    On creation it opens its own system accounts for every currency, e.g. the
    settlement account that money enters and leaves the ledger through.
    """

    def __init__(self, exchange_rate_provider: ExchangeRateProvider) -> None:
        """Create an empty ledger that gets exchange rates from the given provider."""
        self.event_store = EventStore()
        self.balances = Balances(self.event_store)
        self._exchange_rate_provider = exchange_rate_provider
        self._system_accounts: dict[tuple[AccountType, Currency], AccountId] = {}
        for currency in Currency:
            for account_type in SYSTEM_ACCOUNT_TYPES:
                self._system_accounts[(account_type, currency)] = self._open(account_type, currency, datetime.now(UTC))

    # -- accounts ----------------------------------------------------------

    def open_account(self, currency: Currency, opened_at: datetime | None = None) -> AccountId:
        """Open a customer account and return its ID. It opens now unless `opened_at` is given."""
        return self._open(AccountType.CUSTOMER, currency, opened_at or datetime.now(UTC))

    def system_account(self, account_type: AccountType, currency: Currency) -> AccountId:
        """Return the ID of one of the ledger's own accounts, e.g. the AED settlement account."""
        return self._system_accounts[(account_type, currency)]

    # -- moving money --------------------------------------------------------

    def deposit(self, account_id: AccountId, amount: Money, value_date: date) -> TransactionId:
        """Add money to a customer account from outside the ledger."""
        self._require_valid_amount(account_id, amount)
        settlement_account_id = self.system_account(AccountType.SETTLEMENT, amount.currency)
        return self._record_transaction(
            TransactionType.DEPOSIT,
            value_date,
            (AccountPosting(account_id, amount), AccountPosting(settlement_account_id, -amount)),
        )

    def withdraw(self, account_id: AccountId, amount: Money, value_date: date) -> TransactionId:
        """Take money out of a customer account. The balance may go negative; there is no overdraft limit."""
        self._require_valid_amount(account_id, amount)
        settlement_account_id = self.system_account(AccountType.SETTLEMENT, amount.currency)
        return self._record_transaction(
            TransactionType.WITHDRAWAL,
            value_date,
            (AccountPosting(account_id, -amount), AccountPosting(settlement_account_id, amount)),
        )

    def transfer(
        self, from_account_id: AccountId, to_account_id: AccountId, amount: Money, value_date: date
    ) -> TransactionId:
        """Move money between two customer accounts.

        `amount` is in the sending account's currency. If the receiving account uses the
        other currency, the amount is converted at the provider's current rate.
        """
        self._require_valid_amount(from_account_id, amount)
        receiving_account: Account = self._customer_account(to_account_id)
        if receiving_account.currency is amount.currency:
            postings = (AccountPosting(from_account_id, -amount), AccountPosting(to_account_id, amount))
            return self._record_transaction(TransactionType.TRANSFER, value_date, postings)

        # if the amount's currency is different from the receiver account, we need to convert first
        exchange_rate = self._exchange_rate_provider.get_rate(
            amount.currency, receiving_account.currency, datetime.now(UTC)
        )
        converted_amount = exchange_rate.convert(amount)
        sending_exchange_account_id = self.system_account(AccountType.CURRENCY_EXCHANGE, amount.currency)
        receiving_exchange_account_id = self.system_account(AccountType.CURRENCY_EXCHANGE, converted_amount.currency)
        postings = (
            AccountPosting(from_account_id, -amount),
            AccountPosting(sending_exchange_account_id, amount),
            AccountPosting(receiving_exchange_account_id, -converted_amount),
            AccountPosting(to_account_id, converted_amount),
        )
        return self._record_transaction(TransactionType.TRANSFER, value_date, postings, exchange_rate)

    def reverse(self, transaction_id: TransactionId, value_date: date) -> TransactionId:
        """Undo a transaction by posting its opposite. A transaction can only be reversed once."""
        original = self._find_transaction(transaction_id)
        if self._is_reversed(transaction_id):
            raise InvalidTransactionError(f"transaction {transaction_id} was already reversed")
        reversal = original.create_reversal(TransactionId(uuid4()), value_date)
        self._record_event(reversal)
        return reversal.transaction_id

    # -- reserving money -----------------------------------------------------

    def authorize(self, account_id: AccountId, amount: Money, on_date: date) -> HoldId:
        """Reserve money on a customer account and return the hold's ID.

        It's declined, recorded as declined and raises AuthorizationDeclinedError if the
        available balance would fall below zero.
        """
        self._require_valid_amount(account_id, amount)
        available_balance = self.balances.available_balance(account_id, on_date)
        if (available_balance - amount).is_negative():
            self.event_store.append(AuthorizationDeclined(account_id, amount, available_balance, on_date))
            raise AuthorizationDeclinedError(f"{amount} requested but only {available_balance} is available")

        hold_id = HoldId(uuid4())
        expiry_date = on_date + timedelta(days=HOLD_DURATION_DAYS)
        self.event_store.append(HoldPlaced(hold_id, account_id, amount, on_date, expiry_date))
        return hold_id

    def capture(self, hold_id: HoldId, settled_amount: Money, value_date: date) -> TransactionId:
        """Settle a hold in full: move its money out of the account. It can be captured up to its expiry day.

        `settled_amount` must equal the held amount; settling for a different amount is refused.
        """
        hold = self._active_hold(hold_id)
        if settled_amount != hold.amount:
            raise SettlementAmountMismatchError(f"hold is for {hold.amount}, but settlement is for {settled_amount}")
        if value_date > hold.expiry_date:
            raise HoldNotActiveError(f"hold {hold_id} expires on {hold.expiry_date}")
        settlement_account_id = self.system_account(AccountType.SETTLEMENT, hold.amount.currency)
        transaction_id = self._record_transaction(
            TransactionType.HOLD_CAPTURE,
            value_date,
            (AccountPosting(hold.account_id, -hold.amount), AccountPosting(settlement_account_id, hold.amount)),
        )
        self.event_store.append(HoldCaptured(hold_id, transaction_id))
        return transaction_id

    def release(self, hold_id: HoldId) -> None:
        """Cancel a hold before it expires, freeing the reserved money."""
        self._active_hold(hold_id)
        self.event_store.append(HoldReleased(hold_id))

    # -- closing the day -----------------------------------------------------

    def close_day(self, account_id: AccountId, closed_date: date) -> None:
        """Close one day for a customer account. Days are closed one by one, starting with the opening day.

        In order: expire holds whose expiry day it is, charge any overdraft fee still owed for this day
        or an earlier one (a backdated entry can turn an earlier day negative), work out the closing
        balance, and at the end of Day 6 note each day's interest and credit their sum. Then record
        the day as closed.
        """
        account = self._customer_account(account_id)
        self._require_next_day_to_close(account, closed_date)
        self._expire_holds(account_id, closed_date)
        self._charge_owed_overdraft_fees(account, closed_date)
        closing_balance = self.balances.ledger_balance(account_id, closed_date)
        if account.day_number_on(closed_date) == INTEREST_CREDIT_DAY:
            self._accrue_and_credit_interest(account, closed_date)
        self.event_store.append(DayClosed(account_id, closed_date, closing_balance))

    def _charge_owed_overdraft_fees(self, account: Account, closed_date: date) -> None:
        """Charge one overdraft fee for each day so far that closes negative and hasn't been charged yet.

        Days are checked from the opening day forward, so a fee dated on one day counts toward the next.
        """
        charged_dates = self._overdraft_fee_dates(account.account_id)
        checked_date = account.opened_at.date()
        while checked_date <= closed_date:
            balance = self.balances.ledger_balance(account.account_id, checked_date)
            if checked_date not in charged_dates and balance.is_negative():
                self._charge_overdraft_fee(account, checked_date)
            checked_date += timedelta(days=1)

    def _overdraft_fee_dates(self, account_id: AccountId) -> set[date]:
        """Return the days the account has already been charged an overdraft fee for."""
        return {
            recorded_event.event.transaction.value_date
            for recorded_event in self.event_store.read()
            if isinstance(recorded_event.event, TransactionPosted)
            and recorded_event.event.transaction.transaction_type is TransactionType.OVERDRAFT_FEE
            and recorded_event.event.transaction.postings_for_account(account_id)
        }

    def _require_next_day_to_close(self, account: Account, closed_date: date) -> None:
        """Check that the date is the day after the last closed day, or the opening day if none was closed."""
        last_closed_date = self._last_closed_date(account.account_id)
        next_date = account.opened_at.date() if last_closed_date is None else last_closed_date + timedelta(days=1)
        if closed_date != next_date:
            raise DayCloseOutOfOrderError(f"the next day to close is {next_date}, not {closed_date}")

    def _expire_holds(self, account_id: AccountId, closed_date: date) -> None:
        """Expire the account's active holds whose expiry day is the day being closed."""
        active_holds = self.balances.active_holds(account_id)
        for recorded_event in self.event_store.read():
            event = recorded_event.event
            if isinstance(event, HoldPlaced) and event.hold_id in active_holds and event.expiry_date <= closed_date:
                self.event_store.append(HoldExpired(event.hold_id, closed_date))

    def _charge_overdraft_fee(self, account: Account, fee_date: date) -> None:
        """Charge the overdraft fee dated `fee_date`, converted at the current rate if the account isn't in AED."""
        fee = OVERDRAFT_FEE
        exchange_rate = None
        if account.currency is not OVERDRAFT_FEE.currency:
            exchange_rate = self._exchange_rate_provider.get_rate(
                OVERDRAFT_FEE.currency, account.currency, datetime.now(UTC)
            )
            fee = exchange_rate.convert(OVERDRAFT_FEE)
        fee_income_account_id = self.system_account(AccountType.FEE_INCOME, account.currency)
        self._record_transaction(
            TransactionType.OVERDRAFT_FEE,
            fee_date,
            (AccountPosting(account.account_id, -fee), AccountPosting(fee_income_account_id, fee)),
            exchange_rate,
        )

    def _accrue_and_credit_interest(self, account: Account, closed_date: date) -> None:
        """Note each day's rounded interest on its positive closing balance, then credit their exact sum.

        Balances are read now, at the end of Day 6, so backdated entries are counted on the day they belong to.
        """
        total_interest = Money.zero(account.currency)
        accrual_date = account.opened_at.date()
        while accrual_date <= closed_date:
            closing_balance = self.balances.ledger_balance(account.account_id, accrual_date)
            if closing_balance.is_positive():
                interest_amount = closing_balance.multiplied_by(DAILY_INTEREST_RATE)
                self.event_store.append(
                    InterestAccrued(account.account_id, accrual_date, closing_balance, interest_amount)
                )
                total_interest = total_interest + interest_amount
            accrual_date += timedelta(days=1)
        if not total_interest.is_positive():
            return
        interest_expense_account_id = self.system_account(AccountType.INTEREST_EXPENSE, account.currency)
        postings = (
            AccountPosting(account.account_id, total_interest),
            AccountPosting(interest_expense_account_id, -total_interest),
        )
        self._record_transaction(TransactionType.INTEREST, closed_date, postings)

    # -- helpers -------------------------------------------------------------

    def _open(self, account_type: AccountType, currency: Currency, opened_at: datetime) -> AccountId:
        """Record a new account and return its ID."""
        account_id = AccountId(uuid4())
        self.event_store.append(AccountOpened(Account(account_id, account_type, currency, opened_at)))
        return account_id

    def _record_transaction(
        self,
        transaction_type: TransactionType,
        value_date: date,
        postings: tuple[AccountPosting, ...],
        exchange_rate: ExchangeRate | None = None,
    ) -> TransactionId:
        """Build a new transaction, record it and return its ID."""
        transaction = Transaction(TransactionId(uuid4()), transaction_type, value_date, postings, None, exchange_rate)
        self._record_event(transaction)
        return transaction.transaction_id

    def _record_event(self, transaction: Transaction) -> None:
        """Record a transaction. Its value date may fall on a day that was already closed (backdating)."""
        self.event_store.append(event=TransactionPosted(transaction))

    def _customer_account(self, account_id: AccountId) -> Account:
        """Return a customer account, or raise UnknownAccountError if the ID isn't one."""
        account = self.balances.account(account_id)
        if account.account_type is not AccountType.CUSTOMER:
            raise UnknownAccountError(f"{account_id} isn't a customer account")
        return account

    def _require_valid_amount(self, account_id: AccountId, amount: Money) -> None:
        """Check that the amount is above zero and in the customer account's currency."""
        account = self._customer_account(account_id)
        if not amount.is_positive():
            raise InvalidAmountError(f"amount must be above zero, got {amount}")
        if amount.currency is not account.currency:
            raise CurrencyMismatchError(f"account {account_id} uses {account.currency}, not {amount.currency}")

    def _last_closed_date(self, account_id: AccountId) -> date | None:
        """Return the most recent day closed for the account, or None if no day was closed yet."""
        closed_dates = [
            recorded_event.event.closed_date
            for recorded_event in self.event_store.read()
            if isinstance(recorded_event.event, DayClosed) and recorded_event.event.account_id == account_id
        ]
        return max(closed_dates, default=None)

    def _find_transaction(self, transaction_id: TransactionId) -> Transaction:
        """Return a posted transaction, or raise UnknownTransactionError."""
        for recorded_event in self.event_store.read():
            event = recorded_event.event
            if isinstance(event, TransactionPosted) and event.transaction.transaction_id == transaction_id:
                return event.transaction
        raise UnknownTransactionError(f"no transaction with ID {transaction_id}")

    def _is_reversed(self, transaction_id: TransactionId) -> bool:
        """Return True if a reversal of the transaction was already posted."""
        return any(
            isinstance(recorded_event.event, TransactionPosted)
            and recorded_event.event.transaction.reversed_transaction_id == transaction_id
            for recorded_event in self.event_store.read()
        )

    def _active_hold(self, hold_id: HoldId) -> HoldPlaced:
        """Return the details of a hold that is still active, or raise HoldNotActiveError."""
        for recorded_event in self.event_store.read():
            event = recorded_event.event
            if isinstance(event, HoldPlaced) and event.hold_id == hold_id:
                if hold_id in self.balances.active_holds(event.account_id):
                    return event
                break
        raise HoldNotActiveError(f"hold {hold_id} isn't active")
