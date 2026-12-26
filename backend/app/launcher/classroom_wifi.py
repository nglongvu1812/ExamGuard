"""The classroom Wi-Fi this laptop gives out: its name, its password, and whether it is on.

Knows nothing about Windows; ``Radio`` does. The password is shown to the class but never logged.
"""

from __future__ import annotations

import json
import secrets
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from app.db.models import SystemMetadata
from app.launcher.network import generate_qr_svg
from app.launcher.windows_wifi import WifiProblem, WindowsRadio
from app.services.exam_service import has_open_exam
from sqlalchemy.orm import Session, sessionmaker

SAVED_KEY = "classroom_wifi"
# Without 0/O, 1/l/I, so a student who cannot scan can type them.
NAME_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PASSWORD_LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"

PROBLEM_TEXT = {
    WifiProblem.RADIO_OFF: "Hãy bật Wi-Fi trong phần cài đặt của Windows rồi phát lại.",
    WifiProblem.BUSY: (
        "Windows đang dùng Wi-Fi cho việc khác. Hãy tắt Điểm truy cập di động của Windows rồi phát lại."
    ),
    WifiProblem.REFUSED: "Hãy thử phát lại. Nếu vẫn không được thì dùng bộ phát Wi-Fi riêng.",
    WifiProblem.TIMEOUT: "Windows chưa trả lời. Hãy thử phát lại.",
}


class Radio(Protocol):
    def start(self, name: str, password: str, on_stopped: Callable[[WifiProblem], None]) -> None: ...
    def stop(self) -> None: ...
    def connected(self) -> int: ...


@dataclass(frozen=True)
class WifiStatus:
    can_host: bool
    on: bool
    name: str
    password: str
    qr_svg: str
    connected: int
    problem: str | None
    exam_open: bool


@dataclass(eq=False)
class _Network:
    name: str
    password: str
    lost: WifiProblem | None = None


class ClassroomWifi:
    def __init__(self, radio: Radio | None, session_factory: sessionmaker[Session]) -> None:
        self._radio = radio
        self._session_factory = session_factory
        self._switching = threading.Lock()  # start may take 15 s; status never waits for it
        self._network: _Network | None = None

    @property
    def can_host(self) -> bool:
        return self._radio is not None

    @property
    def on(self) -> bool:
        network = self._network
        return network is not None and network.lost is None

    def start(self) -> WifiStatus:
        """Turn the Wi-Fi on; does nothing when it is on. Raises WifiError when the laptop cannot."""
        with self._switching:
            if self._radio is not None and not self.on:
                network = self._choose_network()

                def lost(problem: WifiProblem) -> None:
                    network.lost = problem

                self._network = None
                self._radio.start(network.name, network.password, lost)
                self._network = network
        return self.status()

    def stop(self) -> WifiStatus:
        with self._switching:
            self._network = None
            if self._radio is not None:
                self._radio.stop()
        return self.status()

    def status(self) -> WifiStatus:
        with self._session_factory() as db:
            exam_open = has_open_exam(db)
        network = self._network
        lost = network.lost if network else None
        shown = network if network and lost is None else None
        return WifiStatus(
            can_host=self.can_host,
            on=shown is not None,
            name=shown.name if shown else "",
            password=shown.password if shown else "",
            # No letter in the name or password needs escaping here.
            qr_svg=generate_qr_svg(f"WIFI:T:WPA;S:{shown.name};P:{shown.password};;") if shown else "",
            connected=self._radio.connected() if shown and self._radio else 0,
            problem=f"Wi-Fi của máy này đã tắt. {PROBLEM_TEXT[lost]}" if lost else None,
            exam_open=exam_open,
        )

    def _choose_network(self) -> _Network:
        """The last network while an exam is open, so phones come back by themselves; otherwise a new
        one, so phones of an earlier class do not take the few places."""
        with self._session_factory() as db:
            saved = db.get(SystemMetadata, SAVED_KEY)
            if saved is not None and has_open_exam(db):
                old = json.loads(saved.value)
                return _Network(old["name"], old["password"])
            network = _Network(
                "ExamGuard-" + "".join(secrets.choice(NAME_LETTERS) for _ in range(4)),
                "".join(secrets.choice(PASSWORD_LETTERS) for _ in range(10)),
            )
            value = json.dumps({"name": network.name, "password": network.password})
            db.merge(SystemMetadata(key=SAVED_KEY, value=value))
            db.commit()
            return network


def this_laptops_radio() -> Radio | None:
    return WindowsRadio() if sys.platform == "win32" else None
