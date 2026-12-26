"""Put a new version of ExamGuard in the place of the old one.

Run by the new version itself (``--finish-update``) after the old one has quit: a program cannot replace its own
files on Windows. ExamGuardData is never touched. Whatever goes wrong, the old files come back.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from app.launcher.data_dir_lock import claim_data_dir

DATA_FOLDER = "ExamGuardData"
RESULT_FILE = "result.json"
ASIDE = ".examguard-old"
ARRIVING = ".examguard-new"
# ExamGuard 1.0.0 for Windows kept its files here. Nothing uses them after the update.
RETIRED = "_internal"
STOP_WAIT_S = 120.0
# Windows may keep a file for a moment after its program ended, and virus scanners look at new files.
MOVE_WAIT_S = 20.0


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def move(source: Path, target: Path) -> None:
    give_up = time.monotonic() + (MOVE_WAIT_S if sys.platform == "win32" else 0)
    while True:
        try:
            source.rename(target)
            return
        except PermissionError:
            if time.monotonic() >= give_up:
                raise
            time.sleep(0.5)


def replace_program(staged: Path, home: Path, names: dict[str, str]) -> None:
    """Each ``staged/<key>`` becomes ``home/<value>``. All of them, or none."""
    aside, arriving = home / ASIDE, home / ARRIVING
    for folder in (aside, arriving):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
    # The slow part comes first, away from the program: a power cut here changes nothing.
    for name in names:
        source = staged / name
        if source.is_dir():
            shutil.copytree(source, arriving / name, symlinks=True)
        else:
            shutil.copy2(source, arriving / name)
    done: list[str] = []
    try:
        # Only a folder PyInstaller made, never one of the teacher's own.
        if RETIRED not in names and (home / RETIRED / "base_library.zip").is_file():
            move(home / RETIRED, aside / RETIRED)
            done.append(RETIRED)
        for name, wanted in names.items():
            if (home / wanted).exists():
                move(home / wanted, aside / wanted)
            done.append(wanted)
            move(arriving / name, home / wanted)
    except OSError:
        for wanted in reversed(done):
            _remove(home / wanted)
            if (aside / wanted).exists():
                move(aside / wanted, home / wanted)
        raise
    finally:
        shutil.rmtree(arriving, ignore_errors=True)


def start_apart(command: list[str], cwd: Path) -> None:
    """Start a program that lives on after this one."""
    # Without this PyInstaller takes the new program for a part of this one.
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    if sys.platform == "win32":
        # A window of its own, with its own output: the server on Windows is a console program.
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NEW_CONSOLE
        subprocess.Popen(command, cwd=cwd, env=env, creationflags=flags)
        return
    nowhere = subprocess.DEVNULL
    subprocess.Popen(
        command, cwd=cwd, env=env, stdin=nowhere, stdout=nowhere, stderr=nowhere, start_new_session=True
    )


def _still_runs(pid: int) -> bool:
    if pid <= 1:
        return False
    if sys.platform == "win32":  # os.kill would end the program there
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        process = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not process:
            return False
        try:
            return bool(kernel32.WaitForSingleObject(process, 0) == 0x102)  # WAIT_TIMEOUT: not ended yet
        finally:
            kernel32.CloseHandle(process)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def finish_update(plan_file: Path, start: Callable[[list[str], Path], None] = start_apart) -> int:
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    home, data_dir = Path(plan["home"]), Path(plan["data_dir"])
    print("ExamGuard đang thay bản mới rồi tự mở lại. Đừng tắt cửa sổ này.", flush=True)
    give_up = time.monotonic() + STOP_WAIT_S
    lock = None
    while time.monotonic() < give_up:
        if not _still_runs(int(plan["app_pid"])):
            lock = claim_data_dir(data_dir)
            if lock is not None:
                break
        time.sleep(0.2)
    if lock is None:
        return 1  # the old version still runs: leave it alone
    result = {"version": plan["version"], "ok": True}
    with lock:  # nobody can open the app on this data meanwhile
        try:
            replace_program(plan_file.parent / "files", home, plan["names"])
        except OSError as exc:
            result |= {"ok": False, "error": type(exc).__name__}
        with contextlib.suppress(OSError):
            (data_dir / "updates" / RESULT_FILE).write_text(json.dumps(result), encoding="utf-8")
    start(plan["start"], home)
    return 0 if result["ok"] else 1
