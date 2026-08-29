#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PYTHON_SCRIPT="$SCRIPT_DIR/build_synty_multitake_fbx.py"
PROGRAM_NAME="$(basename "$0")"

SOURCE_DIR=""
OUTPUT_FBX=""
TEMPLATE_FBX=""
EXPECTED_TAKES=""
BLENDER_COMMAND="${BLENDER:-blender}"
BLENDER_WAS_SET=0
DRY_RUN=0
OVERWRITE=0

usage() {
	cat <<EOF
Usage: $PROGRAM_NAME \\
  --source-dir DIR \\
  --output-fbx FILE \\
  [--template-fbx FILE] \\
  [--expected-takes COUNT] \\
  [--blender FILE] \\
  [--dry-run] [--overwrite]

Build one strict 52-bone Synty Polygon Multi-Take FBX from every FBX found
recursively below an exact source directory. Blender supplies only its binary
FBX codec; source animations are not imported, sampled, baked, or re-exported.

Options:
  --source-dir DIR        Exact root to scan recursively for source FBXs.
  --output-fbx FILE       Multi-Take FBX to create.
  --template-fbx FILE     Canonical 52-bone FBX. Defaults to the first 52-bone
                          source in stable path order.
  --expected-takes COUNT  Fail unless the discovered source count matches.
  --blender FILE          Blender executable. Defaults to \$BLENDER or blender.
  --dry-run               Fully parse and validate without writing output.
  --overwrite             Replace an existing output FBX.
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

resolve_executable() {
	local candidate="$1"
	local resolved=""
	case "$candidate" in
		*/*)
			[[ -x "$candidate" ]] || fail "Blender executable is not executable: $candidate"
			resolved="$candidate"
			;;
		*)
			resolved="$(command -v "$candidate" || true)"
			[[ -n "$resolved" ]] || fail "Blender executable was not found: $candidate"
			;;
	esac
	printf '%s' "$resolved"
}

while (($# > 0)); do
	case "$1" in
		--source-dir)
			require_value "$1" "${2-}"
			[[ -z "$SOURCE_DIR" ]] || fail "Duplicate argument: $1"
			SOURCE_DIR="$2"
			shift 2
			;;
		--output-fbx)
			require_value "$1" "${2-}"
			[[ -z "$OUTPUT_FBX" ]] || fail "Duplicate argument: $1"
			OUTPUT_FBX="$2"
			shift 2
			;;
		--template-fbx)
			require_value "$1" "${2-}"
			[[ -z "$TEMPLATE_FBX" ]] || fail "Duplicate argument: $1"
			TEMPLATE_FBX="$2"
			shift 2
			;;
		--expected-takes)
			require_value "$1" "${2-}"
			[[ -z "$EXPECTED_TAKES" ]] || fail "Duplicate argument: $1"
			[[ "$2" =~ ^[1-9][0-9]*$ ]] || fail "--expected-takes must be a positive integer: $2"
			EXPECTED_TAKES="$2"
			shift 2
			;;
		--blender)
			require_value "$1" "${2-}"
			((BLENDER_WAS_SET == 0)) || fail "Duplicate argument: $1"
			BLENDER_COMMAND="$2"
			BLENDER_WAS_SET=1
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

[[ -n "$SOURCE_DIR" ]] || fail "Missing required argument: --source-dir"
[[ -n "$OUTPUT_FBX" ]] || fail "Missing required argument: --output-fbx"
[[ -d "$SOURCE_DIR" ]] || fail "Source directory was not found: $SOURCE_DIR"
[[ "$OUTPUT_FBX" == *.fbx || "$OUTPUT_FBX" == *.FBX ]] || fail "--output-fbx must end in .fbx"
[[ -f "$PYTHON_SCRIPT" ]] || fail "Backend script was not found: $PYTHON_SCRIPT"

SOURCE_DIR="$(cd "$SOURCE_DIR" && pwd -P)"
if [[ -n "$TEMPLATE_FBX" ]]; then
	[[ -f "$TEMPLATE_FBX" ]] || fail "Template FBX was not found: $TEMPLATE_FBX"
	TEMPLATE_FBX="$(cd "$(dirname "$TEMPLATE_FBX")" && pwd -P)/$(basename "$TEMPLATE_FBX")"
fi

OUTPUT_PARENT="$(dirname "$OUTPUT_FBX")"
if ((DRY_RUN == 0)); then
	mkdir -p "$OUTPUT_PARENT"
fi
if [[ -d "$OUTPUT_PARENT" ]]; then
	OUTPUT_FBX="$(cd "$OUTPUT_PARENT" && pwd -P)/$(basename "$OUTPUT_FBX")"
elif [[ "$OUTPUT_FBX" != /* ]]; then
	OUTPUT_FBX="$(pwd -P)/$OUTPUT_FBX"
fi
if [[ -e "$OUTPUT_FBX" && $OVERWRITE -eq 0 && $DRY_RUN -eq 0 ]]; then
	fail "Output already exists: $OUTPUT_FBX (use --overwrite to replace it)"
fi
[[ ! -d "$OUTPUT_FBX" ]] || fail "Output path is a directory: $OUTPUT_FBX"

BLENDER_EXECUTABLE="$(resolve_executable "$BLENDER_COMMAND")"

if ((DRY_RUN == 1)); then
	env \
		SOURCE_DIR="$SOURCE_DIR" \
		FBX_OUTPUT="$OUTPUT_FBX" \
		EXCLUDED_FBX="$OUTPUT_FBX" \
		TEMPLATE_FBX="$TEMPLATE_FBX" \
		EXPECTED_TAKES="$EXPECTED_TAKES" \
		DRY_RUN=1 \
		OVERWRITE="$OVERWRITE" \
		"$BLENDER_EXECUTABLE" --background --python "$PYTHON_SCRIPT"
	exit 0
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/synty-multitake-fbx.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
STAGED_FBX="$WORK_DIR/$(basename "$OUTPUT_FBX")"

env \
	SOURCE_DIR="$SOURCE_DIR" \
	FBX_OUTPUT="$STAGED_FBX" \
	EXCLUDED_FBX="$OUTPUT_FBX" \
	TEMPLATE_FBX="$TEMPLATE_FBX" \
	EXPECTED_TAKES="$EXPECTED_TAKES" \
	DRY_RUN=0 \
	OVERWRITE=0 \
	"$BLENDER_EXECUTABLE" --background --python "$PYTHON_SCRIPT"

[[ -s "$STAGED_FBX" ]] || fail "Blender did not produce an FBX file."
if [[ -e "$OUTPUT_FBX" && $OVERWRITE -eq 0 ]]; then
	fail "Output appeared while building: $OUTPUT_FBX (use --overwrite to replace it)"
fi
mv -f "$STAGED_FBX" "$OUTPUT_FBX"
printf 'Created: %s\n' "$OUTPUT_FBX"
