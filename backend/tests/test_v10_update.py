"""v1.0: a new version is fetched, checked and put in place; without Internet or during an exam nothing happens."""

from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import sys
import threading
import zipfile
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from app.launcher import program_swap
from app.launcher.data_dir_lock import claim_data_dir
from app.services import update_service
from app.services.update_service import Updater

from conftest import Room

NEW = "9.0.0"
SUFFIX = update_service.ASSET_SUFFIX.get(sys.platform, "-win64-portable.zip")


class Releases:
    """A stand-in for GitHub on this machine."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.asked: list[str] = []
        self.agents: set[str | None] = set()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                outer.asked.append(self.path)
                outer.agents.add(self.headers["User-Agent"])
                body = outer.files.get(self.path)
                self.send_response(404 if body is None else 200)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *_: object) -> None:
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def publish(self, version: str, archive: bytes, *, digest: str | None = None, host: str | None = None) -> None:
        name = f"ExamGuard-v{version}{SUFFIX}"
        self.files[f"/download/{name}"] = archive
        asset = {
            "name": name,
            "size": len(archive),
            "digest": digest or "sha256:" + hashlib.sha256(archive).hexdigest(),
            "browser_download_url": f"{host or self.url}/download/{name}",
        }
        release = {"tag_name": f"v{version}", "body": "Sửa lỗi.", "assets": [asset]}
        self.files["/latest"] = json.dumps(release).encode()


@pytest.fixture
def releases() -> Iterator[Releases]:
    server = Releases()
    yield server
    server.http.shutdown()


def _code(folder: Path, layout: str) -> Path:
    return folder / ("ExamGuard.app/Contents" if layout == "mac" else "_internal") / "code.txt"


def _program(folder: Path, layout: str, text: str) -> Path:
    """What a build looks like: ExamGuard.app, or ExamGuard.exe next to other files."""
    code = _code(folder, layout)
    code.parent.mkdir(parents=True, exist_ok=True)
    code.write_text(text, encoding="utf-8")
    if layout == "mac":
        return folder / "ExamGuard.app"
    (folder / "ExamGuard.exe").write_text(text, encoding="utf-8")
    return folder / "ExamGuard.exe"


def _archive(tmp_path: Path, layout: str = "mac", extra: dict[str, str] | None = None) -> bytes:
    folder = tmp_path / "to-zip"
    _program(folder, layout, "new")
    for name, content in (extra or {}).items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for path in sorted(folder.rglob("*")):
            zf.write(path, path.relative_to(folder).as_posix())
    return out.getvalue()


@pytest.fixture
def layout() -> str:
    return "mac"


@pytest.fixture
def updater(tmp_path: Path, releases: Releases, monkeypatch: pytest.MonkeyPatch, layout: str) -> Updater:
    home = tmp_path / "home"
    program = _program(home, layout, "old")
    (home / "ExamGuardData").mkdir()
    (home / "ExamGuardData" / "bai-lam.txt").write_text("bài làm", encoding="utf-8")
    monkeypatch.setattr(update_service, "says_its_version", lambda program: NEW)
    made = Updater(
        current="1.0.0",
        data_dir=home / "ExamGuardData",
        program=program,
        exam_open=lambda: False,
        url=releases.url + "/latest",
    )
    made.started = []  # type: ignore[attr-defined]
    monkeypatch.setattr(
        update_service, "start_apart", lambda command, cwd: made.started.append(command)  # type: ignore[attr-defined]
    )
    made.quit = lambda: made.started.append(["quit"])  # type: ignore[attr-defined]
    return made


def test_a_newer_version_is_found_without_telling_who_asks(
    updater: Updater, releases: Releases, tmp_path: Path
) -> None:
    releases.publish(NEW, _archive(tmp_path))
    updater.check()
    status = updater.status()
    assert (status.state, status.latest_version, status.notes) == ("available", NEW, "Sửa lỗi.")
    assert releases.agents == {"ExamGuard"}


@pytest.mark.parametrize("version", ["1.0.0", "0.9.9", "nonsense"])
def test_the_same_or_an_older_version_is_not_offered(
    updater: Updater, releases: Releases, tmp_path: Path, version: str
) -> None:
    releases.publish(version, _archive(tmp_path))
    updater.check()
    assert updater.status().state == "current"


def test_version_numbers_are_compared_as_numbers() -> None:
    assert update_service.read_version("v1.10.0") > update_service.read_version("1.9.9")  # type: ignore[operator]


def test_without_internet_the_app_goes_on(updater: Updater, releases: Releases) -> None:
    releases.http.shutdown()
    releases.http.server_close()
    updater.check()
    assert updater.status().state == "unreachable"


def test_nothing_is_asked_or_installed_while_a_room_is_open(
    updater: Updater, releases: Releases, tmp_path: Path
) -> None:
    releases.publish(NEW, _archive(tmp_path))
    updater.check()
    asked = len(releases.asked)
    updater.exam_open = lambda: True
    updater.check()
    updater.install()
    assert len(releases.asked) == asked
    assert updater.status().state == "available"
    assert not updater.started  # type: ignore[attr-defined]


def test_a_room_opened_during_the_download_stops_the_update(
    updater: Updater, releases: Releases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    releases.publish(NEW, _archive(tmp_path))
    updater.check()

    def opened_meanwhile(program: Path) -> str:
        updater.exam_open = lambda: True
        return NEW

    monkeypatch.setattr(update_service, "says_its_version", opened_meanwhile)
    updater.install()
    assert not updater.started  # type: ignore[attr-defined]
    assert "phòng" in (updater.status().message or "")


@pytest.mark.parametrize("fault", ["digest", "host", "no digest", "other version", "no program"])
def test_a_download_that_is_not_what_was_published_is_thrown_away(
    updater: Updater, releases: Releases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    archive = _archive(tmp_path)
    if fault == "no program":
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zf:
            zf.writestr("readme.txt", "x")
        archive = out.getvalue()
    digest = {"digest": "sha256:" + "0" * 64, "no digest": "md5:1"}.get(fault)
    releases.publish(NEW, archive, digest=digest, host="http://example.invalid" if fault == "host" else None)
    if fault == "other version":
        monkeypatch.setattr(update_service, "says_its_version", lambda program: "8.0.0")
    updater.check()
    updater.install()
    assert not updater.started  # type: ignore[attr-defined]
    assert updater.status().state in {"failed", "current"}
    assert not (updater.data_dir / "updates" / NEW).exists()
    assert not any("example.invalid" in path for path in releases.asked)


@pytest.mark.parametrize("layout", ["mac", "windows"])
def test_the_new_version_takes_the_place_of_the_old_and_data_stays(
    updater: Updater, releases: Releases, tmp_path: Path, layout: str
) -> None:
    extra = {"ExamGuardData/bai-lam.txt": "đè", "huong-dan.txt": "mới"} if layout == "windows" else {}
    releases.publish(NEW, _archive(tmp_path, layout, extra))
    updater.check()
    updater.install()
    (helper, quit_app) = updater.started  # type: ignore[attr-defined]
    assert quit_app == ["quit"]
    assert helper[-2] == "--finish-update"

    started: list[list[str]] = []
    assert program_swap.finish_update(Path(helper[-1]), start=lambda command, cwd: started.append(command)) == 0
    home = updater.data_dir.parent
    assert _code(home, layout).read_text(encoding="utf-8") == "new"
    if layout == "windows":
        assert (home / "huong-dan.txt").read_text(encoding="utf-8") == "mới"
    assert (updater.data_dir / "bai-lam.txt").read_text(encoding="utf-8") == "bài làm"
    assert len(started) == 1 and str(updater.program) in started[0]

    after = Updater(current=NEW, data_dir=updater.data_dir, program=updater.program, exam_open=lambda: False)
    assert after.status().installed == "ok"
    after.clean_up()
    assert sorted(p.name for p in home.iterdir() if p.name.startswith(".")) == []
    assert not (updater.data_dir / "updates").exists()


@pytest.mark.parametrize("layout", ["mac", "windows"])
@pytest.mark.parametrize("step", range(4))
def test_when_a_file_cannot_be_replaced_the_old_version_comes_back(
    updater: Updater, releases: Releases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: str, step: int
) -> None:
    releases.publish(NEW, _archive(tmp_path, layout))
    updater.check()
    updater.install()
    plan = Path(updater.started[0][-1])  # type: ignore[attr-defined]
    real, calls = program_swap.move, 0

    def in_use(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == step + 1:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(program_swap, "move", in_use)
    moves = 2 if layout == "mac" else 4
    started: list[list[str]] = []
    done = program_swap.finish_update(plan, start=lambda command, cwd: started.append(command))
    home = updater.data_dir.parent
    assert done == (1 if step < moves else 0)
    assert _code(home, layout).read_text(encoding="utf-8") == ("old" if step < moves else "new")
    assert updater.program is not None and updater.program.exists()
    assert len(started) == 1  # the teacher gets the old app back
    after = Updater(current="1.0.0", data_dir=updater.data_dir, program=updater.program, exam_open=lambda: False)
    assert after.status().installed == ("failed" if step < moves else "ok")


@pytest.mark.parametrize("blocked", [False, True])
def test_the_old_files_of_1_0_0_go_away_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blocked: bool
) -> None:
    """1.0.0 for Windows was the server itself, with its files in _internal. Now ExamGuard.exe is the window."""
    home, staged = tmp_path / "home", tmp_path / "files"
    for folder in (home / "_internal", staged / "examguard-server"):
        folder.mkdir(parents=True)
    (home / "_internal" / "base_library.zip").write_text("old", encoding="utf-8")
    (home / "ExamGuard.exe").write_text("old", encoding="utf-8")
    (staged / "ExamGuard.exe").write_text("new", encoding="utf-8")
    names = {name: name for name in ("ExamGuard.exe", "examguard-server")}
    if blocked:
        real = program_swap.move

        def in_use(source: Path, target: Path) -> None:
            if target == home / "examguard-server":
                raise PermissionError("in use")
            real(source, target)

        monkeypatch.setattr(program_swap, "move", in_use)
        with pytest.raises(PermissionError):
            program_swap.replace_program(staged, home, names)
    else:
        program_swap.replace_program(staged, home, names)
    assert (home / "ExamGuard.exe").read_text(encoding="utf-8") == ("old" if blocked else "new")
    assert (home / "_internal" / "base_library.zip").exists() is blocked
    assert (home / "examguard-server").exists() is not blocked


def test_a_folder_of_the_teacher_with_that_name_stays(tmp_path: Path) -> None:
    home, staged = tmp_path / "home", tmp_path / "files"
    (home / "_internal").mkdir(parents=True)
    (home / "_internal" / "de-thi.docx").write_text("đề", encoding="utf-8")
    staged.mkdir()
    (staged / "ExamGuard.exe").write_text("new", encoding="utf-8")
    program_swap.replace_program(staged, home, {"ExamGuard.exe": "ExamGuard.exe"})
    assert (home / "_internal" / "de-thi.docx").exists()


def test_the_swap_waits_until_the_window_is_gone() -> None:
    window = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        assert program_swap._still_runs(window.pid)
    finally:
        window.communicate(b"\n", timeout=30)
    assert not program_swap._still_runs(window.pid)


def test_a_server_that_does_not_stop_is_left_alone(
    updater: Updater, releases: Releases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    releases.publish(NEW, _archive(tmp_path))
    updater.check()
    updater.install()
    monkeypatch.setattr(program_swap, "STOP_WAIT_S", 0.2)
    lock = claim_data_dir(updater.data_dir)
    assert lock is not None
    started: list[list[str]] = []
    with lock:
        plan = Path(updater.started[0][-1])  # type: ignore[attr-defined]
        assert program_swap.finish_update(plan, start=lambda command, cwd: started.append(command)) == 1
    assert started == []
    assert _code(updater.data_dir.parent, "mac").read_text(encoding="utf-8") == "old"


# ---------------------------------------------------------------- the teacher's switch


def test_only_the_teacher_can_see_and_start_updates(room: Room) -> None:
    client = room.client
    assert client.get("/api/v1/system/update").status_code in {401, 403}
    got: dict[str, Any] = client.get("/api/v1/system/update", headers=room.headers).json()
    assert got["can_install"] is False  # run from source here
    assert got["auto_check"] is True
    off = client.put("/api/v1/system/update", headers=room.headers, json={"auto_check": False})
    assert off.json()["auto_check"] is False
    assert client.get("/api/v1/system/update", headers=room.headers).json()["auto_check"] is False
    # An exam is open in this room.
    for action in ("check", "install"):
        refused = client.post(f"/api/v1/system/update/{action}", headers=room.headers)
        assert refused.status_code == 409
        assert "buổi thi" in refused.json()["detail"]


def test_phones_cannot_reach_the_update_switch() -> None:
    from app.student_app import STUDENT_ROUTES

    assert not any("update" in path for _, path in STUDENT_ROUTES)


def test_every_file_names_the_same_version() -> None:
    root = Path(__file__).resolve().parents[2]
    places = {
        "desktop/launcher.py": r'APP_RELEASE_VERSION = "([^"]+)"',
        "backend/app/core/config.py": r'app_version: str = "([^"]+)"',
        "backend/pyproject.toml": r'(?m)^version = "([^"]+)"',
        "frontend/package.json": r'"version": "([^"]+)"',
        "desktop/tauri/tauri.conf.json": r'"version": "([^"]+)"',
        "desktop/tauri/Cargo.toml": r'(?m)^version = "([^"]+)"',
        "desktop/tauri/Cargo.lock": r'name = "examguard"\nversion = "([^"]+)"',
        "tools/build_portable.ps1": r'\$Version = "([^"]+)"',
    }
    found = {p: re.search(rx, (root / p).read_text(encoding="utf-8")) for p, rx in places.items()}
    assert len({m[1] for m in found.values() if m}) == 1 and all(found.values()), found


def test_the_new_program_starts_while_the_server_waits_on_its_input() -> None:
    """On Windows a program given the pipe the server is reading from hangs before its first line."""
    server = f"""
import os, subprocess, sys, threading, time
from pathlib import Path
from app.services.update_service import says_its_version

run = subprocess.run
new_program = [sys.executable, "-c", "print('ExamGuard {NEW}')"]
subprocess.run = lambda _command, **how: run(new_program, **how)
threading.Thread(target=sys.stdin.read, daemon=True).start()
time.sleep(0.5)
print(says_its_version(Path("ExamGuard.exe")), flush=True)
os._exit(0)
"""
    with subprocess.Popen(
        [sys.executable, "-c", server],
        cwd=Path(__file__).resolve().parents[1],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as running:
        try:
            assert running.wait(timeout=20) == 0
            assert running.stdout is not None and running.stdout.read().strip() == NEW
        finally:
            running.kill()
