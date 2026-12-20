"""Latest sign of life per attempt, kept in memory so 45 phones do not compete with answers for the disk."""

from __future__ import annotations

import threading
from datetime import datetime


class PresenceMemory:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: dict[str, datetime] = {}
        self._unflushed: set[str] = set()

    def record(self, attempt_id: str, ts: datetime) -> None:
        with self._lock:
            self._last[attempt_id] = ts
            self._unflushed.add(attempt_id)

    def last(self, attempt_id: str) -> datetime | None:
        with self._lock:
            return self._last.get(attempt_id)

    def drain(self) -> dict[str, datetime]:
        """Signals recorded since the previous drain; `last` keeps answering for them."""
        with self._lock:
            fresh = {attempt_id: self._last[attempt_id] for attempt_id in self._unflushed}
            self._unflushed.clear()
            return fresh

    def clear(self) -> None:
        with self._lock:
            self._last.clear()
            self._unflushed.clear()


PRESENCE = PresenceMemory()
