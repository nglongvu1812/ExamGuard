#!/usr/bin/env bash
# Run every check on macOS/Linux (counterpart of verify.ps1). Stops at the first failure.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$ROOT/backend/.venv/bin"
step=""
trap 'code=$?; [ "$code" -eq 0 ] || echo "FAILED at: $step (exit code $code)" >&2' EXIT

run() {
  step="$1"
  shift
  echo "=== $step ==="
  "$@"
}

cd "$ROOT/frontend"
run "frontend lint" npm run lint
run "frontend typecheck" npm run typecheck
run "frontend vitest" npm test
# pytest reads frontend/dist, so the build has to come first.
run "frontend build" npm run build

cd "$ROOT/backend"
run "ruff" "$BIN/ruff" check app tests
run "mypy" "$BIN/mypy" --config-file pyproject.toml app
run "pytest" "$BIN/python" -m pytest -q

# The Tauri shell is only checked where Rust is installed.
CARGO="${CARGO:-$HOME/.cargo/bin/cargo}"
if [ -x "$CARGO" ]; then
  cd "$ROOT/desktop/tauri"
  run "cargo clippy" "$CARGO" clippy --all-targets -- -D warnings
  run "cargo test" "$CARGO" test
else
  echo "=== cargo: skipped (Rust not installed) ==="
fi

echo "ALL CHECKS PASSED!"
