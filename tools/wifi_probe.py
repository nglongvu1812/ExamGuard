"""Try the classroom Wi-Fi on a real Windows laptop, without the rest of ExamGuard (V7-701).

In a normal (not administrator) terminal, with the winrt-* packages of requirements.lock.txt installed:
    python tools\\wifi_probe.py
Then join the Wi-Fi with a phone and open the printed address. Ctrl+C turns it off.
"""

from __future__ import annotations

import http.server
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.launcher.windows_wifi import WifiError, WifiProblem, WindowsRadio  # noqa: E402

PORT = 8000
NETWORK_KINDS = "Get-NetConnectionProfile | Format-List InterfaceAlias,NetworkCategory"
NAME, PASSWORD = "ExamGuard-THU2", "thuwifi234"  # for this trial only


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = "<!doctype html><meta charset=utf-8><h1>Đã mở được trang</h1>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def show(*command: str) -> None:
    result = subprocess.run(command, capture_output=True, text=True, errors="replace")
    print(result.stdout.strip() or result.stderr.strip())


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # a Windows terminal may not print Vietnamese otherwise
    if sys.platform != "win32":
        print("Công cụ này chỉ chạy trên Windows.")
        return 1
    show("netsh", "wlan", "show", "wirelesscapabilities")
    radio = WindowsRadio()
    gone = threading.Event()

    def on_stopped(problem: WifiProblem) -> None:
        print(f"Windows đã tắt Wi-Fi: {problem.value}")
        gone.set()

    began = time.monotonic()
    try:
        radio.start(NAME, PASSWORD, on_stopped)
    except WifiError as failed:
        print(f"KHÔNG phát được: {failed.problem.value}, sau {time.monotonic() - began:.1f} giây")
        return 1
    print(f"Đã phát sau {time.monotonic() - began:.1f} giây. Wi-Fi: {NAME}  Mật khẩu: {PASSWORD}")
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Trên điện thoại mở http://<địa chỉ của Local Area Connection* bên dưới>:{PORT}")
    try:
        minutes = 0
        while not gone.is_set():
            print(f"\n--- phút {minutes}: {radio.connected()} máy đang nối")
            show("ipconfig")
            show("powershell", "-NoProfile", "-Command", NETWORK_KINDS)
            for _ in range(6):
                if gone.wait(10):
                    break
                print(f"{radio.connected()} máy đang nối")
            minutes += 1
    except KeyboardInterrupt:
        pass
    finally:
        radio.stop()
        server.shutdown()
        print("Đã tắt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
