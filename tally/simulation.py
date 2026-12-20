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
    """Replays scenario events against a new ledger, strictly in list order, and prints a report for each day.

    When the next event belongs to a later day, the current day is closed for every account and its
    closing balances, fees, authorization states and errors are printed.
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
        """Replay the events strictly in list order, closing each day once the stream moves past it.

        An event whose day was already closed arrives late, so it's played on the current day.
        After the last event, the remaining days of the window are closed.
        """
        current_day = 1
        first_sequence_number_of_day = len(self.ledger.event_store) + 1
        errors: list[str] = []
        for event in self._events:
            while current_day < min(event.processing_day, self._days_in_window):
                self._close_and_report_day(current_day, first_sequence_number_of_day, errors)
                current_day += 1
                first_sequence_number_of_day = len(self.ledger.event_store) + 1
                errors = []
            try:
                self._play(event)
            except LedgerError as error:
                errors.append(f"{event.event_id}: {type(error).__name__}: {error}")
        while current_day <= self._days_in_window:
            self._close_and_report_day(current_day, first_sequence_number_of_day, errors)
            current_day += 1
            first_sequence_number_of_day = len(self.ledger.event_store) + 1
            errors = []

    def _play(self, event: ScenarioEvent) -> None:
        """Send one scenario event to the ledger. Ledger errors are left for `run` to report."""
        account_id = self._account_ids[event.account_name]
        value_date = self._first_day + timedelta(days=event.value_day - 1)

        if event.event_type in (ScenarioEventType.CREDIT, ScenarioEventType.DEBIT):
            assert event.amount is not None
            move_money = self.ledger.deposit if event.event_type is ScenarioEventType.CREDIT else self.ledger.withdraw
            # Split into equal instalments; any leftover fils go on the last ones.
            base_minor_units, leftover = divmod(event.amount.minor_units, event.instalments)
            instalments = [
                Money(base_minor_units + (1 if index >= event.instalments - leftover else 0), event.amount.currency)
                for index in range(event.instalments)
            ]
            self._transaction_ids_by_event[event.event_id] = [
                move_money(account_id, instalment, value_date) for instalment in instalments
            ]

        elif event.event_type is ScenarioEventType.AUTHORIZATION:
            assert event.amount is not None and event.reference is not None
            try:
                hold_id = self.ledger.authorize(account_id, event.amount, value_date)
            except AuthorizationDeclinedError:
                self._declined_authorizations.append(event.reference)
                raise
            self._hold_ids_by_authorization[event.reference] = hold_id

        elif event.event_type is ScenarioEventType.SETTLEMENT:
            assert event.amount is not None and event.reference is not None
            if event.reference not in self._hold_ids_by_authorization:
                raise HoldNotActiveError(f"{event.reference} has no preceding authorization")
            hold_id = self._hold_ids_by_authorization[event.reference]
            self._transaction_ids_by_event[event.event_id] = [self.ledger.capture(hold_id, event.amount, value_date)]

        elif event.event_type is ScenarioEventType.REVERSAL:
            assert event.reference is not None
            if event.reference not in self._transaction_ids_by_event:
                raise UnknownTransactionError(f"{event.reference} was never posted, so there is nothing to reverse")
            self._transaction_ids_by_event[event.event_id] = [
                self.ledger.reverse(transaction_id, value_date)
                for transaction_id in self._transaction_ids_by_event[event.reference]
            ]

    def _close_and_report_day(self, day_number: int, first_sequence_number_of_day: int, errors: list[str]) -> None:
        """Close the day for every account, then print its closing balances, fees, interest, authorizations and errors.

        Fees and interest are the ones recorded today, from `first_sequence_number_of_day` on. A fee
        can be for an earlier day when a backdated entry turned that day negative.
        Everything is gathered in one pass over the recorded events.
        """
        day_date = self._first_day + timedelta(days=day_number - 1)
        for account_id in self._account_ids.values():
            self.ledger.close_day(account_id, day_date)

        account_names = {account_id: account_name for account_name, account_id in self._account_ids.items()}
        closing_balances: list[str] = []
        fees: list[str] = []
        interest_credited: list[str] = []
        hold_amounts: dict[HoldId, Money] = {}
        hold_states: dict[HoldId, str] = {}

        for recorded_event in self.ledger.event_store.read():
            event = recorded_event.event
            if isinstance(event, DayClosed) and event.closed_date == day_date and event.account_id in account_names:
                closing_balances.append(f"{account_names[event.account_id]}: {event.closing_balance}")
            elif isinstance(event, TransactionPosted) and (
                recorded_event.sequence_number >= first_sequence_number_of_day
            ):
                transaction_type = event.transaction.transaction_type
                lines = {TransactionType.OVERDRAFT_FEE: fees, TransactionType.INTEREST: interest_credited}
                value_day_number = (event.transaction.value_date - self._first_day).days + 1
                for posting in event.transaction.postings:
                    if transaction_type in lines and posting.account_id in account_names:
                        account_name = account_names[posting.account_id]
                        lines[transaction_type].append(f"{account_name}: {posting.amount} (for Day {value_day_number})")
            elif isinstance(event, HoldPlaced):
                hold_amounts[event.hold_id] = event.amount
                hold_states[event.hold_id] = "active"
            elif isinstance(event, (HoldCaptured, HoldReleased, HoldExpired)):
                hold_states[event.hold_id] = {HoldCaptured: "captured", HoldReleased: "released"}.get(
                    type(event), "expired"
                )

        authorization_states = [f"{name}: declined" for name in self._declined_authorizations] + [
            f"{name}: {hold_states[hold_id]} ({hold_amounts[hold_id]})"
            for name, hold_id in self._hold_ids_by_authorization.items()
        ]
        sections = [("Closing ledger balance:", closing_balances), ("Fee assessments:", fees)]
        if interest_credited:
            sections.append(("Interest credited:", interest_credited))
        sections += [("Authorization states:", authorization_states), ("Errors:", errors)]

        print(f"\n=== Day {day_number} ({day_date}) ===")
        for heading, lines in sections:
            print(heading if lines else f"{heading} none")
            for line in lines:
                print(f"  {line}")

if __name__ == "__main__":
    LedgerSimulation(SCENARIO_EVENTS, SCENARIO_ACCOUNTS, first_day=date(2026, 1, 1)).run()
