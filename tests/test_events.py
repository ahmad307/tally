"""Tests for tally/events.py: one class per method."""

from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from tally.events import HoldId, HoldReleased
from tally.event_store import EventStore


class TestSetAttr:
    def test_an_event_cannot_be_changed_after_it_is_created(self) -> None:
        event = HoldReleased(HoldId(uuid4()))
        with pytest.raises(FrozenInstanceError):
            event.hold_id = HoldId(uuid4())  # type: ignore[misc]

    def test_a_recorded_event_cannot_be_changed_after_it_is_stored(self) -> None:
        recorded_event = EventStore().append(HoldReleased(HoldId(uuid4())))
        with pytest.raises(FrozenInstanceError):
            recorded_event.sequence_number = 99  # type: ignore[misc]
