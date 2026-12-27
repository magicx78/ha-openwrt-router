"""When to ask a router again for something it did not answer (pure logic)."""

from __future__ import annotations

# First retry after about one poll, then twice as long each time, at most 1 h:
# a router that was only starting recovers soon, one that never has the data
# costs a few calls per hour.
RETRY_FIRST_S = 55.0
RETRY_MAX_S = 3600.0


class RetryGate:
    """Growing pause between attempts; ``now`` is a monotonic time."""

    def __init__(self) -> None:
        """Start open: nothing has failed yet."""
        self._delay = 0.0
        self._next: float | None = None

    def is_due(self, now: float) -> bool:
        """Whether an attempt may run now."""
        return self._next is None or now >= self._next

    def failed(self, now: float) -> None:
        """Note a failed attempt and wait longer than before."""
        self._delay = min(max(self._delay * 2, RETRY_FIRST_S), RETRY_MAX_S)
        self._next = now + self._delay

    def reset(self) -> None:
        """Forget earlier failures."""
        self._delay = 0.0
        self._next = None
