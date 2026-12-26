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

build_app() {
  [ -x "$ROOT/build/server/examguard-server/examguard-server" ] || { echo "Run '$0 server' first" >&2; exit 1; }
  export PATH="$HOME/.cargo/bin:$PATH"
  command -v cargo >/dev/null || { echo "Rust is missing: install it from https://rustup.rs" >&2; exit 1; }
  echo "=== Tauri shell ==="
  (cd "$ROOT/desktop/tauri" && "$ROOT/frontend/node_modules/.bin/tauri" build --bundles app --target x86_64-apple-darwin)
  local built="$ROOT/desktop/tauri/target/x86_64-apple-darwin/release/bundle/macos/ExamGuard.app"
  rm -rf "$ROOT/build/ExamGuard.app"
  cp -R "$built" "$ROOT/build/ExamGuard.app"
  # The server goes in as-is (cp keeps PyInstaller's symlinks), then the bundle is signed ad hoc as a whole.
  cp -R "$ROOT/build/server/examguard-server" "$ROOT/build/ExamGuard.app/Contents/Resources/examguard-server"
  "$ROOT/backend/.venv/bin/python" "$ROOT/tools/collect_licenses.py" \
    "$ROOT/build/ExamGuard.app/Contents/Resources/THIRD_PARTY_LICENSES.txt"
  codesign --force --deep --sign - "$ROOT/build/ExamGuard.app"
  # The name and ditto's way of packing are what the app looks for when it updates itself.
  local version zip
  version="$("$ROOT/build/ExamGuard.app/Contents/Resources/examguard-server/examguard-server" --version | cut -d' ' -f2)"
  zip="$ROOT/build/ExamGuard-v$version-macos-intel.zip"
  ditto -c -k --keepParent "$ROOT/build/ExamGuard.app" "$zip"
  (cd "$ROOT/build" && shasum -a 256 "$(basename "$zip")" | tee "$zip.sha256")
  du -sh "$ROOT/build/ExamGuard.app"
}

case "$STEP" in
  server) build_server ;;
  app) build_app ;;
  all) build_server; build_app ;;
  *) echo "Usage: $0 [server|app|all]" >&2; exit 2 ;;
esac
