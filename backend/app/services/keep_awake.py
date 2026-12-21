"""Keep the laptop awake while a room is waiting or an exam is running."""

from __future__ import annotations

import os
import subprocess
import sys


class KeepAwake:
    def __init__(self) -> None:
        self._proc: subprocess.Popen[bytes] | None = None

    def set(self, busy: bool) -> None:
        if sys.platform != "darwin":
            return  # shortcut: no keep-awake on Windows yet; add it with the Windows build
        if busy and self._proc is None:
            # -i blocks idle sleep; -w ends caffeinate with this server, even after a crash.
            self._proc = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        elif not busy and self._proc is not None:
            self._proc.terminate()
            self._proc.wait(timeout=5)
            self._proc = None
