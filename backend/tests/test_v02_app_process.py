"""Đợt 2: máy chủ chạy dưới app — khóa qua stdin, sự kiện JSON, hai cổng, nhớ cổng học sinh."""

from __future__ import annotations

import json
import queue
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from conftest import Room, launch_token

ROOT = Path(__file__).resolve().parents[2]
KEY = "e" * 64


class Server:
    """``launcher.py --app`` as the Tauri shell runs it."""

    def __init__(self, data_dir: Path, *args: str, key: str = KEY, program: list[str] | None = None) -> None:
        self.data_dir = data_dir
        program = program or [sys.executable, str(ROOT / "desktop" / "launcher.py")]
        self.proc = subprocess.Popen(
            [*program, "--app", "--data-dir", str(data_dir), *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        self.lines: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        assert self.proc.stdin is not None
        self.proc.stdin.write(key + "\n")
        self.proc.stdin.flush()

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.lines.put(line)

    def next_event(self, timeout: float = 30) -> dict[str, Any]:
        give_up = time.monotonic() + timeout
        while time.monotonic() < give_up:
            try:
                line = self.lines.get(timeout=0.2)
            except queue.Empty:
                assert self.proc.poll() is None, "server stopped"
                continue
            return dict(json.loads(line))  # every stdout line must be one JSON event
        raise AssertionError("no event")

    def wait_for(self, event: str, timeout: float = 30) -> dict[str, Any]:
        give_up = time.monotonic() + timeout
        while True:
            got = self.next_event(max(0.1, give_up - time.monotonic()))
            if got["event"] == event:
                return got

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=10)


def _listens_on_all_interfaces(port: int) -> bool:
    lan_ip = next(
        (ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")), None
    )
    if lan_ip is None:
        pytest.skip("no LAN address on this machine")
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((lan_ip, port)) == 0


def test_app_mode_reports_ready_and_stops_when_stdin_closes(tmp_path: Path) -> None:
    server = Server(tmp_path, "--student-port", "0")
    try:
        ready = server.wait_for("ready")
        admin, student = ready["admin_port"], ready["student_port"]
        assert admin != student
        assert httpx.get(f"http://127.0.0.1:{admin}/api/v1/health").status_code == 200
        assert httpx.get(f"http://127.0.0.1:{student}/api/v1/health").status_code == 200
        assert httpx.get(f"http://127.0.0.1:{student}/api/v1/exams").status_code == 404
        assert server.wait_for("busy") == {"event": "busy", "busy": False}
        assert not _listens_on_all_interfaces(admin)
        assert server.proc.stdin is not None
        server.proc.stdin.close()
        assert server.proc.wait(timeout=10) == 0
    finally:
        server.stop()


def test_bad_key_exits(tmp_path: Path) -> None:
    server = Server(tmp_path, key="xyz")
    try:
        assert server.proc.wait(timeout=20) == 2
        assert server.lines.empty()
    finally:
        server.stop()


def test_student_port_is_remembered(tmp_path: Path) -> None:
    first = Server(tmp_path, "--student-port", "0")
    try:
        port = first.wait_for("ready")["student_port"]
    finally:
        first.stop()
    assert (tmp_path / "student.port").read_text(encoding="ascii") == str(port)
    second = Server(tmp_path)
    try:
        assert second.wait_for("ready")["student_port"] == port
    finally:
        second.stop()


def _hold(port: int) -> socket.socket:
    holder = socket.socket()
    holder.bind(("0.0.0.0", port))
    holder.listen()
    return holder


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("0.0.0.0", 0))
        return int(s.getsockname()[1])


def test_busy_student_port_waits_during_exam(room: Room) -> None:
    room.shutdown()
    data_dir = room.settings.data_dir
    port = _free_port()
    (data_dir / "student.port").write_text(str(port), encoding="ascii")
    holder = _hold(port)
    server = Server(data_dir)
    try:
        assert server.wait_for("waiting_for_port") == {"event": "waiting_for_port", "port": port}
        assert server.wait_for("waiting_for_port")["port"] == port  # still waiting, not moved
        holder.close()
        assert server.wait_for("ready")["student_port"] == port
    finally:
        holder.close()
        server.stop()


def test_busy_student_port_moves_when_no_exam(tmp_path: Path) -> None:
    port = _free_port()
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "student.port").write_text(str(port), encoding="ascii")
    holder = _hold(port)
    server = Server(tmp_path)
    try:
        moved = server.wait_for("ready")["student_port"]
        assert moved != port
        assert (tmp_path / "student.port").read_text(encoding="ascii") == str(moved)
    finally:
        holder.close()
        server.stop()


def test_busy_event_follows_exam_state(room: Room) -> None:
    room.shutdown()
    server = Server(room.settings.data_dir, "--student-port", "0")
    try:
        admin = server.wait_for("ready")["admin_port"]
        assert server.wait_for("busy") == {"event": "busy", "busy": True}
        headers = {"Authorization": f"Bearer {launch_token(room.settings.data_dir, KEY)}"}
        res = httpx.post(f"http://127.0.0.1:{admin}/api/v1/exams/{room.exam_id}/cancel", headers=headers,
                         json={"reason": "Thử"})
        assert res.status_code == 200, res.text
        assert server.wait_for("busy", timeout=10) == {"event": "busy", "busy": False}
    finally:
        server.stop()


@pytest.mark.skipif(sys.platform != "darwin", reason="caffeinate is macOS only")
def test_keep_awake_runs_caffeinate_only_when_busy() -> None:
    from app.services.keep_awake import KeepAwake

    def caffeinate_children() -> list[str]:
        out = subprocess.run(["pgrep", "-P", str(__import__("os").getpid()), "caffeinate"],
                             capture_output=True, text=True)
        return out.stdout.split()

    awake = KeepAwake()
    awake.set(True)
    awake.set(True)
    assert len(caffeinate_children()) == 1
    awake.set(False)
    time.sleep(0.2)
    assert caffeinate_children() == []


def test_second_server_on_the_same_data_says_so(tmp_path: Path) -> None:
    first = Server(tmp_path, "--student-port", "0")
    second = None
    try:
        first.wait_for("ready")
        second = Server(tmp_path, "--student-port", "0")
        assert second.wait_for("data_dir_in_use") == {"event": "data_dir_in_use"}
    finally:
        first.stop()
        if second is not None:
            second.stop()


def test_starting_is_reported_before_the_database_upgrade(tmp_path: Path) -> None:
    server = Server(tmp_path, "--student-port", "0")
    try:
        assert server.next_event() == {"event": "starting"}
        assert server.next_event()["event"] == "ready"
    finally:
        server.stop()


@pytest.mark.parametrize("saved", ["99999", "0", "-1", "abc", ""])
def test_unusable_saved_port_falls_back_to_the_default(tmp_path: Path, saved: str) -> None:
    sys.path.insert(0, str(ROOT / "desktop"))
    import launcher

    (tmp_path / "student.port").write_text(saved, encoding="ascii")
    assert launcher.remembered_student_port(tmp_path) == launcher.DEFAULT_STUDENT_PORT


def test_busy_is_reported_even_when_keep_awake_fails() -> None:
    sys.path.insert(0, str(ROOT / "desktop"))
    import launcher

    class NoCaffeinate:
        def set(self, busy: bool) -> None:
            raise OSError("caffeinate is missing")

    events: list[dict[str, Any]] = []
    launcher.BusyReporter(events.append, NoCaffeinate())(True)
    assert events == [{"event": "busy", "busy": True}]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no pty module")
@pytest.mark.parametrize("in_terminal", [True, False])
def test_command_line_run_shows_the_key_only_in_a_terminal(tmp_path: Path, in_terminal: bool) -> None:
    """Without the app, a teacher who closes the tab reopens it from the address in the terminal."""
    import os
    import pty

    reader, writer = pty.openpty() if in_terminal else os.pipe()
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "desktop" / "launcher.py"), "--data-dir", str(tmp_path),
         "--student-port", "0", "--admin-port", "0", "--no-browser"],
        stdin=subprocess.DEVNULL, stdout=writer, stderr=subprocess.DEVNULL,
    )
    os.close(writer)
    try:
        text = b""
        while b"Ctrl+C" not in text:
            text += os.read(reader, 4096)
        assert (b"/#app-key=" in text) is in_terminal
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        os.close(reader)


EXE = ".exe" if sys.platform == "win32" else ""
PACKAGED = ROOT / "build" / "server" / "examguard-server" / f"examguard-server{EXE}"


@pytest.mark.skipif(not PACKAGED.is_file(), reason="build the server first")
def test_packaged_server_reaches_ready(tmp_path: Path) -> None:
    started = time.monotonic()
    server = Server(tmp_path, "--student-port", "0", program=[str(PACKAGED)])
    try:
        ready = server.wait_for("ready", timeout=60)
        print(f"packaged server ready in {time.monotonic() - started:.1f} s")
        page = httpx.get(f"http://127.0.0.1:{ready['student_port']}/join")
        assert page.status_code == 200 and "/student/assets/" in page.text
        admin = httpx.get(f"http://127.0.0.1:{ready['admin_port']}/")
        assert admin.status_code == 200 and "/admin/assets/" in admin.text
        assert server.proc.stdin is not None
        server.proc.stdin.close()
        assert server.proc.wait(timeout=10) == 0
    finally:
        server.stop()
