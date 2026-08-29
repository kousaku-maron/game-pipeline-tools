#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
GDSCRIPT_PATH="$SCRIPT_DIR/configure_model_import.gd"
PROGRAM_NAME="$(basename "$0")"

PROJECT_DIR=""
MODEL_PATH=""
BONE_MAP_PATH=""
REST_POSE_LIBRARY_PATH=""
REST_POSE_ANIMATION="RESET"
REST_POSE_ANIMATION_WAS_SET=0
ANIMATION_TRIMMING=""
GODOT_COMMAND="${GODOT:-godot}"
GODOT_WAS_SET=0

usage() {
	cat <<EOF
Usage: $PROGRAM_NAME \\
  --project-dir DIR \\
  --model-path res://path/to/model.fbx \\
  --bone-map-path res://path/to/bone_map.tres \\
  [--rest-pose-library-path res://path/to/rest_pose.tres] \\
  [--rest-pose-animation RESET] \\
  [--animation-trimming true|false] \\
  [--godot FILE]

Options:
  --project-dir DIR             Target Godot project directory.
  --model-path PATH             FBX or GLB model path inside the project.
  --bone-map-path PATH          BoneMap resource path inside the project.
  --rest-pose-library-path PATH Optional external AnimationLibrary for Rest Fixer.
  --rest-pose-animation NAME    Animation in the Rest library. Default: RESET.
  --animation-trimming BOOL     Explicitly set animation trimming true or false.
  --godot FILE                  Godot executable. Defaults to \$GODOT or godot.
  -h, --help                    Show this help.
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
	if [[ -n "$suffix" && "$relative_path" != *"$suffix" ]]; then
		fail "$option must end with $suffix: $value"
	fi
	printf '%s' "$relative_path"
}

validate_model_resource_path() {
	local value="$1"
	local relative_path=""
	relative_path="$(validate_resource_path --model-path "$value" '')"
	case "$relative_path" in
		*.fbx | *.FBX | *.glb | *.GLB)
			;;
		*)
			fail "--model-path must end with .fbx or .glb: $value"
			;;
	esac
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

while (($# > 0)); do
	case "$1" in
		--project-dir)
			require_value "$1" "${2-}"
			[[ -z "$PROJECT_DIR" ]] || fail "Duplicate argument: $1"
			PROJECT_DIR="$2"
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
		--rest-pose-library-path)
			require_value "$1" "${2-}"
			[[ -z "$REST_POSE_LIBRARY_PATH" ]] || fail "Duplicate argument: $1"
			REST_POSE_LIBRARY_PATH="$2"
			shift 2
			;;
		--rest-pose-animation)
			require_value "$1" "${2-}"
			((REST_POSE_ANIMATION_WAS_SET == 0)) || fail "Duplicate argument: $1"
			REST_POSE_ANIMATION="$2"
			REST_POSE_ANIMATION_WAS_SET=1
			shift 2
			;;
		--animation-trimming)
			require_value "$1" "${2-}"
			[[ -z "$ANIMATION_TRIMMING" ]] || fail "Duplicate argument: $1"
			[[ "$2" == true || "$2" == false ]] || fail "$1 must be true or false: $2"
			ANIMATION_TRIMMING="$2"
			shift 2
			;;
		--godot)
			require_value "$1" "${2-}"
			((GODOT_WAS_SET == 0)) || fail "Duplicate argument: $1"
			GODOT_COMMAND="$2"
			GODOT_WAS_SET=1
			shift 2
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
[[ -n "$MODEL_PATH" ]] || fail "Missing required argument: --model-path"
[[ -n "$BONE_MAP_PATH" ]] || fail "Missing required argument: --bone-map-path"
if ((REST_POSE_ANIMATION_WAS_SET == 1)) && [[ -z "$REST_POSE_LIBRARY_PATH" ]]; then
	fail "--rest-pose-animation requires --rest-pose-library-path"
fi

[[ -d "$PROJECT_DIR" ]] || fail "Godot project directory was not found: $PROJECT_DIR"
PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd -P)"
[[ -f "$PROJECT_DIR/project.godot" ]] || fail "project.godot was not found in: $PROJECT_DIR"
[[ -f "$GDSCRIPT_PATH" ]] || fail "Backend GDScript was not found: $GDSCRIPT_PATH"

MODEL_RELATIVE_PATH="$(validate_model_resource_path "$MODEL_PATH")"
BONE_MAP_RELATIVE_PATH="$(validate_resource_path --bone-map-path "$BONE_MAP_PATH" .tres)"
REST_POSE_LIBRARY_RELATIVE_PATH=""
if [[ -n "$REST_POSE_LIBRARY_PATH" ]]; then
	REST_POSE_LIBRARY_RELATIVE_PATH="$(
		validate_resource_path --rest-pose-library-path "$REST_POSE_LIBRARY_PATH" .tres
	)"
fi

[[ -f "$PROJECT_DIR/$MODEL_RELATIVE_PATH" ]] || fail "Model was not found: $PROJECT_DIR/$MODEL_RELATIVE_PATH"
[[ -f "$PROJECT_DIR/$BONE_MAP_RELATIVE_PATH" ]] || fail "BoneMap was not found: $PROJECT_DIR/$BONE_MAP_RELATIVE_PATH"
if [[ -n "$REST_POSE_LIBRARY_RELATIVE_PATH" ]]; then
	[[ -f "$PROJECT_DIR/$REST_POSE_LIBRARY_RELATIVE_PATH" ]] || fail \
		"Rest pose AnimationLibrary was not found: $PROJECT_DIR/$REST_POSE_LIBRARY_RELATIVE_PATH"
fi

GODOT_EXECUTABLE="$(resolve_executable "$GODOT_COMMAND")"
GODOT_ARGUMENTS=(
	--headless
	--editor
	--path "$PROJECT_DIR"
	--script "$GDSCRIPT_PATH"
	--
	--model-path "$MODEL_PATH"
	--bone-map-path "$BONE_MAP_PATH"
)
if [[ -n "$REST_POSE_LIBRARY_PATH" ]]; then
	GODOT_ARGUMENTS+=(
		--rest-pose-library-path "$REST_POSE_LIBRARY_PATH"
		--rest-pose-animation "$REST_POSE_ANIMATION"
	)
fi
if [[ -n "$ANIMATION_TRIMMING" ]]; then
	GODOT_ARGUMENTS+=(--animation-trimming "$ANIMATION_TRIMMING")
fi

CONFIGURE_WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/configure-model-import.XXXXXX")"
trap 'rm -rf "$CONFIGURE_WORK_DIR"' EXIT
CONFIGURE_SUCCESS_MARKER="$CONFIGURE_WORK_DIR/success"
env \
	CONFIGURE_MODEL_IMPORT_SUCCESS_MARKER="$CONFIGURE_SUCCESS_MARKER" \
	"$GODOT_EXECUTABLE" "${GODOT_ARGUMENTS[@]}"
[[ -f "$CONFIGURE_SUCCESS_MARKER" ]] || fail "Godot import configuration did not complete successfully."
