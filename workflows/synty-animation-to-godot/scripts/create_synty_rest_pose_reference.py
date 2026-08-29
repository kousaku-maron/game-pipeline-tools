#!/usr/bin/env python3
"""Create a portable Synty RESET AnimationLibrary from an extracted Animation.

The input is a project-owned ``Animation`` text resource. The output embeds that
Animation as a subresource so it has no ``res://`` or FBX dependency. Synty's
licence does not permit publishing source asset data, so the canonical output is
kept local and ignored by this repository.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import tempfile


EXPECTED_BONES = (
    "Root",
    "Hips",
    "Spine_01",
    "Spine_02",
    "Spine_03",
    "Neck",
    "Head",
    "Eyes",
    "Eyebrows",
    "Jaw",
    "Clavicle_L",
    "Shoulder_L",
    "Elbow_L",
    "Hand_L",
    "Thumb_01",
    "Thumb_02",
    "Thumb_03",
    "IndexFinger_01",
    "IndexFinger_02",
    "IndexFinger_03",
    "IndexFinger_04",
    "Finger_01",
    "Finger_02",
    "Finger_03",
    "Finger_04",
    "Prop_L",
    "Clavicle_R",
    "Shoulder_R",
    "Elbow_R",
    "Hand_R",
    "Thumb_01_1",
    "Thumb_02_1",
    "Thumb_03_1",
    "IndexFinger_01_1",
    "IndexFinger_02_1",
    "IndexFinger_03_1",
    "IndexFinger_04_1",
    "Finger_01_1",
    "Finger_02_1",
    "Finger_03_1",
    "Finger_04_1",
    "Prop_R",
    "UpperLeg_R",
    "LowerLeg_R",
    "Ankle_R",
    "Ball_R",
    "Toes_R",
    "UpperLeg_L",
    "LowerLeg_L",
    "Ankle_L",
    "Ball_L",
    "Toes_L",
)
EXPECTED_TRACK_TYPES = {"position_3d", "rotation_3d", "scale_3d"}
TRACK_TYPE_PATTERN = re.compile(r'^tracks/(\d+)/type = "([^"]+)"$')
TRACK_PATH_PATTERN = re.compile(
    r'^tracks/(\d+)/path = NodePath\("Skeleton3D:([^"]+)"\)$'
)
RESOURCE_UID_PATTERN = re.compile(r"^uid://[a-z0-9]+$")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Embed a licensed, project-owned Synty RESET Animation in a portable "
            "AnimationLibrary."
        )
    )
    parser.add_argument(
        "--source-animation",
        required=True,
        type=Path,
        help="Extracted Godot Animation .tres containing the Synty T-pose.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            Path(__file__).resolve().parents[3]
            / "resources"
            / "godot"
            / "skeleton_profiles"
            / "synty_polygon"
            / "rest_pose.tres"
        ),
        help="Output AnimationLibrary. Defaults to the shared ignored Synty profile resource.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing output file.",
    )
    parser.add_argument(
        "--resource-uid",
        default="",
        help="Optional existing AnimationLibrary UID to preserve (uid://...).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print the operation without writing.",
    )
    return parser.parse_args()


def load_animation_body(source: Path) -> str:
    if not source.is_file() or source.suffix.lower() != ".tres":
        raise RuntimeError(f"Source Animation must be an existing .tres: {source}")

    text = source.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or not lines[0].startswith('[gd_resource type="Animation"'):
        raise RuntimeError(f"Source resource is not a text Animation: {source}")
    if any(line.startswith("[ext_resource") for line in lines):
        raise RuntimeError("Source Animation must not contain external resources.")
    if any(line.startswith("[sub_resource") for line in lines):
        raise RuntimeError("Source Animation must not contain nested subresources.")

    resource_indexes = [index for index, line in enumerate(lines) if line == "[resource]"]
    if len(resource_indexes) != 1:
        raise RuntimeError(
            f"Expected one [resource] section, found {len(resource_indexes)}: {source}"
        )
    body_lines = lines[resource_indexes[0] + 1 :]
    if not body_lines:
        raise RuntimeError(f"Source Animation has no resource properties: {source}")

    track_types: dict[int, str] = {}
    track_paths: dict[int, str] = {}
    for line in body_lines:
        type_match = TRACK_TYPE_PATTERN.match(line)
        if type_match:
            track_types[int(type_match.group(1))] = type_match.group(2)
            continue
        path_match = TRACK_PATH_PATTERN.match(line)
        if path_match:
            track_paths[int(path_match.group(1))] = path_match.group(2)

    if set(track_types) != set(track_paths):
        raise RuntimeError("Every RESET track must have one Skeleton3D bone path.")

    tracks_by_bone: dict[str, set[str]] = {}
    for track_index, track_type in track_types.items():
        if track_type not in EXPECTED_TRACK_TYPES:
            raise RuntimeError(
                f"Unexpected RESET track type at {track_index}: {track_type!r}"
            )
        bone_name = track_paths[track_index]
        bone_track_types = tracks_by_bone.setdefault(bone_name, set())
        if track_type in bone_track_types:
            raise RuntimeError(
                f"Duplicate RESET {track_type} track for bone {bone_name!r}."
            )
        bone_track_types.add(track_type)

    actual_bones = set(tracks_by_bone)
    expected_bones = set(EXPECTED_BONES)
    if actual_bones != expected_bones:
        raise RuntimeError(
            "RESET Skeleton differs from Synty 52-bone Polygon Skeleton: "
            f"missing={sorted(expected_bones - actual_bones)} "
            f"extra={sorted(actual_bones - expected_bones)}"
        )
    incomplete = {
        bone: sorted(EXPECTED_TRACK_TYPES - track_types_for_bone)
        for bone, track_types_for_bone in tracks_by_bone.items()
        if track_types_for_bone != EXPECTED_TRACK_TYPES
    }
    if incomplete:
        raise RuntimeError(f"RESET bones have incomplete transform tracks: {incomplete}")
    expected_track_count = len(EXPECTED_BONES) * len(EXPECTED_TRACK_TYPES)
    if len(track_types) != expected_track_count:
        raise RuntimeError(
            f"RESET has {len(track_types)} tracks, expected {expected_track_count}."
        )

    return "\n".join(body_lines).rstrip() + "\n"


def build_library_text(animation_body: str, resource_uid: str = "") -> str:
    uid_field = f' uid="{resource_uid}"' if resource_uid else ""
    return (
        f'[gd_resource type="AnimationLibrary" load_steps=2 format=3{uid_field}]\n\n'
        '[sub_resource type="Animation" id="Animation_RESET"]\n'
        f"{animation_body}\n"
        "[resource]\n"
        "_data = {\n"
        '&"RESET": SubResource("Animation_RESET")\n'
        "}\n"
    )


def write_atomic(destination: Path, content: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            stream.write(content)
            temporary_path = Path(stream.name)
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def main() -> None:
    arguments = parse_arguments()
    source = arguments.source_animation.expanduser().resolve()
    destination = arguments.output.expanduser().resolve()
    resource_uid = arguments.resource_uid.strip()
    if resource_uid and RESOURCE_UID_PATTERN.fullmatch(resource_uid) is None:
        raise RuntimeError(
            f"Resource UID must use Godot uid:// syntax: {resource_uid!r}"
        )
    if destination.suffix.lower() != ".tres":
        raise RuntimeError(f"Output AnimationLibrary must end in .tres: {destination}")
    if source == destination:
        raise RuntimeError("Source Animation and output AnimationLibrary must differ.")
    if destination.exists() and not arguments.overwrite:
        raise RuntimeError(
            f"Output already exists: {destination} (use --overwrite to replace it)"
        )

    animation_body = load_animation_body(source)
    library_text = build_library_text(animation_body, resource_uid)
    print(f"SOURCE_ANIMATION {source}")
    print(f"OUTPUT_LIBRARY {destination}")
    print(f"BONES {len(EXPECTED_BONES)}")
    print(f"TRACKS {len(EXPECTED_BONES) * len(EXPECTED_TRACK_TYPES)}")
    if resource_uid:
        print(f"RESOURCE_UID {resource_uid}")
    if arguments.dry_run:
        print("DRY_RUN no files written")
        return

    write_atomic(destination, library_text)
    print("SUCCESS rest_pose=RESET bones=52 self_contained=true")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(f"ERROR: {error}") from error
