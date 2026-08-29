#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SOURCE_BLEND=""
OUTPUT_GLB=""
BLENDER="${BLENDER:-blender}"
OVERWRITE=0

usage() {
  cat <<'EOF'
Usage:
  export_model_glb.sh \
    --source-blend FILE \
    --output-glb FILE [options]

Required:
  --source-blend FILE   Blend containing the model to export
  --output-glb FILE     GLB file to create

Options:
  --blender FILE        Blender executable; default: $BLENDER or blender
  --overwrite           Replace an existing output GLB
  -h, --help            Show this help
EOF
}

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --source-blend) SOURCE_BLEND="${2:-}"; shift 2 ;;
    --output-glb) OUTPUT_GLB="${2:-}"; shift 2 ;;
    --blender) BLENDER="${2:-}"; shift 2 ;;
    --overwrite) OVERWRITE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

[[ -f "$SOURCE_BLEND" && "$SOURCE_BLEND" == *.blend ]] || fail \
  "--source-blend must be an existing .blend: $SOURCE_BLEND"
case "$OUTPUT_GLB" in
  *.glb) ;;
  *) fail "--output-glb must end in .glb" ;;
esac

SOURCE_BLEND="$(cd "$(dirname "$SOURCE_BLEND")" && pwd)/$(basename "$SOURCE_BLEND")"
mkdir -p "$(dirname "$OUTPUT_GLB")"
OUTPUT_GLB="$(cd "$(dirname "$OUTPUT_GLB")" && pwd)/$(basename "$OUTPUT_GLB")"

if [[ -e "$OUTPUT_GLB" && $OVERWRITE -eq 0 ]]; then
  fail "Output already exists: $OUTPUT_GLB (use --overwrite to replace it)"
fi
[[ ! -d "$OUTPUT_GLB" ]] || fail "Output path is a directory: $OUTPUT_GLB"

if [[ "$BLENDER" == */* ]]; then
  [[ -x "$BLENDER" ]] || fail "Blender executable does not exist: $BLENDER"
else
  BLENDER_PATH="$(command -v "$BLENDER" || true)"
  [[ -n "$BLENDER_PATH" ]] || fail "Blender executable was not found: $BLENDER"
  BLENDER="$BLENDER_PATH"
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/model-glb-export.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
WORK_GLB="$WORK_DIR/$(basename "$OUTPUT_GLB")"
SUCCESS_MARKER="$WORK_DIR/export-success"

echo "Exporting model GLB: $OUTPUT_GLB"
env \
  GLB_OUTPUT="$WORK_GLB" \
  OVERWRITE=0 \
  SUCCESS_MARKER="$SUCCESS_MARKER" \
  "$BLENDER" --background "$SOURCE_BLEND" \
  --python "$SCRIPT_DIR/export_model_glb.py"

[[ -f "$SUCCESS_MARKER" ]] || fail "Blender did not complete the GLB export."
[[ -s "$WORK_GLB" ]] || fail "Blender did not produce a GLB file."

mv -f "$WORK_GLB" "$OUTPUT_GLB"
echo "Created: $OUTPUT_GLB"
