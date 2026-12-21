"""Windows/Desktop Portable launcher for ExamGuard Local Server lifecycle."""

from __future__ import annotations

import argparse
import os
import re
import secrets
import signal
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING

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

APP_RELEASE_VERSION = "0.1.1"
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


def find_available_port(preferred_port: int = 8000, host: str = "0.0.0.0") -> int:
    """Return preferred_port if free, otherwise bind port 0 to get an available ephemeral port."""
    for candidate in (preferred_port, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if os.name == "posix":
                # Connections left over from a crash must not push the restarted server to a new port: every
                # phone would lose it. This flag also allows sharing a port in use, so ask first whether it is.
                # Windows does not need it: there the plain bind already succeeds after a crash.
                if candidate and _something_listens_on(candidate):
                    continue
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, candidate))
                return int(sock.getsockname()[1])
            except OSError:
                continue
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


def claim_data_dir(data_dir: Path) -> IO[bytes] | None:
    """Lock the data folder for this process, or return None when another ExamGuard is using it.

    Keep the returned file open: the system releases the lock when the process ends, even after a crash.
    """
    lock_file = (data_dir / "server.lock").open("a+b")
    try:
        if sys.platform == "win32":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        lock_file.close()
        return None
    return lock_file


def _show_running_server(data_dir: Path, open_browser: bool) -> None:
    try:
        port = int((data_dir / "server.port").read_text(encoding="ascii"))
    except (OSError, ValueError):
        print("ExamGuard đang chạy trên thư mục dữ liệu này.")
        return
    url = f"http://127.0.0.1:{port}/"
    print(f"ExamGuard đang chạy sẵn tại {url}")
    if open_browser:
        webbrowser.open(url)


def run_safe_migrations(settings: Settings) -> None:
    """Upgrade the database, backing it up first when the schema changes."""
    _ensure_backend_on_path()
    from app.db.migrate import upgrade_to_head

    upgrade_to_head(settings)


def launch_server(
    data_dir: Path | None = None,
    port: int = 8000,
    open_browser: bool = True,
    host: str = "0.0.0.0",
    app_key: str | None = None,
) -> None:
    paths = _ensure_backend_on_path()
    from app.core.config import Settings
    from app.main import create_app

    resolved_data = (data_dir or paths.default_data_dir).resolve()
    chosen_port = find_available_port(preferred_port=port, host=host)

    settings = Settings(
        data_dir=resolved_data,
        host=host,
        port=chosen_port,
        static_dir=paths.static_dir,
    )
    settings.ensure_data_dirs()
    # A second server on the same data would pause the running exam and break the one-writer rule.
    lock_file = claim_data_dir(resolved_data)
    if lock_file is None:
        _show_running_server(resolved_data, open_browser)
        return
    with lock_file:
        (resolved_data / "server.port").write_text(str(chosen_port), encoding="ascii")
        allow_many_open_files()
        run_safe_migrations(settings)
        key = app_key or secrets.token_hex(32)
        _serve(create_app(settings, app_key=key), host, chosen_port, resolved_data, open_browser, key)


def _serve(
    app: FastAPI, host: str, chosen_port: int, data_dir: Path, open_browser: bool, app_key: str
) -> None:
    config = uvicorn.Config(
        app,
        host=host,
        port=chosen_port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)

    def _shutdown_handler(_signum: int, _frame: object) -> None:
        server.should_exit = True

    signal.signal(signal.SIGINT, _shutdown_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _shutdown_handler)

    if open_browser:

        def _open_when_ready() -> None:
            for _ in range(40):
                if server.started:
                    webbrowser.open(f"http://127.0.0.1:{chosen_port}/#app-key={app_key}")
                    return
                time.sleep(0.15)

        threading.Thread(target=_open_when_ready, daemon=True).start()

    print(
        f"ExamGuard {APP_RELEASE_VERSION} đang chạy tại http://127.0.0.1:{chosen_port}/ "
        f"(Dữ liệu: {data_dir}) — Ctrl+C để dừng an toàn."
    )
    server.run()


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ExamGuard Portable Local Server Launcher")
    parser.add_argument("--data-dir", type=Path, default=None, help="Thư mục lưu dữ liệu ExamGuardData")
    parser.add_argument("--host", type=str, default=os.getenv("EXAMGUARD_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("EXAMGUARD_PORT", "8000")))
    parser.add_argument("--no-browser", action="store_true", help="Không tự mở trình duyệt")
    parser.add_argument("--version", action="store_true", help="Hiển thị phiên bản và thoát")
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

    app_key = None
    if args.app:
        app_key = read_app_key(sys.stdin)
        if app_key is None:
            print("[LỖI KHỞI ĐỘNG] Khóa phiên không hợp lệ.", file=sys.stderr)
            return 2
    try:
        launch_server(
            data_dir=args.data_dir,
            port=args.port,
            open_browser=not args.no_browser and not args.app,
            host=args.host,
            app_key=app_key,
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
