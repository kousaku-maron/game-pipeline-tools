#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SOURCE_BLEND=""
OUTPUT_DIR=""
BLENDER="${BLENDER:-blender}"
RESOLUTION="2048"
PADDING="0.12"
FRONT_AXIS="-Y"
UP_AXIS="+Z"
OVERWRITE=0
OBJECT_NAMES=()
COLLECTION_NAMES=()
EXCLUDED_OBJECT_NAMES=()

usage() {
  cat <<'EOF'
Usage:
  render_model_turnaround.sh \
    --source-blend FILE \
    --output-dir DIR [options]

Required:
  --source-blend FILE     Blend containing the model to render
  --output-dir DIR        Directory for the five output PNG files

Orientation:
  --front-axis AXIS       Direction the model faces; default: -Y
  --up-axis AXIS          Model up direction; default: +Z
                          AXIS: +X, -X, +Y, -Y, +Z, or -Z

Selection:
  --object NAME           Render only this mesh object; repeat as needed
  --collection NAME       Render meshes in this collection; repeat as needed
  --exclude-object NAME   Exclude this mesh object; repeat as needed

Rendering:
  --resolution PIXELS     Width and height of each view; default: 2048
  --padding RATIO         Frame padding around the model; default: 0.12
  --blender FILE          Blender executable; default: $BLENDER or blender
  --overwrite             Replace only the five generated PNG files
  -h, --help              Show this help

Outputs:
  front.png
  left.png
  back.png
  right.png
  model_4view_2x2.png
EOF
}

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

require_value() {
  local option="$1"
  local value="${2:-}"
  [[ -n "$value" ]] || fail "$option requires a value"
}

while (($#)); do
  case "$1" in
    --source-blend)
      require_value "$1" "${2:-}"
      SOURCE_BLEND="$2"
      shift 2
      ;;
    --source-blend=*) SOURCE_BLEND="${1#*=}"; shift ;;
    --output-dir)
      require_value "$1" "${2:-}"
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --output-dir=*) OUTPUT_DIR="${1#*=}"; shift ;;
    --blender)
      require_value "$1" "${2:-}"
      BLENDER="$2"
      shift 2
      ;;
    --blender=*) BLENDER="${1#*=}"; shift ;;
    --resolution)
      require_value "$1" "${2:-}"
      RESOLUTION="$2"
      shift 2
      ;;
    --resolution=*) RESOLUTION="${1#*=}"; shift ;;
    --padding)
      require_value "$1" "${2:-}"
      PADDING="$2"
      shift 2
      ;;
    --padding=*) PADDING="${1#*=}"; shift ;;
    --front-axis)
      require_value "$1" "${2:-}"
      FRONT_AXIS="$2"
      shift 2
      ;;
    --front-axis=*) FRONT_AXIS="${1#*=}"; shift ;;
    --up-axis)
      require_value "$1" "${2:-}"
      UP_AXIS="$2"
      shift 2
      ;;
    --up-axis=*) UP_AXIS="${1#*=}"; shift ;;
    --object)
      require_value "$1" "${2:-}"
      OBJECT_NAMES+=("$2")
      shift 2
      ;;
    --object=*) OBJECT_NAMES+=("${1#*=}"); shift ;;
    --collection)
      require_value "$1" "${2:-}"
      COLLECTION_NAMES+=("$2")
      shift 2
      ;;
    --collection=*) COLLECTION_NAMES+=("${1#*=}"); shift ;;
    --exclude-object)
      require_value "$1" "${2:-}"
      EXCLUDED_OBJECT_NAMES+=("$2")
      shift 2
      ;;
    --exclude-object=*) EXCLUDED_OBJECT_NAMES+=("${1#*=}"); shift ;;
    --overwrite) OVERWRITE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

[[ -f "$SOURCE_BLEND" && "$SOURCE_BLEND" == *.blend ]] || fail \
  "--source-blend must be an existing .blend: $SOURCE_BLEND"
[[ -n "$OUTPUT_DIR" ]] || fail "--output-dir is required"
[[ "$RESOLUTION" =~ ^[1-9][0-9]*$ ]] || fail \
  "--resolution must be a positive integer: $RESOLUTION"
[[ "$PADDING" =~ ^([0-9]+([.][0-9]*)?|[.][0-9]+)$ ]] || fail \
  "--padding must be a non-negative number: $PADDING"

SOURCE_BLEND="$(cd "$(dirname "$SOURCE_BLEND")" && pwd)/$(basename "$SOURCE_BLEND")"
OUTPUT_PARENT="$(dirname "$OUTPUT_DIR")"
mkdir -p "$OUTPUT_PARENT"
OUTPUT_DIR="$(cd "$OUTPUT_PARENT" && pwd)/$(basename "$OUTPUT_DIR")"
[[ "$OUTPUT_DIR" != "/" ]] || fail "--output-dir must not be the filesystem root"
[[ ! -e "$OUTPUT_DIR" || -d "$OUTPUT_DIR" ]] || fail \
  "--output-dir exists and is not a directory: $OUTPUT_DIR"

if [[ "$BLENDER" == */* ]]; then
  [[ -x "$BLENDER" ]] || fail "Blender executable does not exist: $BLENDER"
else
  BLENDER_PATH="$(command -v "$BLENDER" || true)"
  if [[ -z "$BLENDER_PATH" && "$BLENDER" == "blender" ]]; then
    MACOS_BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
    [[ ! -x "$MACOS_BLENDER" ]] || BLENDER_PATH="$MACOS_BLENDER"
  fi
  [[ -n "$BLENDER_PATH" ]] || fail "Blender executable was not found: $BLENDER"
  BLENDER="$BLENDER_PATH"
fi

OUTPUT_NAMES=(
  "front.png"
  "left.png"
  "back.png"
  "right.png"
  "model_4view_2x2.png"
)

if [[ -d "$OUTPUT_DIR" ]]; then
  for name in "${OUTPUT_NAMES[@]}"; do
    [[ ! -d "$OUTPUT_DIR/$name" ]] || fail \
      "Generated output path is currently a directory: $OUTPUT_DIR/$name"
  done
fi

if [[ -d "$OUTPUT_DIR" && $OVERWRITE -eq 0 ]]; then
  for name in "${OUTPUT_NAMES[@]}"; do
    [[ ! -e "$OUTPUT_DIR/$name" ]] || fail \
      "Output already exists: $OUTPUT_DIR/$name (use --overwrite to replace it)"
  done
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/model-turnaround.XXXXXX")"
cleanup() {
  if [[ -n "${WORK_DIR:-}" && -d "$WORK_DIR" ]]; then
    rm -rf -- "$WORK_DIR"
  fi
}
trap cleanup EXIT
WORK_OUTPUT="$WORK_DIR/output"
mkdir -p "$WORK_OUTPUT"

PYTHON_ARGS=(
  --output "$WORK_OUTPUT"
  --resolution "$RESOLUTION"
  --padding "$PADDING"
  "--front-axis=$FRONT_AXIS"
  "--up-axis=$UP_AXIS"
)
if ((${#OBJECT_NAMES[@]})); then
  for name in "${OBJECT_NAMES[@]}"; do
    PYTHON_ARGS+=(--object "$name")
  done
fi
if ((${#COLLECTION_NAMES[@]})); then
  for name in "${COLLECTION_NAMES[@]}"; do
    PYTHON_ARGS+=(--collection "$name")
  done
fi
if ((${#EXCLUDED_OBJECT_NAMES[@]})); then
  for name in "${EXCLUDED_OBJECT_NAMES[@]}"; do
    PYTHON_ARGS+=(--exclude-object "$name")
  done
fi

echo "Rendering model turnaround: $SOURCE_BLEND"
"$BLENDER" --background "$SOURCE_BLEND" \
  --python-exit-code 1 \
  --python "$SCRIPT_DIR/render_model_turnaround.py" \
  -- "${PYTHON_ARGS[@]}"

for name in "${OUTPUT_NAMES[@]}"; do
  [[ -s "$WORK_OUTPUT/$name" ]] || fail \
    "Blender did not produce a valid output: $name"
done

mkdir -p "$OUTPUT_DIR"
if [[ $OVERWRITE -eq 0 ]]; then
  for name in "${OUTPUT_NAMES[@]}"; do
    [[ ! -e "$OUTPUT_DIR/$name" ]] || fail \
      "Output appeared while rendering: $OUTPUT_DIR/$name"
  done
fi
for name in "${OUTPUT_NAMES[@]}"; do
  mv -f "$WORK_OUTPUT/$name" "$OUTPUT_DIR/$name"
done

echo "Created model turnaround: $OUTPUT_DIR"
