"""Round-trip validate a Cascadeur-native multi-Take FBX against its Blend."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector


AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}


def script_arguments() -> argparse.Namespace:
    values = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--fbx", required=True)
    parser.add_argument("--root-motion-action", action="append", default=[])
    parser.add_argument("--in-place-action", action="append", default=[])
    parser.add_argument("--root-bone", default="Root")
    parser.add_argument("--motion-bone", default="Hips")
    parser.add_argument("--up-axis", choices=tuple(AXIS_INDEX), default="Z")
    parser.add_argument("--max-rest-error", type=float, default=2e-3)
    parser.add_argument("--max-pose-error", type=float, default=2e-3)
    return parser.parse_args(values)


def only(items, description: str):
    values = list(items)
    if len(values) != 1:
        raise RuntimeError(f"Expected exactly one {description}, found {len(values)}")
    return values[0]


def find_reference_armature() -> bpy.types.Object:
    armatures = [item for item in bpy.context.scene.objects if item.type == "ARMATURE"]
    return only(armatures, "reference Armature")


def frames_for(action: bpy.types.Action) -> range:
    return range(math.floor(action.frame_range[0]), math.ceil(action.frame_range[1]) + 1)


def quaternion_error(left, right) -> float:
    angle = left.rotation_difference(right).angle
    return min(angle, abs(math.tau - angle))


def object_scale_magnitude(matrix: Matrix) -> float:
    determinant = abs(matrix.to_3x3().determinant())
    if not math.isfinite(determinant) or determinant <= 0.0:
        raise RuntimeError(f"Object transform has invalid scale: determinant={determinant}")
    return determinant ** (1.0 / 3.0)


def transform_error(
    left: Matrix,
    right: Matrix,
    left_object_scale: float,
    right_object_scale: float,
) -> float:
    left_scale = left.to_scale() / left_object_scale
    right_scale = right.to_scale() / right_object_scale
    return max(
        (left.translation - right.translation).length,
        quaternion_error(left.to_quaternion(), right.to_quaternion()),
        (left_scale - right_scale).length,
    )


def action_leaf(name: str) -> str:
    return name.rsplit("|", 1)[-1]


def unique_set(values: list[str], label: str) -> set[str]:
    result = set(values)
    if len(result) != len(values):
        raise RuntimeError(f"Duplicate {label}: {values}")
    return result


def planar(value: Vector, up_index: int) -> Vector:
    result = value.copy()
    result[up_index] = 0.0
    return result


def main() -> None:
    args = script_arguments()
    if not bpy.data.filepath:
        raise RuntimeError("Open the encoded Action Blend before validating its FBX.")
    for label, value in (
        ("--max-rest-error", args.max_rest_error),
        ("--max-pose-error", args.max_pose_error),
    ):
        if not math.isfinite(value) or value <= 0.0:
            raise RuntimeError(f"{label} must be positive and finite.")

    fbx_path = Path(args.fbx).expanduser().resolve(strict=True)
    if not fbx_path.is_file() or fbx_path.suffix.lower() != ".fbx":
        raise RuntimeError(f"--fbx must be an existing .fbx: {fbx_path}")

    root_motion_names = unique_set(args.root_motion_action, "Root Motion Action")
    in_place_names = unique_set(args.in_place_action, "in-place Action")
    if root_motion_names & in_place_names:
        raise RuntimeError(
            f"Actions have two classifications: {sorted(root_motion_names & in_place_names)}"
        )

    scene = bpy.context.scene
    reference = find_reference_armature()
    if args.root_bone not in reference.data.bones:
        raise RuntimeError(f"Reference is missing Root bone: {args.root_bone!r}")
    if args.motion_bone not in reference.data.bones:
        raise RuntimeError(f"Reference is missing Motion bone: {args.motion_bone!r}")
    combined_root_motion = args.root_bone == args.motion_bone
    if reference.data.bones[args.root_bone].parent is not None:
        raise RuntimeError(f"Configured Root is not a skeleton root: {args.root_bone!r}")
    if (
        not combined_root_motion
        and reference.data.bones[args.motion_bone].parent
        != reference.data.bones[args.root_bone]
    ):
        raise RuntimeError(
            f"Expected {args.root_bone} -> {args.motion_bone} in reference skeleton."
        )
    reference_actions = sorted(bpy.data.actions, key=lambda action: action.name)
    reference_by_name = {action.name: action for action in reference_actions}
    expected_names = set(reference_by_name)
    if expected_names != root_motion_names | in_place_names:
        raise RuntimeError(
            "Every reference Action must be classified exactly once: "
            f"unclassified={sorted(expected_names - root_motion_names - in_place_names)} "
            f"unknown={sorted((root_motion_names | in_place_names) - expected_names)}"
        )

    reference.animation_data_create()
    reference.animation_data.use_nla = False
    bone_names = tuple(bone.name for bone in reference.data.bones)
    reference_signature = {
        bone.name: bone.parent.name if bone.parent else ""
        for bone in reference.data.bones
    }
    reference_rest = {
        bone.name: {
            "head": reference.matrix_world @ bone.head_local,
            "tail": reference.matrix_world @ bone.tail_local,
            "matrix": reference.matrix_world @ bone.matrix_local,
        }
        for bone in reference.data.bones
    }
    reference_samples: dict[str, dict[int, dict[str, Matrix]]] = {}
    for action_index, action in enumerate(reference_actions, 1):
        reference.animation_data.action = action
        action_samples = {}
        for frame in frames_for(action):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            action_samples[frame] = {
                bone_name: reference.matrix_world
                @ reference.pose.bones[bone_name].matrix
                for bone_name in bone_names
            }
        reference_samples[action.name] = action_samples
        print(
            f"CAPTURED_REFERENCE {action_index:02d}/{len(reference_actions)} "
            f"{action.name} frames={len(action_samples)}"
        )

    before_objects = set(bpy.data.objects)
    before_actions = set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=str(fbx_path), anim_offset=0.0)
    imported_objects = [item for item in bpy.data.objects if item not in before_objects]
    imported_actions = [item for item in bpy.data.actions if item not in before_actions]
    candidate = only(
        (item for item in imported_objects if item.type == "ARMATURE"),
        "imported Armature",
    )
    candidate_by_name = {}
    for action in imported_actions:
        leaf = action_leaf(action.name)
        if leaf in candidate_by_name:
            raise RuntimeError(
                f"Imported FBX has duplicate Action leaf name: {leaf!r}"
            )
        candidate_by_name[leaf] = action
    if set(candidate_by_name) != expected_names:
        raise RuntimeError(
            "Imported Take set differs from the Blend: "
            f"missing={sorted(expected_names - set(candidate_by_name))} "
            f"extra={sorted(set(candidate_by_name) - expected_names)} "
            f"raw_names={[action.name for action in imported_actions]}"
        )

    reference_object_scale = object_scale_magnitude(reference.matrix_world)
    candidate_object_scale = object_scale_magnitude(candidate.matrix_world)

    candidate_signature = {
        bone.name: bone.parent.name if bone.parent else ""
        for bone in candidate.data.bones
    }
    if candidate_signature != reference_signature:
        raise RuntimeError(
            "Imported skeleton hierarchy differs from the Blend: "
            f"missing={sorted(set(reference_signature) - set(candidate_signature))} "
            f"extra={sorted(set(candidate_signature) - set(reference_signature))} "
            f"wrong_parent={sorted(name for name in set(reference_signature) & set(candidate_signature) if reference_signature[name] != candidate_signature[name])}"
        )

    max_rest_error = 0.0
    worst_rest = None
    worst_rest_components = None
    for bone_name in bone_names:
        expected = reference_rest[bone_name]
        actual_bone = candidate.data.bones[bone_name]
        actual_head = candidate.matrix_world @ actual_bone.head_local
        actual_tail = candidate.matrix_world @ actual_bone.tail_local
        actual_matrix = candidate.matrix_world @ actual_bone.matrix_local
        components = {
            "head": (actual_head - expected["head"]).length,
            "tail": (actual_tail - expected["tail"]).length,
            "rotation": quaternion_error(
                actual_matrix.to_quaternion(), expected["matrix"].to_quaternion()
            ),
        }
        # Blender derives edit-bone display length from the child layout during
        # FBX import. Reparenting an auxiliary top-level chain can therefore
        # change ``tail_local`` without changing the FBX/Godot rest transform.
        # Head position and rest rotation are the semantic skeleton contract.
        error = max(components["head"], components["rotation"])
        if error > max_rest_error:
            max_rest_error = error
            worst_rest = bone_name
            worst_rest_components = components
    if max_rest_error > args.max_rest_error:
        raise RuntimeError(
            f"FBX rest pose mismatch: max_error={max_rest_error} bone={worst_rest} "
            f"components={worst_rest_components}"
        )

    candidate.animation_data_create()
    candidate.animation_data.use_nla = False
    max_pose_error = 0.0
    worst_pose = None
    up_index = AXIS_INDEX[args.up_axis]
    max_start_root_distance = 0.0
    max_in_place_root_delta = 0.0
    for action_index, action_name in enumerate(sorted(expected_names), 1):
        reference_action = reference_by_name[action_name]
        candidate_action = candidate_by_name[action_name]
        reference_start = math.floor(reference_action.frame_range[0])
        reference_end = math.ceil(reference_action.frame_range[1])
        expected_range = (0, reference_end - reference_start)
        actual_range = (
            math.floor(candidate_action.frame_range[0]),
            math.ceil(candidate_action.frame_range[1]),
        )
        if actual_range != expected_range:
            raise RuntimeError(
                f"Frame range mismatch for {action_name}: "
                f"expected={expected_range} actual={actual_range}"
            )

        candidate.animation_data.action = candidate_action
        first_root_position = None
        for reference_frame in frames_for(reference_action):
            candidate_frame = reference_frame - reference_start
            scene.frame_set(candidate_frame)
            bpy.context.view_layer.update()
            for bone_name in bone_names:
                expected = reference_samples[action_name][reference_frame][bone_name]
                actual = candidate.matrix_world @ candidate.pose.bones[bone_name].matrix
                error = transform_error(
                    expected,
                    actual,
                    reference_object_scale,
                    candidate_object_scale,
                )
                if error > max_pose_error:
                    max_pose_error = error
                    worst_pose = (
                        action_name,
                        reference_frame,
                        candidate_frame,
                        bone_name,
                    )

            root_position = (
                candidate.matrix_world
                @ candidate.pose.bones[args.root_bone].matrix
            ).translation
            if first_root_position is None:
                first_root_position = root_position.copy()
                if action_name in root_motion_names:
                    rest_position = reference_rest[args.root_bone]["matrix"].translation
                    start_delta = root_position - rest_position
                    max_start_root_distance = max(
                        max_start_root_distance,
                        (
                            planar(start_delta, up_index).length
                            if combined_root_motion
                            else start_delta.length
                        ),
                    )
            if action_name in in_place_names and not combined_root_motion:
                max_in_place_root_delta = max(
                    max_in_place_root_delta,
                    planar(root_position - first_root_position, up_index).length,
                )
        print(
            f"VERIFIED_ROUND_TRIP {action_index:02d}/{len(expected_names)} "
            f"{action_name} frames={expected_range[0]}-{expected_range[1]}"
        )

    if (
        max_pose_error > args.max_pose_error
        or max_start_root_distance > args.max_pose_error
        or max_in_place_root_delta > args.max_pose_error
    ):
        raise RuntimeError(
            "FBX round-trip validation failed: "
            f"max_pose_error={max_pose_error} worst_pose={worst_pose}, "
            f"max_start_root_distance={max_start_root_distance}, "
            f"max_in_place_root_delta={max_in_place_root_delta}"
        )

    print(
        f"SUCCESS actions={len(expected_names)} bones={len(bone_names)} "
        f"max_rest_error={max_rest_error} max_pose_error={max_pose_error} "
        f"max_start_root_distance={max_start_root_distance} "
        f"max_in_place_root_delta={max_in_place_root_delta}"
    )
    print(f"FBX {fbx_path}")


if __name__ == "__main__":
    main()
