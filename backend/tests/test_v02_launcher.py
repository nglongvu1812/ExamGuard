"""Starting the app: enough room for a whole class, and never an old student page."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(os.name != "posix", reason="macOS/Linux launcher")


def test_launcher_raises_the_open_file_limit() -> None:
    """macOS gives apps opened from Finder 256 files; one class loading the page at once needs more."""
    code = (
        "import resource as r; hard = r.getrlimit(r.RLIMIT_NOFILE)[1]; "
        "r.setrlimit(r.RLIMIT_NOFILE, (256, hard)); "
        "from desktop.launcher import allow_many_open_files as f; f(); "
        "print(r.getrlimit(r.RLIMIT_NOFILE)[0])"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert int(out.stdout) >= 4096


def test_student_page_is_rebuilt_when_its_source_changes(tmp_path: Path) -> None:
    app, tools = tmp_path / "app dir", tmp_path / "bin"
    for folder in (app / "backend/.venv/bin", app / "frontend/src", app / "frontend/dist", tools):
        folder.mkdir(parents=True)
    shutil.copy(ROOT / "ExamGuard.command", app)
    (app / "frontend/src/main.tsx").write_text("v1")
    (app / "frontend/dist/admin").mkdir()
    (app / "frontend/dist/admin/index.html").write_text("page left by v0.1.1")
    (app / "frontend/node_modules").mkdir()
    (app / "backend/requirements.lock.txt").write_text("")
    log = tmp_path / "log"

    def script(path: Path, body: str) -> None:
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    script(app / "backend/.venv/bin/python", f'case "$*" in *launcher.py*) echo start >> "{log}";; esac')
    script(tools / "npm", f'echo build >> "{log}"; mkdir -p dist/admin; echo new > dist/admin/index.html')
    (tools / "python3.12").symlink_to(sys.executable)
    env = {**os.environ, "PATH": f"{tools}:/usr/bin:/bin"}

    def start() -> list[str]:
        log.write_text("")
        subprocess.run(
            ["bash", str(app / "ExamGuard.command")], env=env, check=True, capture_output=True,
            stdin=subprocess.DEVNULL,
        )
        return log.read_text().split()

    assert start() == ["build", "start"]
    assert start() == ["start"]
    (app / "frontend/src/main.tsx").write_text("v2")
    assert start() == ["build", "start"]
