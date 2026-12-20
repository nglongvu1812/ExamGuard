"""Process-local lock that keeps answers and exam state changes from overlapping."""

from __future__ import annotations

import threading

# Take this before the first write of a transaction, never after: SQLite's own write lock is
# held from that first write until commit, and waiting for the two in opposite order deadlocks.
EXAM_WRITE_LOCK = threading.RLock()
