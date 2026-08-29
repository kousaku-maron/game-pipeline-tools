#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PYTHON_SCRIPT="$SCRIPT_DIR/bake_root_motion.py"

SOURCE_BLEND=""
OUTPUT_BLEND=""
ROOT_BONE="Root"
MOTION_BONE="Hips"
UP_AXIS="Z"
ARMATURE_NAME=""
MAX_MATRIX_ERROR="1e-4"
BLENDER="${BLENDER:-blender}"
OVERWRITE=0
ROOT_MOTION_ACTIONS=()
IN_PLACE_ACTIONS=()

usage() {
  cat <<'EOF'
Usage:
  bake_root_motion.sh \
    --source-blend FILE \
    --output-blend FILE \
    --root-motion-action NAME [...] \
    --in-place-action NAME [...] [options]

Required:
  --source-blend FILE          Identity-transform Armature and all Actions
  --output-blend FILE          New Blend to create; source is never overwritten

Action policy (repeatable):
  --root-motion-action NAME    Bake ground-plane displacement onto Root
  --in-place-action NAME       Keep authored Root/Motion-bone motion unchanged

Every Action in the Blend must be classified exactly once.

Options:
  --root-bone NAME             Existing Root bone; default: Root
  --motion-bone NAME           Carrier; may equal Root; default: Hips
  --up-axis X|Y|Z              Blender-space vertical axis; default: Z
  --armature NAME              Armature object; auto-detected when unique
  --max-matrix-error VALUE     Save-time pose tolerance; default: 1e-4
  --blender FILE               Blender executable; default: $BLENDER or blender
  --overwrite                  Replace an existing output Blend
  -h, --help                   Show this help

For split Root -> Motion rigs, only planar translation is transferred. When
Root and Motion are the same single-root bone, its planar clip start is rebased
while authored vertical motion and rotation are retained. Other top-level bone
chains are parented to Root and compensated so extracted Root Motion moves the
complete rig. Every bone is validated on every frame before saving.
EOF
}

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

require_value() {
  local option="$1"
  local value="${2-}"
  [[ -n "$value" && "$value" != --* ]] || fail "Missing value for $option."
}

while (($#)); do
  case "$1" in
    --source-blend)
      require_value "$1" "${2-}"
      [[ -z "$SOURCE_BLEND" ]] || fail "Duplicate argument: $1"
      SOURCE_BLEND="$2"
      shift 2
      ;;
    --output-blend)
      require_value "$1" "${2-}"
      [[ -z "$OUTPUT_BLEND" ]] || fail "Duplicate argument: $1"
      OUTPUT_BLEND="$2"
      shift 2
      ;;
    --root-motion-action)
      require_value "$1" "${2-}"
      ROOT_MOTION_ACTIONS+=("$2")
      shift 2
      ;;
    --in-place-action)
      require_value "$1" "${2-}"
      IN_PLACE_ACTIONS+=("$2")
      shift 2
      ;;
    --root-bone)
      require_value "$1" "${2-}"
      ROOT_BONE="$2"
      shift 2
      ;;
    --motion-bone)
      require_value "$1" "${2-}"
      MOTION_BONE="$2"
      shift 2
      ;;
    --up-axis)
      require_value "$1" "${2-}"
      UP_AXIS="$(printf '%s' "$2" | tr '[:lower:]' '[:upper:]')"
      shift 2
      ;;
    --armature)
      require_value "$1" "${2-}"
      ARMATURE_NAME="$2"
      shift 2
      ;;
    --max-matrix-error)
      require_value "$1" "${2-}"
      MAX_MATRIX_ERROR="$2"
      shift 2
      ;;
    --blender)
      require_value "$1" "${2-}"
      BLENDER="$2"
      shift 2
      ;;
    --overwrite)
      ((OVERWRITE == 0)) || fail "Duplicate argument: $1"
      OVERWRITE=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      fail "Unknown argument: $1"
      ;;
  esac
done

[[ -f "$PYTHON_SCRIPT" ]] || fail "Backend script was not found: $PYTHON_SCRIPT"
[[ -f "$SOURCE_BLEND" && "$SOURCE_BLEND" == *.blend ]] || fail \
  "--source-blend must be an existing .blend: $SOURCE_BLEND"
[[ -n "$OUTPUT_BLEND" && "$OUTPUT_BLEND" == *.blend ]] || fail \
  "--output-blend must end in .blend"
(( ${#ROOT_MOTION_ACTIONS[@]} + ${#IN_PLACE_ACTIONS[@]} > 0 )) || fail \
  "Classify at least one Action."
case "$UP_AXIS" in
  X|Y|Z) ;;
  *) fail "--up-axis must be X, Y, or Z: $UP_AXIS" ;;
esac

SOURCE_BLEND="$(cd "$(dirname "$SOURCE_BLEND")" && pwd -P)/$(basename "$SOURCE_BLEND")"
mkdir -p "$(dirname "$OUTPUT_BLEND")"
OUTPUT_BLEND="$(cd "$(dirname "$OUTPUT_BLEND")" && pwd -P)/$(basename "$OUTPUT_BLEND")"
[[ "$SOURCE_BLEND" != "$OUTPUT_BLEND" ]] || fail "Input and output Blend must differ."
if [[ -e "$OUTPUT_BLEND" && $OVERWRITE -eq 0 ]]; then
  fail "Output already exists: $OUTPUT_BLEND (use --overwrite to replace it)"
fi
[[ ! -d "$OUTPUT_BLEND" ]] || fail "Output path is a directory: $OUTPUT_BLEND"

if [[ "$BLENDER" == */* ]]; then
  [[ -x "$BLENDER" ]] || fail "Blender executable is not executable: $BLENDER"
else
  BLENDER_PATH="$(command -v "$BLENDER" || true)"
  [[ -n "$BLENDER_PATH" ]] || fail "Blender executable was not found: $BLENDER"
  BLENDER="$BLENDER_PATH"
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/root-motion-bake.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
WORK_BLEND="$WORK_DIR/$(basename "$OUTPUT_BLEND")"

PYTHON_ARGS=(
  --output-blend "$WORK_BLEND"
  --root-bone "$ROOT_BONE"
  --motion-bone "$MOTION_BONE"
  --up-axis "$UP_AXIS"
  --max-matrix-error "$MAX_MATRIX_ERROR"
)
if [[ -n "$ARMATURE_NAME" ]]; then
  PYTHON_ARGS+=(--armature "$ARMATURE_NAME")
fi
if [[ ${#ROOT_MOTION_ACTIONS[@]} -gt 0 ]]; then
  for action_name in "${ROOT_MOTION_ACTIONS[@]}"; do
    PYTHON_ARGS+=(--root-motion-action "$action_name")
  done
fi
if [[ ${#IN_PLACE_ACTIONS[@]} -gt 0 ]]; then
  for action_name in "${IN_PLACE_ACTIONS[@]}"; do
    PYTHON_ARGS+=(--in-place-action "$action_name")
  done
fi

printf 'Baking Root Motion: %s\n' "$OUTPUT_BLEND"
"$BLENDER" --background "$SOURCE_BLEND" --python-exit-code 1 \
  --python "$PYTHON_SCRIPT" -- "${PYTHON_ARGS[@]}"

[[ -s "$WORK_BLEND" ]] || fail "Blender did not produce the output Blend."
if [[ -e "$OUTPUT_BLEND" && $OVERWRITE -eq 0 ]]; then
  fail "Output appeared while baking: $OUTPUT_BLEND"
fi
mv -f "$WORK_BLEND" "$OUTPUT_BLEND"
printf 'Created: %s\n' "$OUTPUT_BLEND"
