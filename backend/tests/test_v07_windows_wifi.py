"""The part that talks to Windows, run against a stand-in for its Wi-Fi Direct API (no Windows here)."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Iterator
from enum import IntEnum
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from app.launcher.windows_wifi import WifiError, WifiProblem, WindowsRadio


class Status(IntEnum):
    CREATED = 0
    STARTED = 1
    STOPPED = 2
    ABORTED = 3


class Error(IntEnum):
    SUCCESS = 0
    RADIO_NOT_AVAILABLE = 1
    RESOURCE_IN_USE = 2


class Link(IntEnum):
    DISCONNECTED = 0
    CONNECTED = 1


class Device:
    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        self.connection_status = Link.CONNECTED
        self.closed = False

    def add_connection_status_changed(self, handler: Callable[[Any, Any], None]) -> int:
        self.leave = lambda: (setattr(self, "connection_status", Link.DISCONNECTED), handler(self, None))
        return 1

    def close(self) -> None:
        self.closed = True


class Windows:
    """What Windows answers, and what the app asked of it."""

    def __init__(self) -> None:
        self.answer: tuple[Status, Error] | None = (Status.STARTED, Error.SUCCESS)
        self.publishers: list[Any] = []
        self.listeners: list[Any] = []
        self.devices: dict[str, Device] = {}
        world = self

        class Publisher:
            def __init__(self) -> None:
                self.advertisement = SimpleNamespace(
                    is_autonomous_group_owner_enabled=False,
                    legacy_settings=SimpleNamespace(is_enabled=False, ssid="DIRECT-x", passphrase=None),
                )
                self.stopped = False
                world.publishers.append(self)

            def add_status_changed(self, handler: Callable[[Any, Any], None]) -> int:
                self.say = lambda status, error=Error.SUCCESS: handler(
                    self, SimpleNamespace(status=status, error=error)
                )
                return 1

            def start(self) -> None:
                if world.answer:
                    self.say(*world.answer)

            def stop(self) -> None:
                self.stopped = True
                self.say(Status.STOPPED)

        class Listener:
            def __init__(self) -> None:
                world.listeners.append(self)

            def add_connection_requested(self, handler: Callable[[Any, Any], None]) -> int:
                self.handler = handler
                return 1

            def remove_connection_requested(self, token: int) -> None:
                self.handler = lambda *_: None

        class WiFiDirectDevice:
            @staticmethod
            def from_id_async(device_id: str) -> Any:
                def get() -> Device:
                    if device_id == "refused":
                        raise OSError("pairing failed")
                    return world.devices.setdefault(device_id, Device(device_id))

                return SimpleNamespace(get=get)

        self.module = ModuleType("winrt.windows.devices.wifidirect")
        self.module.__dict__.update(
            WiFiDirectAdvertisementPublisher=Publisher,
            WiFiDirectAdvertisementPublisherStatus=Status,
            WiFiDirectConnectionListener=Listener,
            WiFiDirectConnectionStatus=Link,
            WiFiDirectDevice=WiFiDirectDevice,
            WiFiDirectError=Error,
        )

    def phone_asks(self, device_id: str) -> None:
        request = SimpleNamespace(device_information=SimpleNamespace(id=device_id))
        args = SimpleNamespace(get_connection_request=lambda: request)
        self.listeners[-1].handler(self.listeners[-1], args)


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> Iterator[Windows]:
    world = Windows()
    credentials = ModuleType("winrt.windows.security.credentials")
    credentials.__dict__["PasswordCredential"] = lambda: SimpleNamespace(password="")
    for name in ("winrt", "winrt.windows", "winrt.windows.devices", "winrt.windows.security"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    monkeypatch.setitem(sys.modules, "winrt.windows.devices.wifidirect", world.module)
    monkeypatch.setitem(sys.modules, "winrt.windows.security.credentials", credentials)
    yield world


def eventually(check: Callable[[], bool]) -> None:
    end = time.monotonic() + 3
    while not check():
        assert time.monotonic() < end, "never happened"
        time.sleep(0.01)


def never(_problem: WifiProblem) -> None:
    raise AssertionError("the app stopped it, not Windows")


def test_asks_windows_for_a_network_any_phone_can_join(windows: Windows) -> None:
    WindowsRadio().start("ExamGuard-AB23", "matkhau234", never)
    asked = windows.publishers[0].advertisement
    assert asked.is_autonomous_group_owner_enabled is True
    assert asked.legacy_settings.is_enabled is True
    assert asked.legacy_settings.ssid == "ExamGuard-AB23"
    assert asked.legacy_settings.passphrase.password == "matkhau234"


def test_counts_phones_that_come_and_go(windows: Windows) -> None:
    radio = WindowsRadio()
    radio.start("ExamGuard-AB23", "matkhau234", never)
    for phone in ("a", "b", "refused", "b"):
        windows.phone_asks(phone)
    eventually(lambda: radio.connected() == 2)
    windows.devices["a"].leave()
    eventually(lambda: radio.connected() == 1)


def test_stopping_lets_the_phones_go(windows: Windows) -> None:
    radio = WindowsRadio()
    radio.start("ExamGuard-AB23", "matkhau234", never)
    windows.phone_asks("a")
    eventually(lambda: radio.connected() == 1)
    radio.stop()
    assert windows.publishers[0].stopped
    assert windows.devices["a"].closed
    assert radio.connected() == 0
    radio.stop()  # a second time is harmless


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ((Status.ABORTED, Error.RADIO_NOT_AVAILABLE), WifiProblem.RADIO_OFF),
        ((Status.ABORTED, Error.RESOURCE_IN_USE), WifiProblem.BUSY),
        ((Status.ABORTED, Error.SUCCESS), WifiProblem.REFUSED),
        (None, WifiProblem.TIMEOUT),
    ],
)
def test_says_why_it_did_not_start(windows: Windows, answer: Any, problem: WifiProblem) -> None:
    windows.answer = answer
    with pytest.raises(WifiError) as failed:
        WindowsRadio(start_timeout_s=0.05).start("ExamGuard-AB23", "matkhau234", never)
    assert failed.value.problem is problem
    assert windows.publishers[0].stopped  # nothing left half open


def test_tells_when_windows_turns_it_off(windows: Windows) -> None:
    heard: list[WifiProblem] = []
    radio = WindowsRadio()
    radio.start("ExamGuard-AB23", "matkhau234", heard.append)
    windows.phone_asks("a")
    eventually(lambda: radio.connected() == 1)
    windows.publishers[0].say(Status.ABORTED, Error.RESOURCE_IN_USE)
    assert heard == [WifiProblem.BUSY]
    assert radio.connected() == 0


def test_a_machine_without_the_windows_part_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "winrt.windows.devices.wifidirect", None)
    with pytest.raises(WifiError) as failed:
        WindowsRadio().start("ExamGuard-AB23", "matkhau234", never)
    assert failed.value.problem is WifiProblem.REFUSED
