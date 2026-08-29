#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SOURCE_BLEND=""
OUTPUT_FBX=""
BLENDER="${BLENDER:-blender}"
OVERWRITE=0

usage() {
  cat <<'EOF'
Usage:
  export_cascy_multitake_fbx.sh \
    --source-blend FILE \
    --output-fbx FILE [options]

Required:
  --source-blend FILE   Cascy Blend containing all Actions
  --output-fbx FILE     Multi-Take FBX to create

Options:
  --blender FILE        Blender executable; default: $BLENDER or blender
  --overwrite           Replace an existing output FBX
  -h, --help            Show this help

This command only exports the Cascy Armature, Mesh, and every Action.
It does not retarget, validate, or reimport the generated FBX.
EOF
}

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --source-blend) SOURCE_BLEND="${2:-}"; shift 2 ;;
    --output-fbx) OUTPUT_FBX="${2:-}"; shift 2 ;;
    --blender) BLENDER="${2:-}"; shift 2 ;;
    --overwrite) OVERWRITE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

[[ -f "$SOURCE_BLEND" && "$SOURCE_BLEND" == *.blend ]] || fail \
  "--source-blend must be an existing .blend: $SOURCE_BLEND"
[[ -n "$OUTPUT_FBX" && "$OUTPUT_FBX" == *.fbx ]] || fail \
  "--output-fbx must end in .fbx"

SOURCE_BLEND="$(cd "$(dirname "$SOURCE_BLEND")" && pwd)/$(basename "$SOURCE_BLEND")"
mkdir -p "$(dirname "$OUTPUT_FBX")"
OUTPUT_FBX="$(cd "$(dirname "$OUTPUT_FBX")" && pwd)/$(basename "$OUTPUT_FBX")"

if [[ -e "$OUTPUT_FBX" && $OVERWRITE -eq 0 ]]; then
  fail "Output already exists: $OUTPUT_FBX (use --overwrite to replace it)"
fi
[[ ! -d "$OUTPUT_FBX" ]] || fail "Output path is a directory: $OUTPUT_FBX"

if [[ "$BLENDER" == */* ]]; then
  [[ -x "$BLENDER" ]] || fail "Blender executable does not exist: $BLENDER"
else
  BLENDER_PATH="$(command -v "$BLENDER" || true)"
  [[ -n "$BLENDER_PATH" ]] || fail "Blender executable was not found: $BLENDER"
  BLENDER="$BLENDER_PATH"
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/cascy-multitake-fbx.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
WORK_FBX="$WORK_DIR/$(basename "$OUTPUT_FBX")"
SUCCESS_MARKER="$WORK_DIR/export-success"

echo "Exporting Cascy multi-Take FBX: $OUTPUT_FBX"
env \
  FBX_OUTPUT="$WORK_FBX" \
  OVERWRITE=0 \
  SUCCESS_MARKER="$SUCCESS_MARKER" \
  "$BLENDER" --background "$SOURCE_BLEND" \
  --python "$SCRIPT_DIR/export_cascy_multitake_fbx.py"

[[ -f "$SUCCESS_MARKER" ]] || fail "Blender did not complete the FBX export."
[[ -s "$WORK_FBX" ]] || fail "Blender did not produce an FBX file."

mv -f "$WORK_FBX" "$OUTPUT_FBX"
echo "Created: $OUTPUT_FBX"
