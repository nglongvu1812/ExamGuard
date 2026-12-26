"""The classroom Wi-Fi this laptop gives out: its name, its password, and whether it is on.

Knows nothing about Windows; ``Radio`` does. The password is shown to the class but never logged.
"""

from __future__ import annotations

import json
import logging
import secrets
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from app.db.models import SystemMetadata
from app.launcher.network import generate_qr_svg
from app.launcher.windows_wifi import WifiError, WifiProblem, WindowsRadio
from app.services.exam_service import open_exam_ids
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

SAVED_KEY = "classroom_wifi"
# Windows needs a few seconds to give the new network its address.
ADDRESS_WAIT_S = 30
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


# Apple's own words in System Settings. macOS says sharing is not available without a connection to share.
MAC_STEPS = [
    "Mac chỉ phát được Wi-Fi khi đang có mạng qua đường khác, như dây mạng hoặc điện thoại nối cáp. "
    "Không có thì dùng bộ phát Wi-Fi riêng.",
    "Mở Cài đặt hệ thống, Cài đặt chung, Chia sẻ, rồi mở phần chi tiết của Chia sẻ internet.",
    'Ở "Chia sẻ kết nối của bạn từ", chọn mạng máy đang dùng. Chọn phát qua Wi-Fi, '
    'rồi đặt tên và mật khẩu trong "Tùy chọn Wi-Fi".',
    "Bật Chia sẻ internet. Khi đó điện thoại học sinh cũng có Internet qua máy này.",
    "Quay lại app, vào Cài đặt, chọn mạng tự phát cho mã QR.",
]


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
    manual_steps: list[str]


@dataclass(eq=False)
class _Network:
    name: str
    password: str
    lost: WifiProblem | None = None
    since: float = 0.0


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

    @property
    def waiting_for_address(self) -> bool:
        """Just turned on, so Windows may still be giving the new network its address."""
        network = self._network
        return network is not None and time.monotonic() - network.since < ADDRESS_WAIT_S

    def start(self) -> WifiStatus:
        """Turn the Wi-Fi on; does nothing when it is on. Raises WifiError when the laptop cannot."""
        with self._switching:
            if self._radio is not None and not self.on:
                with self._session_factory() as db:
                    exams = open_exam_ids(db)
                    network = self._choose_network(self._saved(db), exams)

                def lost(problem: WifiProblem) -> None:
                    network.lost = problem

                before = self._network
                try:
                    self._radio.start(network.name, network.password, lost)
                except WifiError as exc:
                    if before:
                        before.lost = exc.problem
                    raise
                network.since = time.monotonic()
                self._network = network
                self._save({"name": network.name, "password": network.password, "on": True, "exams": exams})
        return self.status()

    def stop(self) -> WifiStatus:
        """The teacher turns it off."""
        with self._switching:
            try:
                with self._session_factory() as db:
                    saved = self._saved(db)
                if saved:
                    self._save({**saved, "on": False})
            except (SQLAlchemyError, OSError):
                # At worst the next launch offers to turn it on again.
                logger.exception("Could not note that the classroom Wi-Fi was turned off")
            self._turn_off()
        return self.status()

    def close(self) -> None:
        """The app is closing. Not the teacher's choice, so an open exam asks for the Wi-Fi next time."""
        with self._switching:
            self._turn_off()

    def _turn_off(self) -> None:
        self._network = None
        if self._radio is not None:
            self._radio.stop()

    def status(self) -> WifiStatus:
        with self._session_factory() as db:
            exams = open_exam_ids(db)
            saved = self._saved(db)
        if self.on and saved and saved["exams"] != exams and self._switching.acquire(blocking=False):
            # A room opened or closed while the Wi-Fi stays on: it now belongs to the class using it.
            try:
                if self.on:
                    saved["exams"] = exams
                    self._save(saved)
            finally:
                self._switching.release()
        network = self._network
        lost = network.lost if network else None
        shown = network if network and lost is None else None
        problem = None
        same_class = saved is not None and self._still_open(saved, exams)
        if lost and (same_class or not (saved and saved["exams"])):
            problem = f"Wi-Fi của máy này đã tắt. {PROBLEM_TEXT[lost]}"
        elif self.can_host and network is None and saved and saved["on"] and same_class:
            problem = "Wi-Fi của máy này đã tắt vì ExamGuard vừa mở lại. Hãy phát lại."
        return WifiStatus(
            can_host=self.can_host,
            on=shown is not None,
            name=shown.name if shown else "",
            password=shown.password if shown else "",
            # No letter in the name or password needs escaping here.
            qr_svg=generate_qr_svg(f"WIFI:T:WPA;S:{shown.name};P:{shown.password};;") if shown else "",
            connected=self._radio.connected() if shown and self._radio else 0,
            problem=problem,
            exam_open=bool(exams),
            manual_steps=[] if self.can_host else MAC_STEPS,
        )

    @staticmethod
    def _still_open(saved: dict[str, Any], exams: list[str]) -> bool:
        """One of the exams this network was used for is still open."""
        return not set(exams).isdisjoint(saved["exams"])

    def _choose_network(self, saved: dict[str, Any] | None, exams: list[str]) -> _Network:
        """The last network while its exam is open, so phones come back by themselves; otherwise a new
        one, so phones of an earlier class do not take the few places."""
        if saved and self._still_open(saved, exams):
            return _Network(saved["name"], saved["password"])
        return _Network(
            "ExamGuard-" + "".join(secrets.choice(NAME_LETTERS) for _ in range(4)),
            "".join(secrets.choice(PASSWORD_LETTERS) for _ in range(10)),
        )

    def _saved(self, db: Session) -> dict[str, Any] | None:
        row = db.get(SystemMetadata, SAVED_KEY)
        return json.loads(row.value) if row else None

    def _save(self, saved: dict[str, Any]) -> None:
        with self._session_factory() as db:
            db.merge(SystemMetadata(key=SAVED_KEY, value=json.dumps(saved)))
            db.commit()


def this_laptops_radio() -> Radio | None:
    return WindowsRadio() if sys.platform == "win32" else None
