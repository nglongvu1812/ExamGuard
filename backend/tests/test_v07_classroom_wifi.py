"""Wi-Fi from the teacher's laptop: names, passwords, addresses and who may touch it."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable

import httpx
import pytest
from app.launcher import classroom_wifi
from app.launcher.classroom_wifi import ClassroomWifi
from app.launcher.network import discover_lan_interfaces
from app.launcher.windows_wifi import WifiError, WifiProblem

from conftest import Room, seed_questions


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


def open_room(room: Room) -> None:
    created = room.teacher(
        "POST",
        "/exams",
        json={
            "classroom_id": room.class_id,
            "title": "Buổi sau",
            "duration_s": 900,
            "question_version_ids": seed_questions(room.client, room.headers),
            "open_waiting": True,
        },
    )
    room.exam_id = created.json()["exam"]["exam_id"]


def next_exam(room: Room) -> None:
    """The class goes home; another room opens."""
    end_exam(room)
    open_room(room)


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


@pytest.mark.parametrize("restarted", [False, True])
def test_the_next_class_gets_its_own_network(room: Room, restarted: bool) -> None:
    wifi, _ = host(room)
    first = wifi.start()
    wifi.stop()
    if restarted:
        wifi, _ = host(room)
    next_exam(room)
    second = wifi.start()
    assert second.exam_open
    assert second.name != first.name
    assert second.password != first.password


def test_wifi_turned_on_before_the_room_opens_belongs_to_that_room(room: Room) -> None:
    end_exam(room)
    wifi, _ = host(room)
    first = wifi.start()
    open_room(room)
    assert wifi.status().on  # the waiting room asks every few seconds
    after_crash, _ = host(room)
    assert after_crash.status().problem is not None
    assert after_crash.start().name == first.name


@pytest.mark.parametrize("lost_first", [False, True])
def test_a_later_exam_hears_nothing_about_the_old_wifi(room: Room, lost_first: bool) -> None:
    wifi, radio = host(room)
    wifi.start()
    if lost_first:
        radio.turn_off(WifiProblem.BUSY)
    else:
        wifi, _ = host(room)  # app closed with the Wi-Fi on, opened again next day
    assert wifi.status().problem is not None
    next_exam(room)
    assert wifi.status().problem is None


def test_a_failed_retry_keeps_the_real_reason(room: Room) -> None:
    wifi, radio = host(room)
    wifi.start()
    radio.turn_off(WifiProblem.RADIO_OFF)
    radio.fail = WifiProblem.BUSY
    radio.slow_s = 0.3

    def retry() -> None:
        with pytest.raises(WifiError):
            wifi.start()

    retrying = threading.Thread(target=retry)
    retrying.start()
    time.sleep(0.1)
    during = wifi.status().problem
    retrying.join()
    after = wifi.status().problem
    assert during is not None
    assert "bật Wi-Fi trong phần cài đặt" in during
    assert after is not None
    assert "Điểm truy cập di động" in after


SCHOOL_AND_OURS = """
Windows IP Configuration

Wireless LAN adapter Local Area Connection* 12:

   IPv4 Address. . . . . . . . . . . : 192.168.137.1
   Subnet Mask . . . . . . . . . . . : 255.255.255.0

Wireless LAN adapter Wi-Fi:

   IPv4 Address. . . . . . . . . . . : 10.20.0.7
"""


@pytest.fixture
def windows_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.launcher.network.platform.system", lambda: "Windows")
    monkeypatch.setattr("app.launcher.network.subprocess.check_output", lambda *_, **__: SCHOOL_AND_OURS)


def test_hotspot_is_recognised(windows_network: None) -> None:
    kinds = {n.ip: n.kind for n in discover_lan_interfaces(8000)}
    assert kinds == {"192.168.137.1": "hotspot", "10.20.0.7": "wifi"}


def test_join_address_follows_the_wifi_we_host(room: Room, windows_network: None) -> None:
    wifi, _ = host(room)

    def addresses() -> set[str]:
        network = room.client.get("/api/v1/system/network").json()
        assert [n["ip"] for n in network["interfaces"] if n["recommended"]] == [network["interfaces"][0]["ip"]]
        link = room.teacher("GET", f"/rooms/{room.exam_id}/join-link").json()
        return {httpx.URL(network["selected_url"]).host, httpx.URL(link["short_url"]).host}

    assert addresses() == {"10.20.0.7"}
    wifi.start()
    assert addresses() == {"192.168.137.1"}
    wifi.stop()
    assert addresses() == {"10.20.0.7"}


def test_room_code_waits_for_the_address_of_our_wifi(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.launcher.network.platform.system", lambda: "Windows")
    ipconfig = SCHOOL_AND_OURS.replace("192.168.137.1", "169.254.9.9")
    monkeypatch.setattr("app.launcher.network.subprocess.check_output", lambda *_, **__: ipconfig)
    wifi, _ = host(room)

    def own_wifi(selected: str = "") -> str | None:
        link = room.teacher("GET", f"/rooms/{room.exam_id}/join-link{selected}").json()
        value: str | None = link["own_wifi"]
        return value

    assert own_wifi() is None
    wifi.start()
    assert own_wifi() == "waiting"
    monkeypatch.setattr(classroom_wifi, "ADDRESS_WAIT_S", 0)
    assert own_wifi() == "missing"
    ipconfig = SCHOOL_AND_OURS
    assert own_wifi() is None
    assert own_wifi("?selected_ip=10.20.0.7") == "missing"  # the teacher's own choice is not reachable either


def test_firewall_advice_covers_the_wifi_we_host(room: Room, windows_network: None) -> None:
    wifi, _ = host(room)

    def advice() -> str:
        return " ".join(room.client.get("/api/v1/system/network").json()["firewall_guide"])

    assert "mạng công cộng" not in advice()
    wifi.start()
    assert "mạng công cộng" in advice()


def test_teacher_turns_it_on_and_off(room: Room) -> None:
    _, radio = host(room)
    on = room.teacher("POST", "/system/wifi/start")
    assert on.status_code == 200
    assert on.json()["on"] is True
    assert on.json()["password"] == radio.starts[0][1]
    assert room.teacher("GET", "/system/wifi").json() == on.json()
    assert room.teacher("POST", "/system/wifi/stop").json()["on"] is False
    assert radio.stops == 1


@pytest.mark.parametrize(("method", "path"), [("GET", ""), ("POST", "/start"), ("POST", "/stop")])
def test_wifi_routes_are_for_the_teacher_only(room: Room, method: str, path: str) -> None:
    wifi, _ = host(room)
    wifi.start()
    url = f"/api/v1/system/wifi{path}"
    assert room.client.request(method, url).status_code == 401
    assert room.client.request(method, url, headers=room.students[0].headers).status_code == 403
    assert room.phone.request(method, url, headers=room.headers).status_code in (404, 405)
    assert wifi.status().on


@pytest.mark.parametrize("problem", list(WifiProblem))
def test_failed_start_explains_itself(room: Room, problem: WifiProblem) -> None:
    _, radio = host(room)
    radio.fail = problem
    res = room.teacher("POST", "/system/wifi/start")
    assert res.status_code == 409
    assert res.json()["detail"].startswith("Máy này chưa phát được Wi-Fi. ")
    assert problem.value not in res.json()["detail"]


def test_a_mac_says_it_cannot_start(room: Room) -> None:
    room.app.state.classroom_wifi = ClassroomWifi(None, room.app.state.session_factory)
    assert room.teacher("POST", "/system/wifi/start").status_code == 409


def test_restart_during_an_exam_asks_to_turn_it_on_again(room: Room) -> None:
    wifi, _ = host(room)
    wifi.start()
    after_crash, _ = host(room)
    problem = after_crash.status().problem
    assert problem is not None
    assert "vừa mở lại" in problem
    assert after_crash.stop().problem is None  # "I know, leave it off"
    assert after_crash.start().problem is None

    after_crash.stop()
    later, _ = host(room)
    assert later.status().problem is None


def test_restart_with_no_exam_open_says_nothing(room: Room) -> None:
    wifi, _ = host(room)
    wifi.start()
    end_exam(room)
    after_restart, _ = host(room)
    assert after_restart.status().problem is None


def test_closing_the_app_is_not_the_teacher_turning_it_off(room: Room) -> None:
    wifi, _ = host(room)
    wifi.start()
    room.reopen()
    again, _ = host(room)
    assert again.status().problem is not None


def test_mac_steps_start_with_what_the_mac_needs(room: Room) -> None:
    steps = ClassroomWifi(None, room.app.state.session_factory).status().manual_steps
    assert "bộ phát Wi-Fi riêng" in steps[0]
    assert any("Chia sẻ internet" in step for step in steps)
    assert any("có Internet" in step for step in steps)
    wifi, _ = host(room)
    assert wifi.status().manual_steps == []


def test_a_broken_database_does_not_keep_the_wifi_on(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    wifi, radio = host(room)
    wifi.start()

    def broken(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(wifi, "_save", broken)
    assert not wifi.stop().on
    assert radio.stops == 1


TWO_NETWORKS = """
Wireless LAN adapter Wi-Fi:

   IPv4 Address. . . . . . . . . . . : {wifi}

Ethernet adapter Ethernet:

   IPv4 Address. . . . . . . . . . . : 192.168.1.9
"""


def test_the_chosen_network_is_remembered_by_name(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    def laptop_has(wifi: str) -> None:
        text = TWO_NETWORKS.format(wifi=wifi)
        monkeypatch.setattr("app.launcher.network.subprocess.check_output", lambda *_, **__: text)

    def shown() -> str:
        url = room.client.get("/api/v1/system/network").json()["selected_url"]
        link = room.teacher("GET", f"/rooms/{room.exam_id}/join-link").json()["short_url"]
        assert httpx.URL(link).host == httpx.URL(url).host
        return httpx.URL(url).host

    monkeypatch.setattr("app.launcher.network.platform.system", lambda: "Windows")
    laptop_has("10.20.0.7")
    default = shown()
    other = ({"10.20.0.7", "192.168.1.9"} - {default}).pop()
    assert room.client.post("/api/v1/system/network", json={"ip": other}).status_code == 401
    assert room.teacher("POST", "/system/network", json={"ip": "8.8.8.8"}).status_code == 404
    assert room.teacher("POST", "/system/network", json={"ip": other}).status_code == 204
    assert shown() == other
    room.reopen()
    assert shown() == other
    if other == "10.20.0.7":
        laptop_has("10.20.0.55")  # the router gave the laptop another number
        assert shown() == "10.20.0.55"
    wifi, _ = host(room)
    monkeypatch.setattr("app.launcher.network.subprocess.check_output", lambda *_, **__: SCHOOL_AND_OURS)
    wifi.start()
    assert shown() == "192.168.137.1"  # our own Wi-Fi comes first while it is on
