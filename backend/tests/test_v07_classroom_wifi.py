"""Wi-Fi from the teacher's laptop: names, passwords, addresses and who may touch it."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable

import pytest
from app.launcher import classroom_wifi
from app.launcher.classroom_wifi import ClassroomWifi
from app.launcher.windows_wifi import WifiError, WifiProblem

from conftest import Room


class FakeRadio:
    def __init__(self) -> None:
        self.starts: list[tuple[str, str]] = []
        self.stops = 0
        self.phones = 0
        self.fail: WifiProblem | None = None
        self.slow_s = 0.0
        self.turn_off: Callable[[WifiProblem], None] = lambda _p: None

    def start(self, name: str, password: str, on_stopped: Callable[[WifiProblem], None]) -> None:
        time.sleep(self.slow_s)
        self.starts.append((name, password))
        if self.fail:
            raise WifiError(self.fail)
        self.turn_off = on_stopped

    def stop(self) -> None:
        self.stops += 1

    def connected(self) -> int:
        return self.phones


def host(room: Room) -> tuple[ClassroomWifi, FakeRadio]:
    """Put a working radio in the running app, as on a Windows laptop."""
    radio = FakeRadio()
    wifi = ClassroomWifi(radio, room.app.state.session_factory)
    room.app.state.classroom_wifi = wifi
    return wifi, radio


def end_exam(room: Room) -> None:
    assert room.teacher("POST", f"/exams/{room.exam_id}/cancel", json={"reason": "Thử"}).status_code == 200


def test_qr_lets_a_phone_join(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(classroom_wifi, "generate_qr_svg", lambda text: text)
    wifi, radio = host(room)
    radio.phones = 3
    now = wifi.start()
    assert re.fullmatch(r"ExamGuard-[A-HJ-NP-Z2-9]{4}", now.name)
    assert re.fullmatch(r"[a-hj-km-np-z2-9]{10}", now.password)
    assert now.qr_svg == f"WIFI:T:WPA;S:{now.name};P:{now.password};;"
    assert (now.can_host, now.on, now.connected, now.problem) == (True, True, 3, None)
    off = wifi.stop()
    assert (off.on, off.name, off.password, off.qr_svg, off.connected) == (False, "", "", "", 0)


def test_same_network_while_an_exam_is_open(room: Room) -> None:
    wifi, _ = host(room)
    first = wifi.start()
    assert first.exam_open
    wifi.stop()
    after_restart, _ = host(room)
    again = after_restart.start()
    assert (again.name, again.password) == (first.name, first.password)

    after_restart.stop()
    end_exam(room)
    next_class = after_restart.start()
    assert not next_class.exam_open
    assert next_class.name != first.name
    assert next_class.password != first.password


def test_two_clicks_start_once(room: Room) -> None:
    wifi, radio = host(room)
    radio.slow_s = 0.1
    clicks = [threading.Thread(target=wifi.start) for _ in range(2)]
    for click in clicks:
        click.start()
    for click in clicks:
        click.join()
    assert len(radio.starts) == 1
    assert wifi.status().on


def test_status_does_not_wait_for_a_slow_start(room: Room) -> None:
    wifi, radio = host(room)
    radio.slow_s = 0.5
    starting = threading.Thread(target=wifi.start)
    starting.start()
    asked = time.monotonic()
    assert not wifi.status().on
    assert time.monotonic() - asked < 0.3
    starting.join()


def test_windows_turns_it_off(room: Room) -> None:
    wifi, radio = host(room)
    wifi.start()
    radio.turn_off(WifiProblem.BUSY)
    now = wifi.status()
    assert not now.on
    assert now.problem is not None
    assert "đã tắt" in now.problem
    assert "Điểm truy cập di động" in now.problem
    assert wifi.start().problem is None


def test_an_old_goodbye_does_not_end_the_new_network(room: Room) -> None:
    wifi, radio = host(room)
    wifi.start()
    old = radio.turn_off
    wifi.stop()
    wifi.start()
    old(WifiProblem.BUSY)
    assert wifi.status().on


def test_gone_before_start_returned(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    wifi, radio = host(room)

    def start(_name: str, _password: str, on_stopped: Callable[[WifiProblem], None]) -> None:
        on_stopped(WifiProblem.RADIO_OFF)

    monkeypatch.setattr(radio, "start", start)
    now = wifi.start()
    assert not now.on
    assert now.problem


def test_password_never_logged(room: Room, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    wifi, radio = host(room)
    password = wifi.start().password
    radio.turn_off(WifiProblem.REFUSED)
    radio.fail = WifiProblem.TIMEOUT
    with pytest.raises(WifiError):
        wifi.start()
    assert password not in caplog.text


@pytest.mark.parametrize("stop_fails", [False, True])
def test_closing_the_app_stops_the_wifi(room: Room, monkeypatch: pytest.MonkeyPatch, stop_fails: bool) -> None:
    wifi, radio = host(room)
    wifi.start()
    if stop_fails:

        def broken() -> None:
            radio.stops += 1
            raise OSError("radio is gone")

        monkeypatch.setattr(radio, "stop", broken)
    room.shutdown()
    assert radio.stops == 1
    room._open()  # the fixture closes it once more


def test_a_mac_cannot_host(room: Room) -> None:
    now = ClassroomWifi(None, room.app.state.session_factory).status()
    assert (now.can_host, now.on) == (False, False)


