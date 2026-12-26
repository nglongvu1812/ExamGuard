"""Make the laptop a Wi-Fi access point with the Wi-Fi Direct API built into Windows 10 and 11.

It gives phones a private network with no Internet and needs no administrator rights (ADR-024). The
call order follows Microsoft's WiFiDirectLegacyAP sample (MIT). Only the standard library is imported
at the top, so tools/wifi_probe.py can use this file alone.
"""

from __future__ import annotations

import contextlib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

logger = logging.getLogger("examguard.wifi")

START_TIMEOUT_S = 15.0


class WifiProblem(StrEnum):
    RADIO_OFF = "radio_off"
    BUSY = "busy"
    REFUSED = "refused"
    TIMEOUT = "timeout"


class WifiError(Exception):
    def __init__(self, problem: WifiProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


@dataclass(eq=False)
class _Session:
    """One time the network is on. Late calls from Windows about an old one are ignored."""

    publisher: Any
    listener: Any = None
    listener_token: Any = None
    # The connection lasts only while its object is kept. Keys contain MAC addresses: never log or return them.
    phones: dict[str, Any] = field(default_factory=dict)


class WindowsRadio:
    def __init__(self, start_timeout_s: float = START_TIMEOUT_S) -> None:
        self._start_timeout_s = start_timeout_s
        self._lock = threading.Lock()
        self._session: _Session | None = None

    def start(self, name: str, password: str, on_stopped: Callable[[WifiProblem], None]) -> None:
        """Turn the network on, or raise WifiError. ``on_stopped`` is called only when Windows ends it."""
        try:
            from winrt.windows.devices import wifidirect as wfd
            from winrt.windows.security.credentials import PasswordCredential
        except (ImportError, OSError) as exc:
            logger.warning("Wi-Fi Direct is not available: %s", type(exc).__name__)
            raise WifiError(WifiProblem.REFUSED) from exc

        answered = threading.Event()
        started = False
        problem = WifiProblem.TIMEOUT

        def on_status(_publisher: Any, args: Any) -> None:
            nonlocal started, problem
            if self._session is not session:
                return  # we stopped it ourselves, or gave up waiting
            if args.status == wfd.WiFiDirectAdvertisementPublisherStatus.STARTED:
                try:
                    self._listen(session, wfd)
                    started = True
                except OSError:
                    logger.exception("Cannot listen for phones")
                    problem = WifiProblem.REFUSED
                answered.set()
            elif args.status in (
                wfd.WiFiDirectAdvertisementPublisherStatus.ABORTED,
                wfd.WiFiDirectAdvertisementPublisherStatus.STOPPED,
            ):
                why = {
                    wfd.WiFiDirectError.RADIO_NOT_AVAILABLE: WifiProblem.RADIO_OFF,
                    wfd.WiFiDirectError.RESOURCE_IN_USE: WifiProblem.BUSY,
                }.get(args.error, WifiProblem.REFUSED)
                if not answered.is_set():
                    problem = why
                    answered.set()
                elif started and self._end(session):
                    logger.warning("Windows turned the classroom Wi-Fi off: %s", why.value)
                    on_stopped(why)

        try:
            session = _Session(wfd.WiFiDirectAdvertisementPublisher())
            advertisement = session.publisher.advertisement
            advertisement.is_autonomous_group_owner_enabled = True
            credential = PasswordCredential()
            credential.password = password
            advertisement.legacy_settings.is_enabled = True
            advertisement.legacy_settings.ssid = name
            advertisement.legacy_settings.passphrase = credential
            session.publisher.add_status_changed(on_status)
            with self._lock:
                self._session = session
            session.publisher.start()
        except OSError as exc:
            logger.exception("Windows refused to start the classroom Wi-Fi")
            self.stop()
            raise WifiError(WifiProblem.REFUSED) from exc
        answered.wait(self._start_timeout_s)
        if not started:
            self.stop()
            raise WifiError(problem)

    def stop(self) -> None:
        with self._lock:
            session = self._session
        if session is not None and self._end(session):
            with contextlib.suppress(OSError):
                session.publisher.stop()

    def connected(self) -> int:
        with self._lock:
            return len(self._session.phones) if self._session else 0

    def _end(self, session: _Session) -> bool:
        """Forget ``session`` and let its phones go; False when it had already ended."""
        with self._lock:
            if self._session is not session:
                return False
            self._session = None
            phones = list(session.phones.values())
            session.phones.clear()
        with contextlib.suppress(OSError):
            if session.listener is not None:
                session.listener.remove_connection_requested(session.listener_token)
        for phone in phones:
            with contextlib.suppress(OSError):
                phone.close()
        return True

    def _listen(self, session: _Session, wfd: Any) -> None:
        def on_request(_listener: Any, args: Any) -> None:
            request = args.get_connection_request()
            # Letting a phone in can take seconds; the next phone must not wait for it.
            threading.Thread(target=self._let_in, args=(session, wfd, request), daemon=True).start()

        session.listener = wfd.WiFiDirectConnectionListener()
        session.listener_token = session.listener.add_connection_requested(on_request)

    def _let_in(self, session: _Session, wfd: Any, request: Any) -> None:
        try:
            phone_id = request.device_information.id
            phone = wfd.WiFiDirectDevice.from_id_async(phone_id).get()
            if phone is None:
                return

            def on_change(changed: Any, _args: Any) -> None:
                if changed.connection_status == wfd.WiFiDirectConnectionStatus.DISCONNECTED:
                    with self._lock:
                        if session.phones.get(phone_id) is phone:
                            del session.phones[phone_id]

            phone.add_connection_status_changed(on_change)
            with self._lock:
                current = self._session is session
                if current:
                    session.phones[phone_id] = phone
            if not current:
                phone.close()
            else:
                on_change(phone, None)  # it may have left before we were listening
        except OSError as exc:
            # The error text may name the phone, so only its code is kept.
            logger.warning("A phone could not join the classroom Wi-Fi (code %s)", getattr(exc, "winerror", None))
