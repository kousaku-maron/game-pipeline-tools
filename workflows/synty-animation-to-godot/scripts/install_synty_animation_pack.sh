#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
WORKFLOW_DIR="$(cd "$SCRIPT_DIR/.." && pwd -P)"
REPOSITORY_ROOT="$(cd "$WORKFLOW_DIR/../.." && pwd -P)"
CONFIGURE_TOOL="$REPOSITORY_ROOT/tools/godot/scripts/configure_model_import.sh"
VALIDATOR_SCRIPT="$SCRIPT_DIR/validate_synty_animation_pack.gd"
PROFILE_DIR="$REPOSITORY_ROOT/resources/godot/skeleton_profiles/synty_polygon"
DEFAULT_BONE_MAP_REFERENCE="$PROFILE_DIR/bone_map.tres"
DEFAULT_REST_POSE_REFERENCE="$PROFILE_DIR/rest_pose.tres"
PROGRAM_NAME="$(basename "$0")"

PROJECT_DIR=""
SOURCE_FBX=""
MODEL_PATH=""
BONE_MAP_PATH=""
REST_POSE_PATH=""
EXPECTED_TAKES=""
GODOT_COMMAND="${GODOT:-godot}"
GODOT_WAS_SET=0
DRY_RUN=0
OVERWRITE=0

usage() {
	cat <<EOF
Usage: $PROGRAM_NAME \\
  --project-dir DIR \\
  --source-fbx FILE \\
  --model-path res://path/to/animation_pack.fbx \\
  --bone-map-path res://path/to/synty_bone_map.tres \\
  --rest-pose-path res://path/to/synty_rest_pose.tres \\
  [--expected-takes COUNT] [--godot FILE] [--dry-run] [--overwrite]

Copy one validated Synty Multi-Take FBX and the shared canonical profile
resources into an explicit Godot project, configure BoneMap/RESET/trimming,
reimport, and validate the imported scene.

Options:
  --project-dir DIR       Target Godot project containing project.godot.
  --source-fbx FILE       Generated strict Synty Multi-Take FBX.
  --model-path PATH       Destination res:// path for the FBX.
  --bone-map-path PATH    Destination res:// path for the canonical BoneMap.
  --rest-pose-path PATH   Destination res:// path for the local RESET library.
  --expected-takes COUNT  Validate the exact imported animation count.
  --godot FILE            Godot executable. Defaults to \$GODOT or godot.
  --dry-run               Resolve and validate all targets without writing.
  --overwrite             Replace differing files already at target paths.
  -h, --help              Show this help.
EOF
}

fail() {
	printf 'Error: %s\n' "$1" >&2
	exit 1
}

require_value() {
	local option="$1"
	local value="${2-}"
	if [[ -z "$value" || "$value" == --* ]]; then
		fail "Missing value for $option."
	fi
}

validate_resource_path() {
	local option="$1"
	local value="$2"
	local suffix="$3"
	local relative_path=""
	[[ "$value" == res://* ]] || fail "$option must start with res://: $value"
	relative_path="${value#res://}"
	[[ -n "$relative_path" ]] || fail "$option must identify a file: $value"
	case "$relative_path" in
		/* | *\\*)
			fail "$option must use a normalized res:// path: $value"
			;;
	esac
	case "/$relative_path/" in
		*/../* | */./*)
			fail "$option must not contain . or .. path segments: $value"
			;;
	esac
	[[ "$relative_path" == *"$suffix" ]] || fail "$option must end with $suffix: $value"
	printf '%s' "$relative_path"
}

resolve_executable() {
	local candidate="$1"
	local resolved=""
	case "$candidate" in
		*/*)
			[[ -x "$candidate" ]] || fail "Godot executable is not executable: $candidate"
			resolved="$candidate"
			;;
		*)
			resolved="$(command -v "$candidate" || true)"
			[[ -n "$resolved" ]] || fail "Godot executable was not found: $candidate"
			;;
	esac
	printf '%s' "$resolved"
}

validate_copy_target() {
	local source="$1"
	local destination="$2"
	local label="$3"
	if [[ -d "$destination" ]]; then
		fail "$label target is a directory: $destination"
	fi
	if [[ -f "$destination" ]] && ! cmp -s "$source" "$destination" && ((OVERWRITE == 0)); then
		fail "$label target differs: $destination (use --overwrite to replace it)"
	fi
}

copy_if_needed() {
	local source="$1"
	local destination="$2"
	local label="$3"
	if [[ -f "$destination" ]] && cmp -s "$source" "$destination"; then
		printf 'Unchanged %s: %s\n' "$label" "$destination"
		return
	fi
	mkdir -p "$(dirname "$destination")"
	cp -p "$source" "$destination"
	printf 'Installed %s: %s\n' "$label" "$destination"
}

while (($# > 0)); do
	case "$1" in
		--project-dir)
			require_value "$1" "${2-}"
			[[ -z "$PROJECT_DIR" ]] || fail "Duplicate argument: $1"
			PROJECT_DIR="$2"
			shift 2
			;;
		--source-fbx)
			require_value "$1" "${2-}"
			[[ -z "$SOURCE_FBX" ]] || fail "Duplicate argument: $1"
			SOURCE_FBX="$2"
			shift 2
			;;
		--model-path)
			require_value "$1" "${2-}"
			[[ -z "$MODEL_PATH" ]] || fail "Duplicate argument: $1"
			MODEL_PATH="$2"
			shift 2
			;;
		--bone-map-path)
			require_value "$1" "${2-}"
			[[ -z "$BONE_MAP_PATH" ]] || fail "Duplicate argument: $1"
			BONE_MAP_PATH="$2"
			shift 2
			;;
		--rest-pose-path)
			require_value "$1" "${2-}"
			[[ -z "$REST_POSE_PATH" ]] || fail "Duplicate argument: $1"
			REST_POSE_PATH="$2"
			shift 2
			;;
		--expected-takes)
			require_value "$1" "${2-}"
			[[ -z "$EXPECTED_TAKES" ]] || fail "Duplicate argument: $1"
			[[ "$2" =~ ^[1-9][0-9]*$ ]] || fail "$1 must be a positive integer: $2"
			EXPECTED_TAKES="$2"
			shift 2
			;;
		--godot)
			require_value "$1" "${2-}"
			((GODOT_WAS_SET == 0)) || fail "Duplicate argument: $1"
			GODOT_COMMAND="$2"
			GODOT_WAS_SET=1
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
		-h | --help)
			usage
			exit 0
			;;
		*)
			fail "Unknown argument: $1"
			;;
	esac
done

[[ -n "$PROJECT_DIR" ]] || fail "Missing required argument: --project-dir"
[[ -n "$SOURCE_FBX" ]] || fail "Missing required argument: --source-fbx"
[[ -n "$MODEL_PATH" ]] || fail "Missing required argument: --model-path"
[[ -n "$BONE_MAP_PATH" ]] || fail "Missing required argument: --bone-map-path"
[[ -n "$REST_POSE_PATH" ]] || fail "Missing required argument: --rest-pose-path"
[[ -d "$PROJECT_DIR" ]] || fail "Godot project directory was not found: $PROJECT_DIR"
PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd -P)"
[[ -f "$PROJECT_DIR/project.godot" ]] || fail "project.godot was not found: $PROJECT_DIR"
[[ -f "$SOURCE_FBX" ]] || fail "Source FBX was not found: $SOURCE_FBX"
[[ "$SOURCE_FBX" == *.fbx || "$SOURCE_FBX" == *.FBX ]] || fail "--source-fbx must end in .fbx"
SOURCE_FBX="$(cd "$(dirname "$SOURCE_FBX")" && pwd -P)/$(basename "$SOURCE_FBX")"
[[ -f "$DEFAULT_BONE_MAP_REFERENCE" ]] || fail "Canonical BoneMap was not found: $DEFAULT_BONE_MAP_REFERENCE"
[[ -f "$DEFAULT_REST_POSE_REFERENCE" ]] || fail \
	"Local REST reference was not found: $DEFAULT_REST_POSE_REFERENCE. Generate it as documented in README.md."
[[ -x "$CONFIGURE_TOOL" ]] || fail "Godot configure tool is not executable: $CONFIGURE_TOOL"
[[ -f "$VALIDATOR_SCRIPT" ]] || fail "Validator was not found: $VALIDATOR_SCRIPT"

MODEL_RELATIVE_PATH="$(validate_resource_path --model-path "$MODEL_PATH" .fbx)"
BONE_MAP_RELATIVE_PATH="$(validate_resource_path --bone-map-path "$BONE_MAP_PATH" .tres)"
REST_POSE_RELATIVE_PATH="$(validate_resource_path --rest-pose-path "$REST_POSE_PATH" .tres)"
if [[ "$MODEL_RELATIVE_PATH" == "$BONE_MAP_RELATIVE_PATH" || \
	"$MODEL_RELATIVE_PATH" == "$REST_POSE_RELATIVE_PATH" || \
	"$BONE_MAP_RELATIVE_PATH" == "$REST_POSE_RELATIVE_PATH" ]]; then
	fail "Model, BoneMap, and REST destination paths must be different."
fi

MODEL_DESTINATION="$PROJECT_DIR/$MODEL_RELATIVE_PATH"
BONE_MAP_DESTINATION="$PROJECT_DIR/$BONE_MAP_RELATIVE_PATH"
REST_POSE_DESTINATION="$PROJECT_DIR/$REST_POSE_RELATIVE_PATH"
validate_copy_target "$SOURCE_FBX" "$MODEL_DESTINATION" "FBX"
validate_copy_target "$DEFAULT_BONE_MAP_REFERENCE" "$BONE_MAP_DESTINATION" "BoneMap"
validate_copy_target "$DEFAULT_REST_POSE_REFERENCE" "$REST_POSE_DESTINATION" "REST pose"

GODOT_EXECUTABLE="$(resolve_executable "$GODOT_COMMAND")"
printf 'PROJECT_DIR %s\n' "$PROJECT_DIR"
printf 'SOURCE_FBX %s\n' "$SOURCE_FBX"
printf 'MODEL_DESTINATION %s\n' "$MODEL_DESTINATION"
printf 'BONE_MAP_DESTINATION %s\n' "$BONE_MAP_DESTINATION"
printf 'REST_POSE_DESTINATION %s\n' "$REST_POSE_DESTINATION"
if ((DRY_RUN == 1)); then
	printf 'DRY_RUN no files written\n'
	exit 0
fi

copy_if_needed "$SOURCE_FBX" "$MODEL_DESTINATION" "FBX"
copy_if_needed "$DEFAULT_BONE_MAP_REFERENCE" "$BONE_MAP_DESTINATION" "BoneMap"
copy_if_needed "$DEFAULT_REST_POSE_REFERENCE" "$REST_POSE_DESTINATION" "REST pose"

"$CONFIGURE_TOOL" \
	--project-dir "$PROJECT_DIR" \
	--model-path "$MODEL_PATH" \
	--bone-map-path "$BONE_MAP_PATH" \
	--rest-pose-library-path "$REST_POSE_PATH" \
	--rest-pose-animation RESET \
	--animation-trimming false \
	--godot "$GODOT_EXECUTABLE"

VALIDATOR_ARGUMENTS=(
	--headless
	--editor
	--path "$PROJECT_DIR"
	--script "$VALIDATOR_SCRIPT"
	--
	--model-path "$MODEL_PATH"
	--bone-map-path "$BONE_MAP_PATH"
	--rest-pose-library-path "$REST_POSE_PATH"
)
if [[ -n "$EXPECTED_TAKES" ]]; then
	VALIDATOR_ARGUMENTS+=(--expected-takes "$EXPECTED_TAKES")
fi
VALIDATION_WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/synty-godot-validation.XXXXXX")"
trap 'rm -rf "$VALIDATION_WORK_DIR"' EXIT
VALIDATION_SUCCESS_MARKER="$VALIDATION_WORK_DIR/success"
env \
	SYNTY_VALIDATION_SUCCESS_MARKER="$VALIDATION_SUCCESS_MARKER" \
	"$GODOT_EXECUTABLE" "${VALIDATOR_ARGUMENTS[@]}"
[[ -f "$VALIDATION_SUCCESS_MARKER" ]] || fail "Godot validation did not complete successfully."

printf 'SYNTY_INSTALL_SUCCESS model=%s\n' "$MODEL_PATH"
