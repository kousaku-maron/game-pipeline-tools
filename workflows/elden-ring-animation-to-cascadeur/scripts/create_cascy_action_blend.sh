#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd -P)"

SOURCE_BLEND=""
OUTPUT_BLEND=""
SOURCE_ARMATURE_NAME=""
RETARGET_SCALE="0"
MAX_MATRIX_ERROR="1e-4"
BLENDER="${BLENDER:-blender}"
OVERWRITE=0

usage() {
  cat <<'EOF'
Usage:
  create_cascy_action_blend.sh \
    --source-blend FILE \
    --output-blend FILE [options]

Required:
  --source-blend FILE       Blend containing Elden Ring HKX Actions
  --output-blend FILE       New all-Actions Cascy Blend to create

Options:
  --source-armature NAME    Explicit Elden Ring Armature object name
  --retarget-scale NUMBER   Translation scale; default: automatic
  --max-matrix-error VALUE  Full-frame bake tolerance; default: 1e-4
  --blender FILE            Blender executable; default: $BLENDER or blender
  --overwrite               Replace an existing output Blend
  -h, --help                Show this help

Every source Action is sampled at 30 fps and baked onto the Cascy skeleton.
Animated Armature object motion is transferred directly to Cascy's pelvis;
an intermediate Root-Motion Blend is not created. The target skeleton is read
from resources/cascadeur/fbx/cascy.fbx.
EOF
}

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --source-blend) SOURCE_BLEND="${2:-}"; shift 2 ;;
    --output-blend) OUTPUT_BLEND="${2:-}"; shift 2 ;;
    --source-armature) SOURCE_ARMATURE_NAME="${2:-}"; shift 2 ;;
    --retarget-scale) RETARGET_SCALE="${2:-}"; shift 2 ;;
    --max-matrix-error) MAX_MATRIX_ERROR="${2:-}"; shift 2 ;;
    --blender) BLENDER="${2:-}"; shift 2 ;;
    --overwrite) OVERWRITE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

[[ -f "$SOURCE_BLEND" && "$SOURCE_BLEND" == *.blend ]] || fail \
  "--source-blend must be an existing .blend: $SOURCE_BLEND"
[[ -n "$OUTPUT_BLEND" && "$OUTPUT_BLEND" == *.blend ]] || fail \
  "--output-blend must end in .blend"

SOURCE_BLEND="$(cd "$(dirname "$SOURCE_BLEND")" && pwd)/$(basename "$SOURCE_BLEND")"
CASCY_FBX="$REPOSITORY_ROOT/resources/cascadeur/fbx/cascy.fbx"
[[ -s "$CASCY_FBX" ]] || fail "Cascy reference FBX is missing: $CASCY_FBX"
CASCY_FBX="$(cd "$(dirname "$CASCY_FBX")" && pwd)/$(basename "$CASCY_FBX")"
mkdir -p "$(dirname "$OUTPUT_BLEND")"
OUTPUT_BLEND="$(cd "$(dirname "$OUTPUT_BLEND")" && pwd)/$(basename "$OUTPUT_BLEND")"

[[ "$SOURCE_BLEND" != "$OUTPUT_BLEND" ]] || fail \
  "The output must be different from the source Blend."
if [[ -e "$OUTPUT_BLEND" && $OVERWRITE -eq 0 ]]; then
  fail "Output already exists: $OUTPUT_BLEND (use --overwrite to replace it)"
fi
[[ ! -d "$OUTPUT_BLEND" ]] || fail "Output path is a directory: $OUTPUT_BLEND"

if [[ "$BLENDER" == */* ]]; then
  [[ -x "$BLENDER" ]] || fail "Blender executable does not exist: $BLENDER"
else
  BLENDER_PATH="$(command -v "$BLENDER" || true)"
  [[ -n "$BLENDER_PATH" ]] || fail "Blender executable was not found: $BLENDER"
  BLENDER="$BLENDER_PATH"
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/cascy-action-blend.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
WORK_BLEND="$WORK_DIR/$(basename "$OUTPUT_BLEND")"
SUCCESS_MARKER="$WORK_DIR/retarget-success"

RETARGET_ENV=(
  "CASCY_FBX_INPUT=$CASCY_FBX"
  "CASCY_BLEND_OUTPUT=$WORK_BLEND"
  "RETARGET_SCALE=$RETARGET_SCALE"
  "MAX_MATRIX_ERROR=$MAX_MATRIX_ERROR"
  "OVERWRITE=0"
  "SUCCESS_MARKER=$SUCCESS_MARKER"
)
if [[ -n "$SOURCE_ARMATURE_NAME" ]]; then
  RETARGET_ENV+=("SOURCE_ARMATURE_NAME=$SOURCE_ARMATURE_NAME")
fi

echo "Creating Cascy Action Blend: $OUTPUT_BLEND"
env "${RETARGET_ENV[@]}" \
  "$BLENDER" --background "$SOURCE_BLEND" \
  --python "$SCRIPT_DIR/create_cascy_action_blend.py"

[[ -f "$SUCCESS_MARKER" ]] || fail "Blender did not complete the Cascy retarget."
[[ -s "$WORK_BLEND" ]] || fail "Blender did not produce a valid Cascy Blend."

mv -f "$WORK_BLEND" "$OUTPUT_BLEND"
echo "Created: $OUTPUT_BLEND"
