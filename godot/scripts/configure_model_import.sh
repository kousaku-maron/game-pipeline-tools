#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
GDSCRIPT_PATH="$SCRIPT_DIR/configure_model_import.gd"
PROGRAM_NAME="$(basename "$0")"

PROJECT_DIR=""
MODEL_PATH=""
BONE_MAP_PATH=""
GODOT_COMMAND="${GODOT:-godot}"

usage() {
	cat <<EOF
Usage: $PROGRAM_NAME \\
  --project-dir DIR \\
  --model-path res://path/to/model.glb \\
  --bone-map-path res://path/to/vrm.tres \\
  [--godot FILE]

Options:
  --project-dir DIR       Target Godot project directory.
  --model-path PATH       VRM GLB path inside the project.
  --bone-map-path PATH    BoneMap resource path inside the project.
  --godot FILE            Godot executable. Defaults to \$GODOT or godot.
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

	case "$relative_path" in
		*"$suffix") ;;
		*) fail "$option must end with $suffix: $value" ;;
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
		--godot)
			require_value "$1" "${2-}"
			[[ "$GODOT_COMMAND" == "${GODOT:-godot}" ]] || fail "Duplicate argument: $1"
			GODOT_COMMAND="$2"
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

[[ -d "$PROJECT_DIR" ]] || fail "Godot project directory was not found: $PROJECT_DIR"
PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd -P)"
[[ -f "$PROJECT_DIR/project.godot" ]] || fail "project.godot was not found in: $PROJECT_DIR"
[[ -f "$GDSCRIPT_PATH" ]] || fail "Backend GDScript was not found: $GDSCRIPT_PATH"

MODEL_RELATIVE_PATH="$(validate_resource_path --model-path "$MODEL_PATH" .glb)"
BONE_MAP_RELATIVE_PATH="$(validate_resource_path --bone-map-path "$BONE_MAP_PATH" .tres)"

[[ -f "$PROJECT_DIR/$MODEL_RELATIVE_PATH" ]] || fail "Model was not found: $PROJECT_DIR/$MODEL_RELATIVE_PATH"
[[ -f "$PROJECT_DIR/$BONE_MAP_RELATIVE_PATH" ]] || fail "BoneMap was not found: $PROJECT_DIR/$BONE_MAP_RELATIVE_PATH"

GODOT_EXECUTABLE="$(resolve_executable "$GODOT_COMMAND")"

exec "$GODOT_EXECUTABLE" \
	--headless \
	--editor \
	--path "$PROJECT_DIR" \
	--script "$GDSCRIPT_PATH" \
	-- \
	--model-path "$MODEL_PATH" \
	--bone-map-path "$BONE_MAP_PATH"
