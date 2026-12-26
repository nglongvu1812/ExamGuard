"""Windows/Desktop Portable launcher for ExamGuard Local Server lifecycle."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

import uvicorn
from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

if TYPE_CHECKING:
    from app.core.config import Settings
    from fastapi import FastAPI

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

APP_RELEASE_VERSION = "1.0.0"
DEFAULT_STUDENT_PORT = 8000
DEFAULT_ADMIN_PORT = 8001
STUDENT_PORT_FILE = "student.port"
PORT_RETRY_S = 2.0
MIN_OPEN_FILES = 4096


@dataclass(frozen=True)
class BundlePaths:
    resource_root: Path
    backend_dir: Path
    static_dir: Path
    default_data_dir: Path


def resolve_bundle_paths() -> BundlePaths:
    """Resolve bundled assets and portable writable ExamGuardData for source vs frozen EXE."""
    is_frozen = bool(getattr(sys, "frozen", False))
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen and isinstance(meipass, str):
        bundle_root = Path(meipass).resolve()
        exe_parent = Path(sys.executable).resolve().parent
        return BundlePaths(
            resource_root=bundle_root,
            backend_dir=bundle_root,
            static_dir=bundle_root / "frontend" / "dist",
            default_data_dir=exe_parent / "ExamGuardData",
        )

    repo_root = Path(__file__).resolve().parents[1]
    return BundlePaths(
        resource_root=repo_root,
        backend_dir=repo_root / "backend",
        static_dir=repo_root / "frontend" / "dist",
        default_data_dir=repo_root / "ExamGuardData",
    )


def _ensure_backend_on_path(paths: BundlePaths | None = None) -> BundlePaths:
    resolved = paths or resolve_bundle_paths()
    backend_str = str(resolved.backend_dir)
    if backend_str not in sys.path:
        sys.path.insert(0, backend_str)
    return resolved


def _something_listens_on(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def bind_port(host: str, port: int) -> socket.socket | None:
    """Bind ``port`` (0 = any free one) and return the socket, or None when it is taken."""
    # Both systems can let two programs share a port: Windows when one of them took only 127.0.0.1, the
    # others because of the flag below. So ask first whether it is in use.
    if port and _something_listens_on(port):
        return None
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "posix":
        # Connections left over from a crash must not push the restarted server to a new port: every
        # phone would lose it. Windows does not need it: there the plain bind already succeeds after a crash.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
    except OSError:
        sock.close()
        return None
    return sock


def find_available_port(preferred_port: int = 8000, host: str = "0.0.0.0") -> int:
    """Return preferred_port if free, otherwise an available ephemeral port."""
    for candidate in (preferred_port, 0):
        sock = bind_port(host, candidate)
        if sock is not None:
            with sock:
                return int(sock.getsockname()[1])
    raise RuntimeError("Không tìm thấy cổng mạng khả dụng cho máy chủ ExamGuard.")


def allow_many_open_files() -> None:
    """macOS gives an app opened from Finder 256 files; a whole class loading the page at once needs more."""
    if sys.platform == "win32":
        return
    import resource

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    wanted = MIN_OPEN_FILES if hard == resource.RLIM_INFINITY else min(MIN_OPEN_FILES, hard)
    if soft != resource.RLIM_INFINITY and soft < wanted:
        resource.setrlimit(resource.RLIMIT_NOFILE, (wanted, hard))


def run_safe_migrations(settings: Settings) -> None:
    """Upgrade the database, backing it up first when the schema changes."""
    _ensure_backend_on_path()
    from app.db.migrate import upgrade_to_head

    upgrade_to_head(settings)


def remembered_student_port(data_dir: Path) -> int:
    try:
        port = int((data_dir / STUDENT_PORT_FILE).read_text(encoding="ascii"))
    except (OSError, ValueError):
        return DEFAULT_STUDENT_PORT
    return port if 0 < port < 65536 else DEFAULT_STUDENT_PORT


def has_unfinished_exam(db_path: Path) -> bool:
    """Phones of an exam still in progress know the student port by heart."""
    try:
        with sqlite3.connect(db_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM exams WHERE status IN ('WAITING', 'RUNNING') AND archived_at IS NULL LIMIT 1"
            ).fetchone()
    except sqlite3.Error:
        return False
    return row is not None


def claim_student_socket(
    host: str, wanted: int, exam_open: bool, stop: threading.Event, emit: Callable[[dict[str, Any]], None]
) -> socket.socket | None:
    """The remembered port, or another one when no exam needs it. Waits (never moves) during an exam."""
    while not stop.is_set():
        sock = bind_port(host, wanted)
        if sock is None and not exam_open:
            sock = bind_port(host, 0)
        if sock is not None:
            return sock
        emit({"event": "waiting_for_port", "port": wanted})
        stop.wait(PORT_RETRY_S)
    return None


class BusyReporter:
    """Tell the app when a room opens or the last exam ends, and keep the laptop awake meanwhile."""

    def __init__(self, emit: Callable[[dict[str, Any]], None], keep_awake: Any) -> None:
        self._emit = emit
        self._keep_awake = keep_awake
        self._last: bool | None = None

    def __call__(self, busy: bool) -> None:
        if busy == self._last:
            return
        self._last = busy
        self._emit({"event": "busy", "busy": busy})  # first: the app must know even if keep-awake fails
        try:
            self._keep_awake.set(busy)
        except (OSError, subprocess.SubprocessError):
            logging.getLogger("examguard.app").exception("Keep-awake failed")


def launch_server(
    data_dir: Path | None = None,
    student_port: int | None = None,
    open_browser: bool = True,
    host: str = "0.0.0.0",
    app_key: str | None = None,
    admin_port: int | None = None,
) -> None:
    """Run the admin port (127.0.0.1) and the student port (``host``) until stopped.

    With ``app_key`` (the ExamGuard app runs us) stdout carries only JSON events and closing stdin stops us.
    """
    paths = _ensure_backend_on_path()
    from app.core.config import Settings
    from app.launcher.data_dir_lock import claim_data_dir
    from app.main import create_app
    from app.services.keep_awake import KeepAwake
    from app.student_app import create_student_app

    app_mode = app_key is not None

    def emit(event: dict[str, Any]) -> None:
        if app_mode:
            print(json.dumps(event), flush=True)
        elif event["event"] == "waiting_for_port":
            print(
                f"Cổng {event['port']} đang bị chương trình khác dùng. Học sinh đang làm bài cần đúng cổng này "
                "nên ExamGuard sẽ chờ. Hãy tắt chương trình đó.",
                flush=True,
            )

    resolved_data = (data_dir or paths.default_data_dir).resolve()
    settings = Settings(data_dir=resolved_data, host=host, static_dir=paths.static_dir)
    settings.ensure_data_dirs()
    # A second server on the same data would pause the running exam and break the one-writer rule.
    lock_file = claim_data_dir(resolved_data)
    if lock_file is None:
        emit({"event": "data_dir_in_use"})
        print(
            "ExamGuard đang chạy trên thư mục dữ liệu này. Hãy dùng cửa sổ ExamGuard đang mở, hoặc địa chỉ trang "
            "giáo viên in trong cửa sổ dòng lệnh đang chạy.",
            file=sys.stderr,
        )
        return
    with lock_file:
        allow_many_open_files()
        emit({"event": "starting"})  # a backup and upgrade of a big database may take a while
        run_safe_migrations(settings)
        stop = threading.Event()
        if app_mode:

            def stop_when_the_app_goes() -> None:
                sys.stdin.read()  # returns at EOF: the app closed our stdin, or died
                stop.set()

            threading.Thread(target=stop_when_the_app_goes, daemon=True).start()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda _signum, _frame: stop.set())

        wanted = remembered_student_port(resolved_data) if student_port is None else student_port
        student_sock = claim_student_socket(host, wanted, has_unfinished_exam(settings.db_path), stop, emit)
        if student_sock is None:
            return
        preferred_admin = admin_port if admin_port is not None else (0 if app_mode else DEFAULT_ADMIN_PORT)
        admin_sock = bind_port("127.0.0.1", preferred_admin) or bind_port("127.0.0.1", 0)
        if admin_sock is None:
            raise RuntimeError("Không tìm thấy cổng mạng khả dụng cho máy chủ ExamGuard.")
        chosen_student = int(student_sock.getsockname()[1])
        chosen_admin = int(admin_sock.getsockname()[1])
        (resolved_data / STUDENT_PORT_FILE).write_text(str(chosen_student), encoding="ascii")

        key = app_key or secrets.token_hex(32)
        admin = create_app(settings, app_key=key)
        admin.state.student_port = chosen_student
        admin.state.on_busy = BusyReporter(emit, KeepAwake())
        student = create_student_app(admin)

        def stop_for_update() -> None:
            if app_mode:
                emit({"event": "quit_for_update"})  # the app closes itself, and us with it
            else:
                stop.set()

        def on_ready() -> None:
            emit({"event": "ready", "admin_port": chosen_admin, "student_port": chosen_student})
            updater = admin.state.updater
            updater.quit = stop_for_update
            updater.app_pid = os.getppid() if app_mode else 0
            updater.after_start()
            if app_mode:
                return
            teacher_url = f"http://127.0.0.1:{chosen_admin}/#app-key={key}"
            # A closed browser tab can only be reopened with the key. Never write it to a file.
            shown = teacher_url if sys.stdout.isatty() else f"http://127.0.0.1:{chosen_admin}/"
            print(
                f"ExamGuard {APP_RELEASE_VERSION}: trang giáo viên {shown} — học sinh "
                f"vào cổng {chosen_student} (Dữ liệu: {resolved_data}). Ctrl+C để dừng an toàn.",
                flush=True,
            )
            if open_browser:
                webbrowser.open(teacher_url)

        if not asyncio.run(_serve_both(admin, student, admin_sock, student_sock, stop, on_ready)):
            raise RuntimeError("Máy chủ ExamGuard không khởi động được (xem nhật ký trong thư mục logs).")


async def _serve_both(
    admin_app: FastAPI,
    student_app: FastAPI,
    admin_sock: socket.socket,
    student_sock: socket.socket,
    stop: threading.Event,
    on_ready: Callable[[], None],
) -> bool:
    """Serve both ports in one loop; the student port opens only after the admin app has started up."""
    common: dict[str, Any] = {"log_level": "warning", "access_log": False, "timeout_graceful_shutdown": 5}
    admin = uvicorn.Server(uvicorn.Config(admin_app, **common))
    student = uvicorn.Server(uvicorn.Config(student_app, lifespan="off", **common))
    tasks = [asyncio.create_task(admin.serve(sockets=[admin_sock]))]
    ready = False

    async def until(started: Callable[[], bool]) -> bool:
        while not started() and not stop.is_set() and not any(t.done() for t in tasks):
            await asyncio.sleep(0.05)
        return started()

    if await until(lambda: admin.started):
        tasks.append(asyncio.create_task(student.serve(sockets=[student_sock])))
        if await until(lambda: student.started):
            ready = True
            on_ready()
    while not stop.is_set() and not any(t.done() for t in tasks):
        await asyncio.sleep(0.1)
    admin.should_exit = student.should_exit = True
    await asyncio.gather(*tasks)
    return ready or stop.is_set()


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ExamGuard Portable Local Server Launcher")
    parser.add_argument("--data-dir", type=Path, default=None, help="Thư mục lưu dữ liệu ExamGuardData")
    parser.add_argument("--host", type=str, default=os.getenv("EXAMGUARD_HOST", "0.0.0.0"))
    parser.add_argument(
        "--student-port", "--port", dest="student_port", type=int, default=None,
        help="Cổng cho điện thoại học sinh (mặc định: cổng lần trước, hoặc 8000)",
    )
    parser.add_argument("--admin-port", type=int, default=None, help="Cổng trang giáo viên trên máy này")
    parser.add_argument("--no-browser", action="store_true", help="Không tự mở trình duyệt")
    parser.add_argument("--version", action="store_true", help="Hiển thị phiên bản và thoát")
    parser.add_argument("--finish-update", type=Path, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--app", action="store_true", help="Chạy dưới app ExamGuard: đọc khóa phiên từ stdin")
    return parser


def read_app_key(stream: IO[str]) -> str | None:
    """The app writes its launch key (64 hex characters) as the first stdin line."""
    key = stream.readline().strip()
    return key if re.fullmatch(r"[0-9a-f]{64}", key) else None


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"ExamGuard {APP_RELEASE_VERSION}")
        return 0

    if args.finish_update:
        _ensure_backend_on_path()
        from app.launcher.program_swap import finish_update

        return finish_update(args.finish_update)

    app_key = None
    if args.app:
        app_key = read_app_key(sys.stdin)
        if app_key is None:
            print("[LỖI KHỞI ĐỘNG] Khóa phiên không hợp lệ.", file=sys.stderr)
            return 2
    try:
        launch_server(
            data_dir=args.data_dir,
            student_port=args.student_port,
            open_browser=not args.no_browser,
            host=args.host,
            app_key=app_key,
            admin_port=args.admin_port,
        )
    except PermissionError as exc:
        print(f"[LỖI QUYỀN GHI] {exc}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError, sqlite3.Error, SQLAlchemyError, CommandError) as exc:
        print(f"[LỖI KHỞI ĐỘNG] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
