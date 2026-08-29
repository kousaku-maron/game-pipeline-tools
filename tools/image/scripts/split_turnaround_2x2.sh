#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/split_turnaround_2x2.py"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

[[ -f "$PYTHON_SCRIPT" ]] || fail "Python backend was not found: $PYTHON_SCRIPT"

PYTHON_RUNNER=()
if [[ -n "${IMAGE_TOOL_PYTHON:-}" ]]; then
  [[ -x "$IMAGE_TOOL_PYTHON" ]] || fail \
    "IMAGE_TOOL_PYTHON is not executable: $IMAGE_TOOL_PYTHON"
  "$IMAGE_TOOL_PYTHON" -c 'from PIL import Image' >/dev/null 2>&1 || fail \
    "Pillow is unavailable in IMAGE_TOOL_PYTHON: $IMAGE_TOOL_PYTHON"
  PYTHON_RUNNER=("$IMAGE_TOOL_PYTHON")
else
  SYSTEM_PYTHON="$(command -v python3 || true)"
  if [[ -n "$SYSTEM_PYTHON" ]] && \
    "$SYSTEM_PYTHON" -c 'from PIL import Image' >/dev/null 2>&1; then
    PYTHON_RUNNER=("$SYSTEM_PYTHON")
  else
    UV_PATH="$(command -v uv || true)"
    [[ -n "$UV_PATH" ]] || fail \
      "Pillow is unavailable. Install Pillow or install uv, then retry."
    PYTHON_RUNNER=(env RUST_LOG=error "$UV_PATH" run --quiet --no-project --with pillow python)
  fi
fi

exec "${PYTHON_RUNNER[@]}" "$PYTHON_SCRIPT" "$@"
