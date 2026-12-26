"""Try a real update on this computer: the built program fetches, checks and replaces itself.

    python tools/check_update.py <folder with the built program> <archive of a newer build>

The program is copied to a temporary folder first. Releases come from a small server on this machine.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

KEY = "e" * 64
MAC = sys.platform == "darwin"
# Stands for the app window: the new version waits until the parent of the server is gone.
WINDOW = [sys.executable, "-c", "import subprocess, sys; subprocess.call(sys.argv[1:])"]


def call(port: int, path: str, token: str = "", method: str = "GET") -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {"X-ExamGuard-App-Key": KEY}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/v1{path}", method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.loads(answer.read())


def main() -> int:
    source, archive = Path(sys.argv[1]), Path(sys.argv[2])
    version = re.search(r"-v(\d+\.\d+\.\d+)-", archive.name)[1]
    files: dict[str, bytes] = {f"/{archive.name}": archive.read_bytes()}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = files.get(self.path, b"")
            self.send_response(200 if body else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    base = f"http://127.0.0.1:{http.server_port}"
    asset = {
        "name": archive.name,
        "size": archive.stat().st_size,
        "digest": "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest(),
        "browser_download_url": f"{base}/{archive.name}",
    }
    files["/latest"] = json.dumps({"tag_name": f"v{version}", "body": "", "assets": [asset]}).encode()
    threading.Thread(target=http.serve_forever, daemon=True).start()

    home = Path(tempfile.mkdtemp(prefix="examguard-update-")).resolve() / "Exam Guard"
    if MAC:
        home.mkdir()
        shutil.copytree(source / "ExamGuard.app", home / "ExamGuard.app", symlinks=True)
        program = home / "ExamGuard.app/Contents/Resources/examguard-server/examguard-server"
    else:
        shutil.copytree(source, home, ignore=shutil.ignore_patterns("ExamGuardData"))
        program = home / "examguard-server" / "examguard-server.exe"
        if not program.exists():
            program = home / "ExamGuard.exe"  # 1.0.0 was the server itself
    data = home / "ExamGuardData"
    data.mkdir()
    (data / "keep.txt").write_text("bài làm", encoding="utf-8")

    old = subprocess.Popen(
        [*WINDOW, str(program), "--app", "--data-dir", str(data)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env={**os.environ, "EXAMGUARD_UPDATE_URL": f"{base}/latest"},
    )
    old.stdin.write(KEY + "\n")
    old.stdin.flush()
    events = (json.loads(line) for line in old.stdout)
    admin = next(e for e in events if e["event"] == "ready")["admin_port"]
    token = call(admin, "/auth/app-session", method="POST")["token"]
    before = call(admin, "/system/update", token)
    while before["state"] in {"idle", "checking"}:  # it asks by itself when it opens
        time.sleep(0.2)
        before = call(admin, "/system/update", token)
    print("running", before["current_version"], "offered", before["latest_version"], before["state"])
    assert before["state"] == "available", before
    started = time.monotonic()
    call(admin, "/system/update/install", token, "POST")

    def stop_when_it_fails() -> None:
        while old.poll() is None:
            try:
                now = call(admin, "/system/update", token)
            except OSError:
                return
            if now["state"] == "failed":
                print("the update failed:", now["message"])
                old.kill()
            time.sleep(1)

    threading.Thread(target=stop_when_it_fails, daemon=True).start()
    for event in events:
        if event["event"] == "quit_for_update":
            break
    else:
        raise SystemExit("the program did not ask to quit")
    print(f"downloaded and checked in {time.monotonic() - started:.1f} s")
    old.stdin.close()  # what the app window does when it quits
    old.wait(timeout=60)

    installed = data / "server.lock"
    give_up = time.monotonic() + 240
    running = None
    while time.monotonic() < give_up and running != version:
        time.sleep(1)
        try:
            port = int((data / "student.port").read_text(encoding="ascii"))
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=3) as answer:
                running = json.loads(answer.read())["app_version"]
        except (OSError, ValueError):
            continue
    print("now running", running, f"after {time.monotonic() - started:.1f} s")
    assert running == version and installed.exists()
    assert (data / "keep.txt").read_text(encoding="utf-8") == "bài làm"
    time.sleep(5)  # the new version tidies up after it has started
    left = [p.name for p in home.iterdir() if p.name.startswith(".examguard")]
    assert not left and not (data / "updates").exists(), left
    print("OK: updated, data kept, nothing left behind. Folder:", home)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
