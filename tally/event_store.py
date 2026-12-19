"""The ledger's history: an append-only list of recorded events."""

from datetime import UTC, datetime

from tally.errors import IdempotencyKeyConflictError
from tally.events import Event, RecordedEvent


class EventStore:
    """Keeps every event in the order it happened.

    Events can only be added and read; nothing is ever changed or deleted.
    """

    def __init__(self) -> None:
        """Start with an empty history."""
        self._recorded_events: list[RecordedEvent] = []
        self._events_by_idempotency_key: dict[str, RecordedEvent] = {}

    def append(self, event: Event, idempotency_key: str | None = None) -> RecordedEvent:
        """Add an event to the end of the history and return it as recorded.

        If the idempotency key was already used for the same event, nothing new is
        recorded and the original record is returned. If it was used for a different
        event, IdempotencyKeyConflictError is raised.
        """
        if idempotency_key is not None and idempotency_key in self._events_by_idempotency_key:
            original = self._events_by_idempotency_key[idempotency_key]
            if original.event != event:
                raise IdempotencyKeyConflictError(f"idempotency key {idempotency_key!r} was used for a different event")
            return original

        recorded_event = RecordedEvent(
            sequence_number=len(self._recorded_events) + 1,
            recorded_at=datetime.now(UTC),
            idempotency_key=idempotency_key,
            event=event,
        )
        self._recorded_events.append(recorded_event)
        if idempotency_key is not None:
            self._events_by_idempotency_key[idempotency_key] = recorded_event
        return recorded_event

    def read(self, from_sequence_number: int = 1, limit: int | None = None) -> list[RecordedEvent]:
        """Return recorded events in order, starting at the given sequence number (the first event is 1).

        `limit` is the most events to return; None returns all of them.
        """
        if from_sequence_number < 1:
            raise ValueError("from_sequence_number must be at least 1")
        if limit is not None and limit < 1:
            raise ValueError("limit must be at least 1")
        start = from_sequence_number - 1
        end = None if limit is None else start + limit
        return self._recorded_events[start:end]

    def __len__(self) -> int:
        """Return how many events have been recorded."""
        return len(self._recorded_events)
