#!/usr/bin/env bash
set -euo pipefail
LC_COLLATE=C

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPOSITORY_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd -P)"
CASCADEUR_EXPORT_TOOL="$REPOSITORY_ROOT/tools/cascadeur/scripts/export_animation_fbx.py"
ROOT_MOTION_TOOL="$REPOSITORY_ROOT/tools/blender/scripts/bake_root_motion.sh"
IMPORT_SCRIPT="$SCRIPT_DIR/import_cascadeur_actions.py"
NORMALIZE_SCRIPT="$SCRIPT_DIR/normalize_cascadeur_armature.py"
ENCODE_SCRIPT="$SCRIPT_DIR/encode_cascadeur_multitake_fbx.py"
BLENDER_VALIDATOR="$SCRIPT_DIR/validate_cascadeur_multitake_fbx.py"
GODOT_VALIDATOR="$SCRIPT_DIR/validate_cascadeur_multitake_fbx.gd"
VALIDATION_PROJECT="$SCRIPT_DIR/../resources/validation-project/project.godot"

OUTPUT_FBX=""
ROOT_BONE="Root"
MOTION_BONE="Hips"
CASCADEUR=""
BLENDER="${BLENDER:-blender}"
GODOT="${GODOT:-godot}"
TIMEOUT="180"
MAX_POSITION_MAGNITUDE="10"
OVERWRITE=0
DRY_RUN=0
SOURCE_PATHS=()
SOURCE_POLICIES=()
TAKE_NAMES=()

usage() {
  cat <<'EOF'
Usage:
  build_cascadeur_multitake_fbx.sh \
    --root-motion-casc /path/to/action_001.casc [...] \
    --in-place-casc /path/to/idle.casc [...] \
    --output-fbx /path/to/animation.fbx [options]

Inputs (repeatable):
  --root-motion-casc FILE   Bake ground-plane displacement onto Root
  --in-place-casc FILE      Preserve the authored Root/Motion-bone motion

Required:
  --output-fbx FILE         Only persistent pipeline output

Options:
  --root-bone NAME          Existing skeleton Root; default: Root
  --motion-bone NAME        Locomotion carrier; may equal Root; default: Hips
  --cascadeur FILE          Cascadeur executable; auto-detected by default
  --blender FILE            Blender executable; default: $BLENDER or blender
  --godot FILE              Godot executable; default: $GODOT or godot
  --timeout SECONDS         Per-.casc Cascadeur export timeout; default: 180
  --max-position-magnitude METERS
                            Godot unit-regression limit; default: 10
  --dry-run                 Validate and print the deterministic build only
  --overwrite               Replace an existing final FBX
  -h, --help                Show this help

The Take name is the .casc filename stem. All inputs are sorted by Take name.
Every Take must be classified exactly once. No manifest, Blend, single-Take FBX,
or validation project is retained after a successful build.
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

resolve_executable() {
  local candidate="$1"
  local label="$2"
  local resolved=""
  if [[ "$candidate" == */* ]]; then
    [[ -x "$candidate" ]] || fail "$label executable is not executable: $candidate"
    resolved="$(cd "$(dirname "$candidate")" && pwd -P)/$(basename "$candidate")"
  else
    resolved="$(command -v "$candidate" || true)"
    [[ -n "$resolved" ]] || fail "$label executable was not found: $candidate"
  fi
  printf '%s' "$resolved"
}

while (($#)); do
  case "$1" in
    --root-motion-casc)
      require_value "$1" "${2-}"
      SOURCE_PATHS+=("$2")
      SOURCE_POLICIES+=("root-motion")
      shift 2
      ;;
    --in-place-casc)
      require_value "$1" "${2-}"
      SOURCE_PATHS+=("$2")
      SOURCE_POLICIES+=("in-place")
      shift 2
      ;;
    --output-fbx)
      require_value "$1" "${2-}"
      [[ -z "$OUTPUT_FBX" ]] || fail "Duplicate argument: $1"
      OUTPUT_FBX="$2"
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
    --cascadeur)
      require_value "$1" "${2-}"
      [[ -z "$CASCADEUR" ]] || fail "Duplicate argument: $1"
      CASCADEUR="$2"
      shift 2
      ;;
    --blender)
      require_value "$1" "${2-}"
      BLENDER="$2"
      shift 2
      ;;
    --godot)
      require_value "$1" "${2-}"
      GODOT="$2"
      shift 2
      ;;
    --timeout)
      require_value "$1" "${2-}"
      TIMEOUT="$2"
      shift 2
      ;;
    --max-position-magnitude)
      require_value "$1" "${2-}"
      MAX_POSITION_MAGNITUDE="$2"
      shift 2
      ;;
    --dry-run)
      ((DRY_RUN == 0)) || fail "Duplicate argument: $1"
      DRY_RUN=1
      shift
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

(( ${#SOURCE_PATHS[@]} > 0 )) || fail "Add at least one --root-motion-casc or --in-place-casc."
[[ -n "$OUTPUT_FBX" && "$OUTPUT_FBX" == *.fbx ]] || fail "--output-fbx must end in .fbx"
for required_file in \
  "$CASCADEUR_EXPORT_TOOL" \
  "$ROOT_MOTION_TOOL" \
  "$IMPORT_SCRIPT" \
  "$NORMALIZE_SCRIPT" \
  "$ENCODE_SCRIPT" \
  "$BLENDER_VALIDATOR" \
  "$GODOT_VALIDATOR" \
  "$VALIDATION_PROJECT"; do
  [[ -f "$required_file" ]] || fail "Workflow dependency is missing: $required_file"
done
command -v python3 >/dev/null || fail "python3 was not found."

TAKE_KEYS=()
for index in "${!SOURCE_PATHS[@]}"; do
  source_path="${SOURCE_PATHS[$index]}"
  [[ -f "$source_path" && "$source_path" == *.casc ]] || fail \
    "Input must be an existing .casc: $source_path"
  source_path="$(cd "$(dirname "$source_path")" && pwd -P)/$(basename "$source_path")"
  SOURCE_PATHS[$index]="$source_path"
  take_name="$(basename "$source_path")"
  take_name="${take_name%.*}"
  [[ "$take_name" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || fail \
    "Take name must use letters, digits, dot, underscore, or hyphen: $take_name"
  take_key="$(printf '%s' "$take_name" | tr '[:upper:]' '[:lower:]')"
  if ((${#TAKE_KEYS[@]} > 0)); then
    for existing_key in "${TAKE_KEYS[@]}"; do
      [[ "$existing_key" != "$take_key" ]] || fail \
        "Take names must be unique ignoring case: $take_name"
    done
  fi
  TAKE_NAMES+=("$take_name")
  TAKE_KEYS+=("$take_key")
done

# Bash 3.2-compatible stable lexical sort across all parallel arrays.
SOURCE_COUNT="${#SOURCE_PATHS[@]}"
for ((left = 0; left < SOURCE_COUNT; left++)); do
  for ((right = left + 1; right < SOURCE_COUNT; right++)); do
    if [[ "${TAKE_NAMES[$right]}" < "${TAKE_NAMES[$left]}" ]]; then
      temporary="${TAKE_NAMES[$left]}"
      TAKE_NAMES[$left]="${TAKE_NAMES[$right]}"
      TAKE_NAMES[$right]="$temporary"
      temporary="${SOURCE_PATHS[$left]}"
      SOURCE_PATHS[$left]="${SOURCE_PATHS[$right]}"
      SOURCE_PATHS[$right]="$temporary"
      temporary="${SOURCE_POLICIES[$left]}"
      SOURCE_POLICIES[$left]="${SOURCE_POLICIES[$right]}"
      SOURCE_POLICIES[$right]="$temporary"
    fi
  done
done

if [[ "$OUTPUT_FBX" != /* ]]; then
  OUTPUT_FBX="$(pwd -P)/$OUTPUT_FBX"
fi
OUTPUT_PARENT="$(dirname "$OUTPUT_FBX")"
if ((DRY_RUN == 0)); then
  mkdir -p "$OUTPUT_PARENT"
  OUTPUT_FBX="$(cd "$OUTPUT_PARENT" && pwd -P)/$(basename "$OUTPUT_FBX")"
fi
[[ ! -d "$OUTPUT_FBX" ]] || fail "Output path is a directory: $OUTPUT_FBX"
if [[ -e "$OUTPUT_FBX" && $OVERWRITE -eq 0 ]]; then
  fail "Output already exists: $OUTPUT_FBX (use --overwrite to replace it)"
fi
for source_path in "${SOURCE_PATHS[@]}"; do
  [[ "$source_path" != "$OUTPUT_FBX" ]] || fail "Input and output paths must differ."
done

BLENDER="$(resolve_executable "$BLENDER" "Blender")"
GODOT="$(resolve_executable "$GODOT" "Godot")"
if [[ -n "$CASCADEUR" ]]; then
  CASCADEUR="$(resolve_executable "$CASCADEUR" "Cascadeur")"
fi

printf '== Cascadeur Multi-Take FBX ==\n'
printf 'OUTPUT %s\n' "$OUTPUT_FBX"
printf 'TAKES  %d\n' "$SOURCE_COUNT"
for index in "${!TAKE_NAMES[@]}"; do
  printf 'INPUT  %-12s %-32s %s\n' \
    "${SOURCE_POLICIES[$index]}" "${TAKE_NAMES[$index]}" "${SOURCE_PATHS[$index]}"
done
if ((DRY_RUN == 1)); then
  printf 'DRY_RUN no files changed\n'
  exit 0
fi

WORK_DIR="$(mktemp -d "$OUTPUT_PARENT/.cascadeur-multitake.XXXXXX")"
PRESERVE_WORK_DIR=0
cleanup() {
  local status=$?
  trap - EXIT
  if ((PRESERVE_WORK_DIR == 1)); then
    printf 'Cascadeur state is unknown after timeout; work directory preserved: %s\n' \
      "$WORK_DIR" >&2
  else
    rm -rf -- "$WORK_DIR"
  fi
  exit "$status"
}
trap cleanup EXIT

EXPORT_DIR="$WORK_DIR/exports"
mkdir -p "$EXPORT_DIR"
EXPORTED_FBXS=()

printf '== 1/7 Export Cascadeur Scenes ==\n'
for index in "${!TAKE_NAMES[@]}"; do
  exported_fbx="$EXPORT_DIR/$(printf '%04d' "$index")-${TAKE_NAMES[$index]}.fbx"
  export_arguments=(
    --source-casc "${SOURCE_PATHS[$index]}"
    --output-fbx "$exported_fbx"
    --timeout "$TIMEOUT"
  )
  if [[ -n "$CASCADEUR" ]]; then
    export_arguments+=(--cascadeur "$CASCADEUR")
  fi
  set +e
  python3 "$CASCADEUR_EXPORT_TOOL" "${export_arguments[@]}"
  export_status=$?
  set -e
  if ((export_status != 0)); then
    if ((export_status == 8)); then
      PRESERVE_WORK_DIR=1
    fi
    exit "$export_status"
  fi
  [[ -s "$exported_fbx" ]] || fail "Cascadeur did not produce: $exported_fbx"
  EXPORTED_FBXS+=("$exported_fbx")
done

IMPORTED_BLEND="$WORK_DIR/imported.blend"
NORMALIZED_BLEND="$WORK_DIR/normalized.blend"
ROOT_MOTION_BLEND="$WORK_DIR/root_motion.blend"
STAGED_FBX="$WORK_DIR/animation.fbx"

printf '== 2/7 Import Actions ==\n'
import_arguments=(--output-blend "$IMPORTED_BLEND")
for index in "${!TAKE_NAMES[@]}"; do
  import_arguments+=(--source "${TAKE_NAMES[$index]}=${EXPORTED_FBXS[$index]}")
done
"$BLENDER" --background --factory-startup --python-exit-code 1 \
  --python "$IMPORT_SCRIPT" -- "${import_arguments[@]}"
[[ -s "$IMPORTED_BLEND" ]] || fail "Blender did not create the imported Action pack."

printf '== 3/7 Normalize Armature Units ==\n'
"$BLENDER" --background "$IMPORTED_BLEND" --python-exit-code 1 \
  --python "$NORMALIZE_SCRIPT" -- --output-blend "$NORMALIZED_BLEND"
[[ -s "$NORMALIZED_BLEND" ]] || fail "Blender did not create the normalized Action pack."

printf '== 4/7 Bake Root Motion ==\n'
root_motion_arguments=(
  --source-blend "$NORMALIZED_BLEND"
  --output-blend "$ROOT_MOTION_BLEND"
  --root-bone "$ROOT_BONE"
  --motion-bone "$MOTION_BONE"
  --up-axis Z
  --blender "$BLENDER"
)
for index in "${!TAKE_NAMES[@]}"; do
  if [[ "${SOURCE_POLICIES[$index]}" == "root-motion" ]]; then
    root_motion_arguments+=(--root-motion-action "${TAKE_NAMES[$index]}")
  else
    root_motion_arguments+=(--in-place-action "${TAKE_NAMES[$index]}")
  fi
done
"$ROOT_MOTION_TOOL" "${root_motion_arguments[@]}"
[[ -s "$ROOT_MOTION_BLEND" ]] || fail "Blender did not create the Root Motion Action pack."

printf '== 5/7 Encode Cascadeur-native Multi-Take FBX ==\n'
"$BLENDER" --background "$ROOT_MOTION_BLEND" --python-exit-code 1 \
  --python "$ENCODE_SCRIPT" -- \
  --template-fbx "${EXPORTED_FBXS[0]}" \
  --output-fbx "$STAGED_FBX" \
  --root-bone "$ROOT_BONE"
[[ -s "$STAGED_FBX" ]] || fail "The direct encoder did not create an FBX."

printf '== 6/7 Validate Blender Round Trip ==\n'
blender_validation_arguments=(
  --fbx "$STAGED_FBX"
  --root-bone "$ROOT_BONE"
  --motion-bone "$MOTION_BONE"
  --up-axis Z
)
for index in "${!TAKE_NAMES[@]}"; do
  if [[ "${SOURCE_POLICIES[$index]}" == "root-motion" ]]; then
    blender_validation_arguments+=(--root-motion-action "${TAKE_NAMES[$index]}")
  else
    blender_validation_arguments+=(--in-place-action "${TAKE_NAMES[$index]}")
  fi
done
"$BLENDER" --background "$ROOT_MOTION_BLEND" --python-exit-code 1 \
  --python "$BLENDER_VALIDATOR" -- "${blender_validation_arguments[@]}"

printf '== 7/7 Validate Godot Default Import ==\n'
GODOT_PROJECT="$WORK_DIR/godot-validation"
mkdir -p "$GODOT_PROJECT"
cp "$VALIDATION_PROJECT" "$GODOT_PROJECT/project.godot"
cp "$GODOT_VALIDATOR" "$GODOT_PROJECT/validate.gd"
cp "$STAGED_FBX" "$GODOT_PROJECT/animation.fbx"
"$GODOT" --headless --editor --path "$GODOT_PROJECT" --import
godot_validation_arguments=(
  --model-path res://animation.fbx
  --root-bone "$ROOT_BONE"
  --motion-bone "$MOTION_BONE"
  --max-position-magnitude "$MAX_POSITION_MAGNITUDE"
)
for index in "${!TAKE_NAMES[@]}"; do
  if [[ "${SOURCE_POLICIES[$index]}" == "root-motion" ]]; then
    godot_validation_arguments+=(--root-motion-take "${TAKE_NAMES[$index]}")
  else
    godot_validation_arguments+=(--in-place-take "${TAKE_NAMES[$index]}")
  fi
done
"$GODOT" --headless --editor --path "$GODOT_PROJECT" \
  --script res://validate.gd -- "${godot_validation_arguments[@]}"

if [[ -e "$OUTPUT_FBX" && $OVERWRITE -eq 0 ]]; then
  fail "Output appeared while building: $OUTPUT_FBX"
fi
mv -f "$STAGED_FBX" "$OUTPUT_FBX"
printf '== SUCCESS ==\n'
printf 'FBX   %s\n' "$OUTPUT_FBX"
printf 'TAKES %d\n' "$SOURCE_COUNT"
printf 'Persistent intermediates: none\n'
