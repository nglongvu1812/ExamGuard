#!/usr/bin/env bash
# ExamGuard — khởi chạy máy chủ cục bộ trên macOS/Linux (tương đương ExamGuard.bat trên Windows).
# macOS: nhấp đúp tệp này trong Finder. Terminal: ./ExamGuard.command [--port 8000] [--no-browser] [--data-dir DIR]
#
# Lần chạy đầu tiên cần Internet để cài thư viện (thiết lập). Khi đã cài xong, phiên thi chạy hoàn toàn offline.

set -euo pipefail

cd "$(dirname "$0")"
ROOT="$(pwd)"
VENV="$ROOT/backend/.venv"
REQ="$ROOT/backend/requirements.lock.txt"
STAMP="$VENV/.requirements.sha256"
DIST_INDEX="$ROOT/frontend/dist/admin/index.html"

fail() {
    echo ""
    echo "[LỖI] $1"
    echo ""
    # Giữ cửa sổ Terminal mở khi người dùng nhấp đúp từ Finder.
    if [ -t 0 ]; then read -r -p "Nhấn Enter để đóng..." _ || true; fi
    exit 1
}

hash_file() {
    if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
    else sha256sum "$1" | cut -d' ' -f1; fi
}

# 1. Tìm Python >= 3.12
PYTHON=""
for candidate in python3.13 python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
        "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
        PYTHON="$(command -v "$candidate")"
        break
    fi
done
[ -n "$PYTHON" ] || fail "Cần Python 3.12 trở lên. Tải tại python.org hoặc cài bằng 'brew install python@3.12'."

# 2. Tạo môi trường ảo và cài thư viện backend (chỉ khi thiếu hoặc requirements thay đổi)
if [ ! -x "$VENV/bin/python" ]; then
    echo "==> Tạo môi trường Python tại backend/.venv ..."
    "$PYTHON" -m venv "$VENV" || fail "Không tạo được môi trường ảo Python."
fi

REQ_HASH="$(hash_file "$REQ")"
if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$REQ_HASH" ]; then
    echo "==> Cài thư viện backend (cần Internet ở lần đầu) ..."
    "$VENV/bin/python" -m pip install --disable-pip-version-check -q -r "$REQ" ||
        fail "Cài thư viện backend thất bại. Kiểm tra kết nối Internet rồi chạy lại."
    echo "$REQ_HASH" > "$STAMP"
fi

# 3. Build giao diện web bằng npm khi chưa có, hoặc khi mã nguồn giao diện đã đổi sau lần build trước.
#    Dùng lại bản build cũ sẽ làm mất các bản sửa trên điện thoại học sinh mà không ai biết.
WEB_HASH="$(cd "$ROOT/frontend" && find . \( -path ./node_modules -o -path ./dist \) -prune -o \
    -type f ! -name '.DS_Store' ! -name '*.tsbuildinfo' -print | LC_ALL=C sort |
    while IFS= read -r f; do echo "$f"; cat "$f"; done | hash_file -)"
WEB_STAMP="$ROOT/frontend/dist/.source.sha256"
if [ ! -f "$DIST_INDEX" ] || [ ! -f "$WEB_STAMP" ] || [ "$(cat "$WEB_STAMP")" != "$WEB_HASH" ]; then
    command -v npm >/dev/null 2>&1 ||
        fail "Cần build lại giao diện web nhưng máy chưa cài Node.js 20+. Cài Node.js (brew install node) rồi chạy lại."
    echo "==> Build giao diện web (frontend) ..."
    (cd "$ROOT/frontend" && { [ -d node_modules ] || npm ci; } && npm run build) ||
        fail "Build frontend thất bại."
    echo "$WEB_HASH" > "$WEB_STAMP"
fi

# 4. Khởi chạy máy chủ (Ctrl+C để dừng an toàn)
echo "==> Khởi chạy ExamGuard ..."
"$VENV/bin/python" "$ROOT/desktop/launcher.py" "$@" || fail "ExamGuard dừng do lỗi (xem thông báo phía trên)."
