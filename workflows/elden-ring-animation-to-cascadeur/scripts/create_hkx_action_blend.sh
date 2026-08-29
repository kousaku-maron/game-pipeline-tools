#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

HKX_DIR=""
BASE_BLEND=""
SKELETON_ANIBND=""
OUTPUT_BLEND=""
NAME=""
ARMATURE_NAME=""
BLENDER="${BLENDER:-blender}"
OVERWRITE=0

usage() {
  cat <<'EOF'
Usage:
  create_hkx_action_blend.sh \
    --hkx-dir DIRECTORY \
    --base-blend FILE \
    --skeleton-anibnd FILE \
    --output-blend FILE [options]

Required:
  --hkx-dir DIRECTORY      Directory recursively containing the HKX files
  --base-blend FILE        Blend file containing the target armature
  --skeleton-anibnd FILE   Matching skeleton ANIBND, such as c0000.anibnd.dcx
  --output-blend FILE      New Blend file to create

Options:
  --name NAME              Action prefix/model name; default: output file stem
  --armature-name NAME     Explicit target armature object name
  --blender FILE           Blender executable; default: $BLENDER or blender
  --overwrite              Replace an existing output Blend
  -h, --help               Show this help

Every .hkx file below --hkx-dir is imported as an Action into one new Blend.
The base Blend is never modified.
EOF
}

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --hkx-dir) HKX_DIR="${2:-}"; shift 2 ;;
    --base-blend) BASE_BLEND="${2:-}"; shift 2 ;;
    --skeleton-anibnd) SKELETON_ANIBND="${2:-}"; shift 2 ;;
    --output-blend) OUTPUT_BLEND="${2:-}"; shift 2 ;;
    --name) NAME="${2:-}"; shift 2 ;;
    --armature-name) ARMATURE_NAME="${2:-}"; shift 2 ;;
    --blender) BLENDER="${2:-}"; shift 2 ;;
    --overwrite) OVERWRITE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

[[ -d "$HKX_DIR" ]] || fail "HKX directory does not exist: $HKX_DIR"
[[ -f "$BASE_BLEND" ]] || fail "Base Blend does not exist: $BASE_BLEND"
[[ -f "$SKELETON_ANIBND" ]] || fail \
  "Skeleton ANIBND does not exist: $SKELETON_ANIBND"
[[ -n "$OUTPUT_BLEND" ]] || fail "--output-blend is required."
[[ "$OUTPUT_BLEND" == *.blend ]] || fail "--output-blend must end in .blend"

HKX_DIR="$(cd "$HKX_DIR" && pwd)"
BASE_BLEND="$(cd "$(dirname "$BASE_BLEND")" && pwd)/$(basename "$BASE_BLEND")"
SKELETON_ANIBND="$(cd "$(dirname "$SKELETON_ANIBND")" && pwd)/$(basename "$SKELETON_ANIBND")"
mkdir -p "$(dirname "$OUTPUT_BLEND")"
OUTPUT_BLEND="$(cd "$(dirname "$OUTPUT_BLEND")" && pwd)/$(basename "$OUTPUT_BLEND")"

[[ "$BASE_BLEND" != "$OUTPUT_BLEND" ]] || fail \
  "The output must be different from the base Blend."
[[ "$(basename "$OUTPUT_BLEND")" != "base.blend" ]] || fail \
  "Use an output name other than base.blend."

if [[ -e "$OUTPUT_BLEND" && $OVERWRITE -eq 0 ]]; then
  fail "Output already exists: $OUTPUT_BLEND (use --overwrite to replace it)"
fi
[[ ! -d "$OUTPUT_BLEND" ]] || fail "Output path is a directory: $OUTPUT_BLEND"

HKX_COUNT="$(find "$HKX_DIR" -type f -iname '*.hkx' | wc -l | tr -d '[:space:]')"
((HKX_COUNT > 0)) || fail "No HKX files found under: $HKX_DIR"

if [[ "$BLENDER" == */* ]]; then
  [[ -x "$BLENDER" ]] || fail "Blender executable does not exist: $BLENDER"
else
  BLENDER_PATH="$(command -v "$BLENDER" || true)"
  [[ -n "$BLENDER_PATH" ]] || fail "Blender executable was not found: $BLENDER"
  BLENDER="$BLENDER_PATH"
fi

[[ -n "$NAME" ]] || NAME="$(basename "$OUTPUT_BLEND" .blend)"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/hkx-action-blend.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
WORK_BLEND="$WORK_DIR/$(basename "$OUTPUT_BLEND")"
SUCCESS_MARKER="$WORK_DIR/import-success"

cp "$BASE_BLEND" "$WORK_BLEND"

IMPORT_ENV=(
  "HKX_DIR=$HKX_DIR"
  "ACTION_PREFIX=$NAME"
  "MODEL_NAME=$NAME"
  "SKELETON_ANIBND=$SKELETON_ANIBND"
  "SUCCESS_MARKER=$SUCCESS_MARKER"
)
if [[ -n "$ARMATURE_NAME" ]]; then
  IMPORT_ENV+=("ARMATURE_NAME=$ARMATURE_NAME")
fi

echo "Importing $HKX_COUNT HKX files into: $OUTPUT_BLEND"
env "${IMPORT_ENV[@]}" \
  "$BLENDER" --background "$WORK_BLEND" \
  --python "$SCRIPT_DIR/import_hkx_actions.py"

[[ -f "$SUCCESS_MARKER" ]] || fail "Blender did not complete the HKX import."
[[ -s "$WORK_BLEND" ]] || fail "Blender did not produce a valid output file."

mv -f "$WORK_BLEND" "$OUTPUT_BLEND"
echo "Created: $OUTPUT_BLEND"
