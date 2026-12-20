"""Tests for tally/event_store.py: one class per method."""

from uuid import uuid4

import pytest

from tally.errors import IdempotencyKeyConflictError
from tally.event_store import EventStore
from tally.events import HoldId, HoldReleased


def some_event() -> HoldReleased:
    return HoldReleased(HoldId(uuid4()))


class TestAppend:
    def test_numbers_events_starting_from_one(self) -> None:
        store = EventStore()
        assert [store.append(some_event()).sequence_number for _ in range(3)] == [1, 2, 3]

    def test_records_the_system_time_with_a_timezone(self) -> None:
        assert EventStore().append(some_event()).recorded_at.tzinfo is not None

    def test_returns_the_original_record_when_the_same_event_is_sent_again_with_its_idempotency_key(self) -> None:
        store, event = EventStore(), some_event()
        first = store.append(event, idempotency_key="key-1")
        assert store.append(event, idempotency_key="key-1") is first
        assert len(store) == 1

    def test_raises_conflict_when_an_idempotency_key_is_reused_for_a_different_event(self) -> None:
        store = EventStore()
        store.append(some_event(), idempotency_key="key-1")
        with pytest.raises(IdempotencyKeyConflictError):
            store.append(some_event(), idempotency_key="key-1")


def store_with_events(count: int) -> EventStore:
    store = EventStore()
    for _ in range(count):
        store.append(HoldReleased(HoldId(uuid4())))
    return store


class TestRead:
    def test_returns_every_event_in_order_by_default(self) -> None:
        assert [e.sequence_number for e in store_with_events(3).read()] == [1, 2, 3]

    def test_starts_at_the_given_sequence_number_and_stops_at_the_limit(self) -> None:
        assert [e.sequence_number for e in store_with_events(5).read(2, limit=2)] == [2, 3]

    def test_rejects_a_limit_below_one(self) -> None:
        with pytest.raises(ValueError):
            store_with_events(1).read(limit=0)

    def test_rejects_a_starting_sequence_number_below_one(self) -> None:
        with pytest.raises(ValueError):
            store_with_events(1).read(0)

    def test_changing_the_returned_list_does_not_change_the_history(self) -> None:
        store = store_with_events(2)
        store.read().clear()
        assert len(store) == 2
