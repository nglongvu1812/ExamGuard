"""Write the licence texts of everything packed into ExamGuard to one file: python tools/collect_licenses.py <file>"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENCE_NAME = re.compile(r"(licen[cs]e|copying|notice|copyright)", re.IGNORECASE)
BUILD_ONLY = {"pytest", "pytest-asyncio", "ruff", "mypy", "pip", "setuptools", "wheel", "iniconfig", "pluggy"} | {
    "pyinstaller-hooks-contrib", "altgraph", "macholib", "pefile"
}
LEPTONICA = """Copyright (C) 2001-2020 Leptonica. All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
following conditions are met:
1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following
disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the
following disclaimer in the documentation and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS ``AS IS'' AND ANY EXPRESS OR IMPLIED WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL ANY CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA,
OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF
ADVISED OF THE POSSIBILITY OF SUCH DAMAGE."""
INTRO = """ExamGuard dùng các phần mềm và phông chữ mã nguồn mở dưới đây. Mỗi giấy phép được chép nguyên văn.

Tesseract (đọc chữ từ bản quét) và dữ liệu tiếng Việt tessdata_fast: Apache License 2.0, nguyên văn có trong tệp này.
Các thư viện ảnh đi cùng Tesseract và Pillow (libjpeg, libpng, libtiff, libwebp, liblzma, zstd và các thư viện khác):
nguyên văn nằm trong phần của pillow. zstd được dùng theo giấy phép BSD.
Python: PSF License. OpenSSL: Apache License 2.0. Phần khởi động của PyInstaller: GPL kèm ngoại lệ cho phép đóng gói
chương trình theo giấy phép bất kỳ.
"""


def texts_in(folder: Path) -> list[str]:
    files = [p for p in sorted(folder.rglob("*")) if p.is_file() and LICENCE_NAME.search(p.name)]
    return [p.read_text(encoding="utf-8", errors="replace").strip() for p in files if p.suffix not in {".py", ".js", ".rs"}]


def main() -> int:
    users: dict[str, list[str]] = defaultdict(list)
    silent: list[str] = []

    def add(name: str, texts: list[str], declared: str) -> None:
        for text in texts:
            users[text].append(name)
        if not texts:
            silent.append(f"{name}: {declared}")

    for dist in distributions():
        name = dist.metadata["Name"]
        if name.lower() in BUILD_ONLY or name.lower() == "examguard-backend":
            continue
        folder = Path(str(dist.locate_file(""))) / f"{dist.name.replace('-', '_')}-{dist.version}.dist-info"
        folder = folder if folder.is_dir() else Path(str(getattr(dist, "_path", folder)))
        declared = dist.metadata.get("License-Expression") or dist.metadata.get("License") or "xem trang của dự án"
        add(f"{name} {dist.version}", texts_in(folder), declared.splitlines()[0])
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    for path, info in lock["packages"].items():
        folder = ROOT / "frontend" / path
        if path and not info.get("dev") and folder.is_dir():
            texts = [p for p in folder.iterdir() if p.is_file() and LICENCE_NAME.search(p.name)]
            read = [p.read_text(encoding="utf-8", errors="replace").strip() for p in texts]
            add(f"{path.removeprefix('node_modules/')} {info['version']}", read, info.get("license", "?"))
    if sys.platform == "darwin":  # the window of the Mac app
        crates = re.findall(r'name = "([^"]+)"\nversion = "([^"]+)"', (ROOT / "desktop/tauri/Cargo.lock").read_text())
        for name, version in crates:
            for folder in Path.home().glob(f".cargo/registry/src/*/{name}-{version}"):
                declared = re.search(r'(?m)^license = "([^"]+)"', (folder / "Cargo.toml").read_text(encoding="utf-8"))
                add(f"{name} {version} (Rust)", texts_in(folder), declared[1] if declared else "?")
    users[LEPTONICA].append("Leptonica")

    parts = [INTRO]
    parts += [f"{'=' * 80}\n{', '.join(sorted(set(names)))}\n{'=' * 80}\n{text}\n" for text, names in users.items()]
    if silent:
        parts.append("Gói không kèm tệp giấy phép, ghi theo khai báo của gói:\n" + "\n".join(sorted(silent)))
    Path(sys.argv[1]).write_text("\n".join(parts), encoding="utf-8")
    print(f"{len(users)} licence texts, {len(silent)} packages without a text")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
