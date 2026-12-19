"""Account balances, worked out from the recorded history."""

from datetime import date

from tally.accounts import Account, AccountId
from tally.errors import UnknownAccountError
from tally.event_store import EventStore
from tally.events import AccountOpened, HoldCaptured, HoldExpired, HoldId, HoldPlaced, HoldReleased, TransactionPosted
from tally.money import Money


class Balances:
    """Answers balance questions by reading the event store.

    Nothing is stored here: every answer is recalculated from the history, so it can never drift from it.
    """

    def __init__(self, event_store: EventStore) -> None:
        """Read balances from the given event store."""
        self._event_store = event_store

    def account(self, account_id: AccountId) -> Account:
        """Return the account with the given ID, or raise UnknownAccountError."""
        for recorded_event in self._event_store.read():
            event = recorded_event.event
            if isinstance(event, AccountOpened) and event.account.account_id == account_id:
                return event.account
        raise UnknownAccountError(f"no account with ID {account_id}")

    def ledger_balance(self, account_id: AccountId, as_of_date: date) -> Money:
        """Return the sum of every posting to the account with a value date on or before `as_of_date`."""
        balance = Money.zero(self.account(account_id).currency)
        for recorded_event in self._event_store.read():
            event = recorded_event.event
            if isinstance(event, TransactionPosted) and event.transaction.value_date <= as_of_date:
                for posting in event.transaction.postings_for_account(account_id):
                    balance = balance + posting.amount
        return balance

    def active_holds(self, account_id: AccountId) -> dict[HoldId, Money]:
        """Return the account's holds that haven't been captured, released or expired, with their amounts."""
        holds: dict[HoldId, Money] = {}
        for recorded_event in self._event_store.read():
            event = recorded_event.event
            if isinstance(event, HoldPlaced) and event.account_id == account_id:
                holds[event.hold_id] = event.amount
            elif isinstance(event, (HoldCaptured, HoldReleased, HoldExpired)):
                holds.pop(event.hold_id, None)
        return holds

    def available_balance(self, account_id: AccountId, as_of_date: date) -> Money:
        """Return the ledger balance as of `as_of_date` minus the money reserved by active holds."""
        balance = self.ledger_balance(account_id, as_of_date)
        for held_amount in self.active_holds(account_id).values():
            balance = balance - held_amount
        return balance
