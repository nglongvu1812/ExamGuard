"""Keep the laptop awake while a room is waiting or an exam is running."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import threading

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
# On battery, newer laptops drop the system request after a few minutes unless the screen stays on too.
ES_DISPLAY_REQUIRED = 0x00000002


def _tell_windows(flags: int) -> None:
    if not ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(flags)):  # type: ignore[attr-defined]
        logging.getLogger("examguard.app").warning("Windows did not accept the keep-awake request")


def _hold_windows_awake(done: threading.Event) -> None:
    """Windows ties the request to the thread that made it, so that thread waits here until ``done``."""
    _tell_windows(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
    done.wait()
    _tell_windows(ES_CONTINUOUS)


class KeepAwake:
    def __init__(self) -> None:
        self._proc: subprocess.Popen[bytes] | None = None
        self._done: threading.Event | None = None

    def set(self, busy: bool) -> None:
        if sys.platform == "win32":
            if busy and self._done is None:
                self._done = threading.Event()
                threading.Thread(target=_hold_windows_awake, args=(self._done,), daemon=True).start()
            elif not busy and self._done is not None:
                self._done.set()
                self._done = None
            return
        if sys.platform != "darwin":
            return
        if busy and self._proc is None:
            # -i blocks idle sleep; -w ends caffeinate with this server, even after a crash.
            self._proc = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        elif not busy and self._proc is not None:
            self._proc.terminate()
            self._proc.wait(timeout=5)
            self._proc = None
