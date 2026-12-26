"""Newer versions of ExamGuard from its GitHub releases. Optional: no part of an exam needs it.

Asked once when the app opens, never while a room is open. The teacher starts the download. A file is used only
when its SHA-256 is the one GitHub publishes for it and the program inside says the version that was promised.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.launcher.program_swap import ARRIVING, ASIDE, DATA_FOLDER, RESULT_FILE, start_apart
from pydantic import BaseModel

logger = logging.getLogger("examguard.update")

REPOSITORY = "nglongvu1812/ExamGuard"
LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
DOWNLOADS_URL = f"https://github.com/{REPOSITORY}/releases/download/"
ASSET_SUFFIX = {"win32": "-win64-portable.zip", "darwin": "-macos-intel.zip"}
MAX_DOWNLOAD = 600 * 1024 * 1024
SPACE_FACTOR = 8  # the archive, its files, the copy on its way in and the old version side by side

ROOM_OPEN = "Đang có phòng thi mở nên app chưa cập nhật. Hãy cập nhật sau buổi thi."
State = Literal["idle", "checking", "current", "available", "unreachable", "downloading", "installing", "failed"]


class UpdateStatus(BaseModel):
    current_version: str
    can_install: bool
    auto_check: bool
    state: State
    latest_version: str | None = None
    notes: str = ""
    size_bytes: int = 0
    downloaded_bytes: int = 0
    message: str | None = None
    # How the last update ended, told once by the version that started after it.
    installed: Literal["ok", "failed"] | None = None


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    size: int
    sha256: str


class UpdateProblem(Exception):
    """The text is shown to the teacher."""


def read_version(text: str) -> tuple[int, int, int] | None:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return None if m is None else (int(m[1]), int(m[2]), int(m[3]))


def running_program() -> Path | None:
    """ExamGuard.app or ExamGuard.exe, None when run from source."""
    if not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        return next((p for p in exe.parents if p.suffix == ".app"), None)
    # On Windows this is the server in examguard-server, and the program the teacher opens is one folder up.
    if sys.platform == "win32" and exe.parent.name == "examguard-server":
        return exe.parent.parent / "ExamGuard.exe"
    return None


def _release_source() -> str:
    """Tests of the built app bring their own releases, from this machine only."""
    own = os.environ.get("EXAMGUARD_UPDATE_URL", "")
    return own if re.match(r"http://127\.0\.0\.1:\d+/", own) else LATEST_URL


def _open(url: str, timeout: float) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "ExamGuard", "Accept": "application/json, */*"})
    context = ssl.create_default_context()
    system_certificates = Path("/etc/ssl/cert.pem")
    if sys.platform == "darwin" and system_certificates.is_file():
        context.load_verify_locations(system_certificates)  # the Python in the app brings none of its own
    return urllib.request.urlopen(request, timeout=timeout, context=context)  # noqa: S310  # https, or this machine


def _new_name(program: Path) -> str:
    """The teacher may have renamed the program; in the archive it has its own name."""
    return "ExamGuard.app" if program.suffix == ".app" else "ExamGuard.exe"


def _server_inside(program: Path) -> Path:
    """What answers ``--version`` and ``--finish-update``. ExamGuard.exe passes both on to its server."""
    if program.suffix == ".app":
        return program / "Contents" / "Resources" / "examguard-server" / "examguard-server"
    return program


def says_its_version(program: Path) -> str | None:
    """Run the new program once: a file for another kind of computer fails here, not after the swap."""
    try:
        done = subprocess.run(
            [str(_server_inside(program)), "--version"],
            # The server waits for the app on its own stdin. On Windows a program given the same one never starts.
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=180,
            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.fullmatch(rb"ExamGuard (\S+)\s*", done.stdout)
    return m[1].decode() if m and done.returncode == 0 else None


def _unpack(archive: Path, folder: Path) -> None:
    folder.mkdir(parents=True)
    if sys.platform == "darwin":
        # zipfile forgets which files are programs or links, and the app does not start without them.
        subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive), str(folder)], check=True, capture_output=True)
        return
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(folder)


class Updater:
    def __init__(
        self,
        *,
        current: str,
        data_dir: Path,
        program: Path | None,
        exam_open: Callable[[], bool],
        auto_check: Callable[[], bool] = lambda: True,
        url: str | None = None,
    ) -> None:
        self.current = current
        self.data_dir = data_dir
        self.program = program
        self.exam_open = exam_open
        self.auto_check = auto_check
        self.url = url or _release_source()
        self.downloads = DOWNLOADS_URL if self.url == LATEST_URL else self.url.rsplit("/", 1)[0] + "/"
        self.quit: Callable[[], None] = lambda: None
        # The window is another program, and it has to be gone before the new one opens.
        self.app_pid = 0
        self.release: Release | None = None
        self.state: State = "idle"
        self.message: str | None = None
        self.downloaded = 0
        self.installed = self._last_result()
        self._one_at_a_time = threading.Lock()

    @property
    def folder(self) -> Path:
        return self.data_dir / "updates"

    def _last_result(self) -> Literal["ok", "failed"] | None:
        try:
            ok = json.loads((self.folder / RESULT_FILE).read_text(encoding="utf-8"))["ok"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return "ok" if ok is True else "failed"

    def status(self) -> UpdateStatus:
        release = self.release
        return UpdateStatus(
            current_version=self.current,
            can_install=self.program is not None,
            auto_check=self.auto_check(),
            state=self.state,
            latest_version=release.version if release else None,
            notes=release.notes if release else "",
            size_bytes=release.size if release else 0,
            downloaded_bytes=self.downloaded,
            message=self.message,
            installed=self.installed,
        )

    def clean_up(self) -> None:
        """This version has started, so what is left of the update can go."""
        shutil.rmtree(self.folder, ignore_errors=True)
        if self.program is not None:
            for name in (ASIDE, ARRIVING):
                shutil.rmtree(self.program.parent / name, ignore_errors=True)

    def after_start(self) -> None:
        def work() -> None:
            self.clean_up()
            if self.program is not None and self.auto_check():
                self.check()

        threading.Thread(target=work, daemon=True, name="update-check").start()

    # -------------------------------------------------------------- asking

    def check(self) -> None:
        if self.exam_open() or not self._one_at_a_time.acquire(blocking=False):
            return
        try:
            self.state, self.message = "checking", None
            self.release = self._newer_release()
            self.state = "available" if self.release else "current"
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            # No Internet is the normal case in a classroom, not an error.
            self.release, self.state = None, "unreachable"
        finally:
            self._one_at_a_time.release()

    def _newer_release(self) -> Release | None:
        with _open(self.url, timeout=10) as answer:
            found = json.loads(answer.read(2_000_000))
        version, mine = read_version(str(found["tag_name"])), read_version(self.current)
        if version is None or mine is None or version <= mine:
            return None
        suffix = ASSET_SUFFIX.get(sys.platform, "-win64-portable.zip")
        for asset in found["assets"]:
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(asset.get("digest")))
            size = int(asset["size"])
            url = str(asset["browser_download_url"])
            if str(asset["name"]).endswith(suffix) and digest and 0 < size <= MAX_DOWNLOAD:
                if not url.startswith(self.downloads):
                    logger.warning("Release file is kept somewhere else, ignored")
                    continue
                name = ".".join(map(str, version))
                return Release(name, str(found.get("body") or "")[:4000], url, size, digest[1])
        return None

    # -------------------------------------------------------------- installing

    def install(self) -> None:
        release, program = self.release, self.program
        if release is None or program is None or self.exam_open():
            return
        if not self._one_at_a_time.acquire(blocking=False):
            return
        work = self.folder / release.version
        try:
            self.state, self.message, self.downloaded, self.installed = "downloading", None, 0, None
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(self.folder).free < release.size * SPACE_FACTOR:
                raise UpdateProblem("Ổ đĩa không còn đủ chỗ trống để cập nhật.")
            work.mkdir()
            archive = work / "download.zip"
            self._download(release, archive)
            self.state = "installing"
            _unpack(archive, work / "files")
            archive.unlink()
            plan = self._plan(release, program, work)
            if self.exam_open():
                raise UpdateProblem(ROOM_OPEN)
            helper = _server_inside(work / "files" / _new_name(program))
            start_apart([str(helper), "--finish-update", str(plan)], program.parent)
            self.quit()
        except UpdateProblem as exc:
            self._give_up(work, str(exc))
        except (OSError, subprocess.SubprocessError, zipfile.BadZipFile):
            logger.exception("Update failed")
            self._give_up(work, "Chưa tải hoặc mở được bản mới. Bản đang dùng vẫn nguyên, thầy/cô thử lại sau.")
        finally:
            self._one_at_a_time.release()

    def _give_up(self, work: Path, message: str) -> None:
        shutil.rmtree(work, ignore_errors=True)
        self.state, self.message = "failed", message

    def _download(self, release: Release, archive: Path) -> None:
        digest = hashlib.sha256()
        with _open(release.url, timeout=30) as answer, archive.open("wb") as out:
            while chunk := answer.read(1 << 20):
                self.downloaded += len(chunk)
                if self.exam_open():
                    raise UpdateProblem(ROOM_OPEN)
                if self.downloaded > release.size:
                    break
                digest.update(chunk)
                out.write(chunk)
        if self.downloaded != release.size or digest.hexdigest() != release.sha256:
            raise UpdateProblem("Tệp tải về không khớp với tệp đã phát hành nên app đã bỏ. Thầy/cô thử lại sau.")

    def _plan(self, release: Release, program: Path, work: Path) -> Path:
        files = work / "files"
        new_name = _new_name(program)
        if not (files / new_name).exists() or says_its_version(files / new_name) != release.version:
            raise UpdateProblem("Bản mới không chạy được trên máy này. Bản đang dùng vẫn nguyên.")
        if program.suffix == ".app":
            names, start = {new_name: program.name}, ["/usr/bin/open", str(program)]
        else:
            names = {p.name: p.name for p in files.iterdir() if p.name != DATA_FOLDER}
            start = [str(program.with_name(new_name))]
        plan = work / "plan.json"
        plan.write_text(
            json.dumps(
                {
                    "version": release.version,
                    "home": str(program.parent),
                    "data_dir": str(self.data_dir),
                    "names": names,
                    "start": start,
                    "app_pid": self.app_pid,
                }
            ),
            encoding="utf-8",
        )
        return plan

    def in_background(self, action: Callable[[], None]) -> None:
        threading.Thread(target=action, daemon=True, name="update").start()


def updater_for(settings: Any, session_factory: Callable[[], Any]) -> Updater:
    from app.db.models import SystemMetadata
    from app.services.exam_service import has_open_exam

    def exam_open() -> bool:
        with session_factory() as db:
            return has_open_exam(db)

    def auto_check() -> bool:
        with contextlib.suppress(Exception), session_factory() as db:
            row = db.get(SystemMetadata, AUTO_CHECK_KEY)
            return row is None or row.value != "off"
        return False

    return Updater(
        current=settings.app_version,
        data_dir=settings.data_dir,
        program=running_program(),
        exam_open=exam_open,
        auto_check=auto_check,
    )


AUTO_CHECK_KEY = "update_auto_check"
