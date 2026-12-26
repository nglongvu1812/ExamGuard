"""One ExamGuard per data folder."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import IO


def claim_data_dir(data_dir: Path) -> IO[bytes] | None:
    """Lock the data folder for this process, or return None when another ExamGuard is using it.

    Keep the returned file open: the system releases the lock when the process ends, even after a crash.
    """
    lock_file = (data_dir / "server.lock").open("a+b")
    try:
        if sys.platform == "win32":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        lock_file.close()
        return None
    return lock_file
