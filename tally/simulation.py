"""Plays a scripted scenario against the ledger, one day at a time, and prints what happened each day.

Run it with: python3 -m tally.simulation
"""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum, auto
from typing import NamedTuple

from tally.accounts import AccountId
from tally.errors import AuthorizationDeclinedError, HoldNotActiveError, LedgerError, UnknownTransactionError
from tally.events import DayClosed, HoldCaptured, HoldExpired, HoldId, HoldPlaced, HoldReleased, TransactionPosted
from tally.exchange_rates import ExchangeRate
from tally.ledger import Ledger
from tally.money import Currency, Money
from tally.transactions import TransactionId, TransactionType


class ScenarioEventType(StrEnum):
    """What a scenario event asks the ledger to do."""

    CREDIT = auto()
    """Add money to the account."""

    DEBIT = auto()
    """Take money out of the account."""

    AUTHORIZATION = auto()
    """Reserve money with a hold."""

    SETTLEMENT = auto()
    """Settle an earlier authorization's hold."""

    REVERSAL = auto()
    """Undo an earlier event's transactions."""


class ScenarioEvent(NamedTuple):
    """One scripted event, recorded as a tuple.

    `processing_day` is the day the ledger receives the event; `value_day` is the day its money counts from.
    `reference` names the authorization it belongs to (e.g. "Auth-A") or, for a reversal, the event it undoes.
    `instalments` splits the amount into that many equal transactions.
    """

    event_id: str
    processing_day: int
    event_type: ScenarioEventType
    account_name: str
    amount: Money | None
    value_day: int
    reference: str | None = None
    instalments: int = 1


def aed(amount: str) -> Money:
    """Return an exact AED amount, e.g. aed("1200.00")."""
    return Money.from_amount(amount, Currency.AED)


def bhd(amount: str) -> Money:
    """Return an exact BHD amount, e.g. bhd("10.000")."""
    return Money.from_amount(amount, Currency.BHD)


SCENARIO_ACCOUNTS: dict[str, Currency] = {"ACC-001": Currency.AED, "ACC-002": Currency.BHD}
"""The accounts the scenario uses, opened at the start of Day 1."""

SCENARIO_EVENTS: tuple[ScenarioEvent, ...] = (
    ScenarioEvent("E1", 1, ScenarioEventType.CREDIT, "ACC-001", aed("1200.00"), 1),
    ScenarioEvent("E2", 1, ScenarioEventType.DEBIT, "ACC-001", aed("950.00"), 1),
    ScenarioEvent("E3", 2, ScenarioEventType.AUTHORIZATION, "ACC-001", aed("200.00"), 2, reference="Auth-A"),
    ScenarioEvent("E4", 3, ScenarioEventType.CREDIT, "ACC-001", aed("400.00"), 3),
    ScenarioEvent("E5", 4, ScenarioEventType.SETTLEMENT, "ACC-001", aed("185.00"), 4, reference="Auth-A"),
    ScenarioEvent("E6", 4, ScenarioEventType.SETTLEMENT, "ACC-001", aed("180.00"), 4, reference="Auth-Z"),
    ScenarioEvent("E7", 5, ScenarioEventType.DEBIT, "ACC-001", aed("620.00"), 2),
    ScenarioEvent("E8", 5, ScenarioEventType.AUTHORIZATION, "ACC-001", aed("90.00"), 5, reference="Auth-B"),
    ScenarioEvent("E9", 6, ScenarioEventType.REVERSAL, "ACC-001", None, 2, reference="E7"),
    ScenarioEvent("E10", 5, ScenarioEventType.CREDIT, "ACC-002", bhd("10.000"), 5, instalments=3),
)
"""The scripted events. Each day's events are played in the order they appear here."""


class FixedExchangeRateProvider:
    """Stands in for a real rate provider by always returning 1 BHD = 9.7673 AED."""

    def get_rate(self, from_currency: Currency, to_currency: Currency, at: datetime) -> ExchangeRate:
        """Return the fixed rate, whichever direction is asked for."""
        return ExchangeRate(Currency.BHD, Currency.AED, Decimal("9.7673"), "fixed simulation rate", at)


class LedgerSimulation:
    """Plays scenario events against a new ledger and prints a report at the end of each day.

    Each day, the events processed that day are played in order, every account's day is closed,
    and then the day's closing balances, fees, authorization states and errors are printed.
    """

    def __init__(
        self,
        events: tuple[ScenarioEvent, ...],
        accounts: dict[str, Currency],
        first_day: date,
        days_in_window: int = 6,
    ) -> None:
        """Prepare a new ledger and open the scenario's accounts at the start of `first_day`."""
        self._events = events
        self._first_day = first_day
        self._days_in_window = days_in_window
        self.ledger = Ledger(FixedExchangeRateProvider())
        opened_at = datetime.combine(first_day, time(0), UTC)
        self._account_ids: dict[str, AccountId] = {
            account_name: self.ledger.open_account(currency, opened_at) for account_name, currency in accounts.items()
        }
        self._transaction_ids_by_event: dict[str, list[TransactionId]] = {}
        self._hold_ids_by_authorization: dict[str, HoldId] = {}
        self._declined_authorizations: list[str] = []

    def run(self) -> None:
        """Play every day of the window and print each day's report."""
        for day_number in range(1, self._days_in_window + 1):
            errors: list[str] = []
            for event in self._events:
                if event.processing_day != day_number:
                    continue
                try:
                    self._play(event)
                except LedgerError as error:
                    errors.append(f"{event.event_id}: {type(error).__name__}: {error}")
            for account_id in self._account_ids.values():
                self.ledger.close_day(account_id, self._date_of(day_number))
            self._print_day_report(day_number, errors)

    # -- playing events ------------------------------------------------------

    def _play(self, event: ScenarioEvent) -> None:
        """Send one scenario event to the ledger. Ledger errors are left for the caller to report."""
        account_id = self._account_ids[event.account_name]
        value_date = self._date_of(event.value_day)

        if event.event_type is ScenarioEventType.CREDIT:
            self._transaction_ids_by_event[event.event_id] = [
                self.ledger.deposit(account_id, instalment, value_date) for instalment in self._instalments_of(event)
            ]
        elif event.event_type is ScenarioEventType.DEBIT:
            self._transaction_ids_by_event[event.event_id] = [
                self.ledger.withdraw(account_id, instalment, value_date) for instalment in self._instalments_of(event)
            ]
        elif event.event_type is ScenarioEventType.AUTHORIZATION:
            assert event.amount is not None and event.reference is not None
            try:
                self._hold_ids_by_authorization[event.reference] = self.ledger.authorize(
                    account_id, event.amount, value_date
                )
            except AuthorizationDeclinedError:
                self._declined_authorizations.append(event.reference)
                raise
        elif event.event_type is ScenarioEventType.SETTLEMENT:
            assert event.amount is not None and event.reference is not None
            hold_id = self._hold_ids_by_authorization.get(event.reference)
            if hold_id is None:
                raise HoldNotActiveError(f"{event.reference} has no preceding authorization")
            self._transaction_ids_by_event[event.event_id] = [self.ledger.capture(hold_id, event.amount, value_date)]
        elif event.event_type is ScenarioEventType.REVERSAL:
            assert event.reference is not None
            original_transaction_ids = self._transaction_ids_by_event.get(event.reference)
            if not original_transaction_ids:
                raise UnknownTransactionError(f"{event.reference} was never posted, so there is nothing to reverse")
            self._transaction_ids_by_event[event.event_id] = [
                self.ledger.reverse(transaction_id, value_date) for transaction_id in original_transaction_ids
            ]

    def _instalments_of(self, event: ScenarioEvent) -> list[Money]:
        """Split the event's amount into equal instalments; any leftover fils go on the last ones."""
        assert event.amount is not None
        base_minor_units, leftover = divmod(event.amount.minor_units, event.instalments)
        return [
            Money(base_minor_units + (1 if index >= event.instalments - leftover else 0), event.amount.currency)
            for index in range(event.instalments)
        ]

    def _date_of(self, day_number: int) -> date:
        """Return the calendar date of a day in the window. Day 1 is the first day."""
        return self._first_day + timedelta(days=day_number - 1)

    # -- reporting -----------------------------------------------------------

    def _print_day_report(self, day_number: int, errors: list[str]) -> None:
        """Print the day's closing balances, fees, interest credited, authorization states and errors."""
        day_date = self._date_of(day_number)
        print(f"\n=== Day {day_number} ({day_date}) ===")

        print("Closing ledger balance:")
        for account_name, account_id in self._account_ids.items():
            print(f"  {account_name}: {self._closing_balance(account_id, day_date)}")

        self._print_list("Fee assessments:", self._customer_postings(TransactionType.OVERDRAFT_FEE, day_date))
        interest_credited = self._customer_postings(TransactionType.INTEREST, day_date)
        if interest_credited:
            self._print_list("Interest credited:", interest_credited)
        self._print_list("Authorization states:", self._authorization_states())
        self._print_list("Errors:", errors)

    @staticmethod
    def _print_list(heading: str, lines: list[str]) -> None:
        """Print a heading followed by its lines, or 'none' if there are no lines."""
        print(heading if lines else f"{heading} none")
        for line in lines:
            print(f"  {line}")

    def _closing_balance(self, account_id: AccountId, day_date: date) -> Money:
        """Return the closing balance recorded when the account's day was closed."""
        for recorded_event in self.ledger.event_store.read():
            event = recorded_event.event
            if isinstance(event, DayClosed) and event.account_id == account_id and event.closed_date == day_date:
                return event.closing_balance
        raise LookupError(f"day {day_date} wasn't closed for {account_id}")

    def _customer_postings(self, transaction_type: TransactionType, day_date: date) -> list[str]:
        """Describe the scenario accounts' postings of one transaction type dated on the given day."""
        account_names = {account_id: account_name for account_name, account_id in self._account_ids.items()}
        lines = []
        for recorded_event in self.ledger.event_store.read():
            event = recorded_event.event
            if not isinstance(event, TransactionPosted):
                continue
            transaction = event.transaction
            if transaction.transaction_type is not transaction_type or transaction.value_date != day_date:
                continue
            for posting in transaction.postings:
                if posting.account_id in account_names:
                    lines.append(f"{account_names[posting.account_id]}: {posting.amount}")
        return lines

    def _authorization_states(self) -> list[str]:
        """Describe each authorization seen so far: declined, active, captured, released or expired."""
        lines = [f"{authorization}: declined" for authorization in self._declined_authorizations]
        for authorization, hold_id in self._hold_ids_by_authorization.items():
            held_amount, state = self._hold_state(hold_id)
            lines.append(f"{authorization}: {state} ({held_amount})")
        return lines

    def _hold_state(self, hold_id: HoldId) -> tuple[Money, str]:
        """Return a hold's amount and its current state, read from the recorded events."""
        held_amount: Money | None = None
        state = "active"
        for recorded_event in self.ledger.event_store.read():
            event = recorded_event.event
            if isinstance(event, HoldPlaced) and event.hold_id == hold_id:
                held_amount = event.amount
            elif isinstance(event, HoldCaptured) and event.hold_id == hold_id:
                state = "captured"
            elif isinstance(event, HoldReleased) and event.hold_id == hold_id:
                state = "released"
            elif isinstance(event, HoldExpired) and event.hold_id == hold_id:
                state = "expired"
        assert held_amount is not None
        return held_amount, state


if __name__ == "__main__":
    LedgerSimulation(SCENARIO_EVENTS, SCENARIO_ACCOUNTS, first_day=date(2026, 1, 1)).run()
