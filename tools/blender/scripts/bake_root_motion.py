"""Bake explicit planar motion onto an existing skeleton root.

This script is launched by ``bake_root_motion.sh``. It expects an Armature whose
object transform has already been normalized to identity. The source Blend is
read-only: a new Blend is saved only after every-frame pose validation passes.

Two skeleton topologies are supported. A split ``Root -> Hips`` rig transfers
the motion-bone displacement to Root. A single-root rig uses the same bone for
``--root-bone`` and ``--motion-bone`` and rebases that carrier at clip start.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector


AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}
SOURCE_ROOT_TOLERANCE = 1e-3


def script_arguments() -> argparse.Namespace:
    values = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-blend", required=True)
    parser.add_argument("--root-motion-action", action="append", default=[])
    parser.add_argument("--in-place-action", action="append", default=[])
    parser.add_argument("--root-bone", default="Root")
    parser.add_argument("--motion-bone", default="Hips")
    parser.add_argument("--up-axis", choices=tuple(AXIS_INDEX), default="Z")
    parser.add_argument("--armature")
    parser.add_argument("--max-matrix-error", type=float, default=1e-4)
    return parser.parse_args(values)


def find_armature(requested_name: str | None) -> bpy.types.Object:
    if requested_name:
        armature = bpy.data.objects.get(requested_name)
        if armature is None or armature.type != "ARMATURE":
            raise RuntimeError(f"--armature is not an Armature object: {requested_name!r}")
        return armature
    armatures = [item for item in bpy.data.objects if item.type == "ARMATURE"]
    if len(armatures) != 1:
        raise RuntimeError(
            f"Expected one Armature; found {[item.name for item in armatures]}"
        )
    return armatures[0]


def frames_for(action: bpy.types.Action) -> range:
    return range(math.floor(action.frame_range[0]), math.ceil(action.frame_range[1]) + 1)


def reset_pose_to_rest(armature: bpy.types.Object) -> None:
    armature.animation_data.action = None
    for pose_bone in armature.pose.bones:
        pose_bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def channelbags(action: bpy.types.Action):
    if not action.slots:
        raise RuntimeError(f"Action {action.name!r} has no Blender Action slot.")
    for slot in action.slots:
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(slot)
                if bag is not None:
                    yield bag


def remove_bone_curves(action: bpy.types.Action, bone_names: set[str]) -> None:
    prefixes = tuple(f'pose.bones["{name}"]' for name in sorted(bone_names))
    for bag in channelbags(action):
        for curve in list(bag.fcurves):
            if curve.data_path.startswith(prefixes):
                bag.fcurves.remove(curve)


def key_pose_transform(pose_bone: bpy.types.PoseBone, frame: int) -> None:
    pose_bone.keyframe_insert("location", frame=frame, group=pose_bone.name)
    pose_bone.keyframe_insert("rotation_quaternion", frame=frame, group=pose_bone.name)
    pose_bone.keyframe_insert("scale", frame=frame, group=pose_bone.name)


def matrix_error(left: Matrix, right: Matrix) -> float:
    return max(
        abs(left[row][column] - right[row][column])
        for row in range(4)
        for column in range(4)
    )


def planar(value: Vector, up_index: int) -> Vector:
    result = value.copy()
    result[up_index] = 0.0
    return result


def ensure_unique(values: list[str], label: str) -> set[str]:
    result = set(values)
    if len(result) != len(values):
        duplicates = sorted(name for name in result if values.count(name) > 1)
        raise RuntimeError(f"Duplicate {label}: {duplicates}")
    return result


def set_linear_interpolation(action: bpy.types.Action, bone_names: set[str]) -> None:
    prefixes = tuple(f'pose.bones["{name}"]' for name in sorted(bone_names))
    for bag in channelbags(action):
        for curve in bag.fcurves:
            if curve.data_path.startswith(prefixes):
                for point in curve.keyframe_points:
                    point.interpolation = "LINEAR"


def main() -> None:
    args = script_arguments()
    if not bpy.data.filepath:
        raise RuntimeError("Open a saved source Blend before baking Root Motion.")
    if not math.isfinite(args.max_matrix_error) or args.max_matrix_error <= 0.0:
        raise RuntimeError("--max-matrix-error must be a positive finite value.")

    source_path = Path(bpy.data.filepath).resolve()
    output_path = Path(args.output_blend).expanduser().resolve()
    if output_path.suffix.lower() != ".blend":
        raise RuntimeError(f"--output-blend must end in .blend: {output_path}")
    if output_path == source_path:
        raise RuntimeError("Refusing to overwrite the source Blend.")
    if output_path.exists():
        raise RuntimeError(f"Staged output already exists: {output_path}")

    root_motion_names = ensure_unique(args.root_motion_action, "Root Motion Action")
    in_place_names = ensure_unique(args.in_place_action, "in-place Action")
    overlap = root_motion_names & in_place_names
    if overlap:
        raise RuntimeError(f"Actions have two classifications: {sorted(overlap)}")

    scene = bpy.context.scene
    armature = find_armature(args.armature)
    identity_error = matrix_error(armature.matrix_world, Matrix.Identity(4))
    if identity_error > args.max_matrix_error:
        raise RuntimeError(
            "Armature object transform must be normalized to identity: "
            f"matrix_error={identity_error}"
        )

    actions = sorted(bpy.data.actions, key=lambda item: item.name)
    action_names = {action.name for action in actions}
    classified_names = root_motion_names | in_place_names
    if action_names != classified_names:
        raise RuntimeError(
            "Every Action must be classified exactly once: "
            f"unclassified={sorted(action_names - classified_names)} "
            f"unknown={sorted(classified_names - action_names)}"
        )
    if not actions:
        raise RuntimeError("No Actions found.")
    frames_by_action = {
        action.name: tuple(frames_for(action)) for action in actions
    }

    for bone_name in (args.root_bone, args.motion_bone):
        if bone_name not in armature.data.bones:
            raise RuntimeError(f"Required bone is missing: {bone_name!r}")
    combined_root_motion = args.root_bone == args.motion_bone
    if combined_root_motion:
        if armature.data.bones[args.root_bone].parent is not None:
            raise RuntimeError(
                f"Combined Root/Motion bone must be a skeleton root: {args.root_bone!r}"
            )
    elif armature.data.bones[args.motion_bone].parent != armature.data.bones[args.root_bone]:
        parent = armature.data.bones[args.motion_bone].parent
        raise RuntimeError(
            f"Expected {args.root_bone} -> {args.motion_bone}; "
            f"actual parent={parent.name if parent else None!r}"
        )

    up_index = AXIS_INDEX[args.up_axis]
    bone_names = tuple(bone.name for bone in armature.data.bones)
    auxiliary_roots = sorted(
        bone.name
        for bone in armature.data.bones
        if bone.parent is None and bone.name != args.root_bone
    )
    rest_before = {
        bone.name: bone.matrix_local.copy() for bone in armature.data.bones
    }

    armature.animation_data_create()
    original_action = armature.animation_data.action
    original_frame = scene.frame_current
    original_use_nla = armature.animation_data.use_nla
    armature.animation_data.use_nla = False

    samples: dict[str, dict[int, dict[str, Matrix]]] = {}
    root_targets: dict[str, dict[int, Matrix]] = {}
    rebases: dict[str, Matrix] = {}
    metrics: dict[str, dict[str, object]] = {}

    for action_index, action in enumerate(actions, 1):
        reset_pose_to_rest(armature)
        armature.animation_data.action = action
        frames = frames_by_action[action.name]
        action_samples: dict[int, dict[str, Matrix]] = {}
        for frame in frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            action_samples[frame] = {
                bone_name: armature.pose.bones[bone_name].matrix.copy()
                for bone_name in bone_names
            }

        first = action_samples[frames[0]]
        first_root = first[args.root_bone]
        if not combined_root_motion:
            max_source_root_error = max(
                matrix_error(sample[args.root_bone], first_root)
                for sample in action_samples.values()
            )
            if max_source_root_error > SOURCE_ROOT_TOLERANCE:
                raise RuntimeError(
                    f"Action {action.name!r} already animates {args.root_bone}; "
                    f"max_matrix_error={max_source_root_error}. This tool transfers "
                    f"{args.motion_bone} translation and does not merge two Root paths."
                )

        targets: dict[int, Matrix] = {}
        first_motion_position = first[args.motion_bone].translation.copy()
        if combined_root_motion:
            clip_origin = planar(
                first_motion_position
                - rest_before[args.root_bone].translation,
                up_index,
            )
        else:
            clip_origin = planar(first_motion_position, up_index)
        is_root_motion = action.name in root_motion_names
        rebase = (
            Matrix.Translation(-clip_origin)
            if is_root_motion
            else Matrix.Identity(4)
        )
        max_planar_delta = 0.0
        for frame in frames:
            delta = planar(
                action_samples[frame][args.motion_bone].translation
                - first_motion_position,
                up_index,
            )
            max_planar_delta = max(max_planar_delta, delta.length)
            if combined_root_motion:
                target_root = rebase @ action_samples[frame][args.root_bone]
            else:
                target_root = first_root.copy()
                target_root.translation = delta
            targets[frame] = target_root

        samples[action.name] = action_samples
        root_targets[action.name] = targets
        rebases[action.name] = rebase
        end_delta = planar(
            action_samples[frames[-1]][args.motion_bone].translation
            - first_motion_position,
            up_index,
        )
        metrics[action.name] = {
            "max_planar_delta": max_planar_delta,
            "clip_origin": tuple(float(value) for value in clip_origin),
            "end_delta": tuple(float(value) for value in end_delta),
        }
        print(
            f"CAPTURED {action_index:02d}/{len(actions)} {action.name} "
            f"policy={'root-motion' if is_root_motion else 'in-place'} "
            f"max_planar_delta={max_planar_delta:.6f} "
            f"clip_origin={tuple(round(value, 6) for value in clip_origin)} "
            f"end_delta={tuple(round(value, 6) for value in end_delta)}"
        )

    if armature.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    edit_root = armature.data.edit_bones[args.root_bone]
    for bone_name in auxiliary_roots:
        edit_bone = armature.data.edit_bones[bone_name]
        edit_bone.parent = edit_root
        edit_bone.use_connect = False
    bpy.ops.object.mode_set(mode="POSE")

    max_rest_error = max(
        matrix_error(armature.data.bones[name].matrix_local, expected)
        for name, expected in rest_before.items()
    )
    if max_rest_error > args.max_matrix_error:
        raise RuntimeError(
            "Auxiliary-root reparenting changed the world rest pose: "
            f"max_matrix_error={max_rest_error}"
        )

    for bone_name in {args.root_bone, args.motion_bone, *auxiliary_roots}:
        armature.pose.bones[bone_name].rotation_mode = "QUATERNION"

    for action_index, action in enumerate(actions, 1):
        is_root_motion = action.name in root_motion_names
        affected = set(auxiliary_roots)
        if is_root_motion:
            affected.update((args.root_bone, args.motion_bone))
        reset_pose_to_rest(armature)
        remove_bone_curves(action, affected)
        armature.animation_data.action = action

        for frame in frames_by_action[action.name]:
            scene.frame_set(frame)
            source = samples[action.name][frame]
            rebase = rebases[action.name]
            if is_root_motion:
                root_pose = armature.pose.bones[args.root_bone]
                root_pose.matrix = root_targets[action.name][frame]
                bpy.context.view_layer.update()
                key_pose_transform(root_pose, frame)

                if not combined_root_motion:
                    motion_pose = armature.pose.bones[args.motion_bone]
                    motion_pose.matrix = rebase @ source[args.motion_bone]
                    bpy.context.view_layer.update()
                    key_pose_transform(motion_pose, frame)

            for bone_name in auxiliary_roots:
                pose_bone = armature.pose.bones[bone_name]
                pose_bone.matrix = rebase @ source[bone_name]
                bpy.context.view_layer.update()
                key_pose_transform(pose_bone, frame)

        set_linear_interpolation(action, affected)
        print(
            f"BAKED {action_index:02d}/{len(actions)} {action.name} "
            f"policy={'root-motion' if is_root_motion else 'in-place'}"
        )

    max_pose_error = 0.0
    worst_pose = None
    max_root_error = 0.0
    worst_root = None
    max_start_root_distance = 0.0
    for action_index, action in enumerate(actions, 1):
        reset_pose_to_rest(armature)
        armature.animation_data.action = action
        is_root_motion = action.name in root_motion_names
        frames = frames_by_action[action.name]
        first_frame = frames[0]
        for frame in frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            source = samples[action.name][frame]
            rebase = rebases[action.name]
            for bone_name in bone_names:
                if bone_name == args.root_bone:
                    continue
                expected = rebase @ source[bone_name]
                actual = armature.pose.bones[bone_name].matrix
                error = matrix_error(actual, expected)
                if error > max_pose_error:
                    max_pose_error = error
                    worst_pose = (action.name, frame, bone_name)

            expected_root = (
                root_targets[action.name][frame]
                if is_root_motion
                else source[args.root_bone]
            )
            root_error = matrix_error(
                armature.pose.bones[args.root_bone].matrix, expected_root
            )
            if root_error > max_root_error:
                max_root_error = root_error
                worst_root = (action.name, frame)
            if is_root_motion and frame == first_frame:
                root_translation = armature.pose.bones[
                    args.root_bone
                ].matrix.translation
                if combined_root_motion:
                    start_distance = planar(
                        root_translation
                        - rest_before[args.root_bone].translation,
                        up_index,
                    ).length
                else:
                    start_distance = root_translation.length
                max_start_root_distance = max(max_start_root_distance, start_distance)
        print(f"VERIFIED {action_index:02d}/{len(actions)} {action.name}")

    if (
        max_pose_error > args.max_matrix_error
        or max_root_error > args.max_matrix_error
        or max_start_root_distance > args.max_matrix_error
    ):
        raise RuntimeError(
            "Root Motion self-validation failed; output was not saved: "
            f"max_pose_error={max_pose_error} worst_pose={worst_pose}, "
            f"max_root_error={max_root_error} worst_root={worst_root}, "
            f"max_start_root_distance={max_start_root_distance}"
        )

    reset_pose_to_rest(armature)
    armature.animation_data.action = (
        original_action if original_action in actions else actions[0]
    )
    armature.animation_data.use_nla = original_use_nla
    scene.frame_set(original_frame)
    bpy.ops.object.mode_set(mode="OBJECT")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path), check_existing=False)
    print(
        f"SUCCESS actions={len(actions)} "
        f"topology={'combined' if combined_root_motion else 'split'} "
        f"root_motion_actions={sorted(root_motion_names)} "
        f"in_place_actions={sorted(in_place_names)} "
        f"reparented_auxiliary_roots={auxiliary_roots} "
        f"max_rest_error={max_rest_error} max_pose_error={max_pose_error} "
        f"max_root_error={max_root_error}"
    )
    for action_name in sorted(metrics):
        print(f"ROOT_MOTION_METRIC {action_name} {metrics[action_name]}")
    print(f"OUTPUT {output_path}")


if __name__ == "__main__":
    main()
