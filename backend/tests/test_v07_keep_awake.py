"""On Windows a sleeping laptop drops the whole class off its Wi-Fi."""

from __future__ import annotations

import threading
import time

import pytest
from app.services import keep_awake
from app.services.keep_awake import ES_CONTINUOUS, ES_SYSTEM_REQUIRED, KeepAwake


def test_windows_stays_awake_only_while_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[tuple[int, threading.Thread]] = []
    monkeypatch.setattr(keep_awake.sys, "platform", "win32")
    monkeypatch.setattr(
        keep_awake, "_tell_windows", lambda flags: asked.append((flags, threading.current_thread()))
    )

    def flags_after(count: int) -> list[int]:
        end = time.monotonic() + 3
        while len(asked) < count and time.monotonic() < end:
            time.sleep(0.01)
        return [flags for flags, _ in asked]

    awake = KeepAwake()
    awake.set(False)
    awake.set(True)
    awake.set(True)
    assert flags_after(1) == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED]
    # Windows forgets the request when the thread that made it ends.
    holder = asked[0][1]
    assert holder.is_alive()
    assert holder is not threading.current_thread()

    awake.set(False)
    assert flags_after(2) == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS]
    assert asked[1][1] is holder

    awake.set(True)
    assert len(flags_after(3)) == 3
    awake.set(False)
    assert len(flags_after(4)) == 4
