#!/usr/bin/env bash
# Build ExamGuard.app for macOS (Intel first). Usage: tools/build_mac_app.sh [server|app|all]
#   server: both web bundles + the Python server (PyInstaller onedir) in build/server/
#   app:    the Tauri shell around it, in build/ExamGuard.app (needs Rust; see docs/TEACHER_QUICKSTART.md)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STEP="${1:-all}"

build_server() {
  echo "=== web bundles ==="
  npm --prefix "$ROOT/frontend" run build
  echo "=== server (PyInstaller) ==="
  "$ROOT/backend/.venv/bin/pyinstaller" --noconfirm --clean \
    --distpath "$ROOT/build/server" --workpath "$ROOT/build/pyinstaller" "$ROOT/desktop/examguard.spec"
  du -sh "$ROOT/build/server/examguard-server"
}

case "$STEP" in
  server) build_server ;;
  all) build_server ;;
  *) echo "Usage: $0 [server|app|all]" >&2; exit 2 ;;
esac
