"""Rebake all Actions onto a unit-scale, identity-transform Armature."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix


def script_arguments() -> argparse.Namespace:
    values = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-blend", required=True)
    parser.add_argument("--armature")
    parser.add_argument("--max-matrix-error", type=float, default=1e-4)
    return parser.parse_args(values)


def find_armature(requested_name: str | None) -> bpy.types.Object:
    if requested_name:
        armature = bpy.data.objects.get(requested_name)
        if armature is None or armature.type != "ARMATURE":
            raise RuntimeError(f"--armature is not an Armature: {requested_name!r}")
        return armature
    armatures = [item for item in bpy.data.objects if item.type == "ARMATURE"]
    if len(armatures) != 1:
        raise RuntimeError(
            f"Expected one Armature; found {[item.name for item in armatures]}"
        )
    return armatures[0]


def frames_for(action: bpy.types.Action) -> tuple[int, ...]:
    return tuple(
        range(math.floor(action.frame_range[0]), math.ceil(action.frame_range[1]) + 1)
    )


def channelbags(action: bpy.types.Action):
    if not action.slots:
        raise RuntimeError(f"Action {action.name!r} has no Blender Action slot.")
    for slot in action.slots:
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(slot)
                if bag is not None:
                    yield bag


def clear_action_curves(action: bpy.types.Action) -> None:
    for bag in channelbags(action):
        for curve in list(bag.fcurves):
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


def bone_depth(bone: bpy.types.Bone) -> int:
    depth = 0
    parent = bone.parent
    while parent is not None:
        depth += 1
        parent = parent.parent
    return depth


def normalized_pose_world(
    armature: bpy.types.Object,
    pose_bone: bpy.types.PoseBone,
) -> Matrix:
    """Apply object units/axes to position and rotation, not to bone scale."""

    armature_pose = pose_bone.matrix.copy()
    world_pose = armature.matrix_world @ armature_pose
    return Matrix.LocRotScale(
        world_pose.translation,
        world_pose.to_quaternion().normalized(),
        armature_pose.to_scale(),
    )


def main() -> None:
    args = script_arguments()
    if not bpy.data.filepath:
        raise RuntimeError("Open a saved imported Action pack before normalizing it.")
    if not math.isfinite(args.max_matrix_error) or args.max_matrix_error <= 0.0:
        raise RuntimeError("--max-matrix-error must be positive and finite.")

    input_path = Path(bpy.data.filepath).resolve()
    output_path = Path(args.output_blend).expanduser().resolve()
    if output_path.suffix.lower() != ".blend":
        raise RuntimeError(f"--output-blend must end in .blend: {output_path}")
    if input_path == output_path:
        raise RuntimeError("Refusing to overwrite the imported Action pack.")
    if output_path.exists():
        raise RuntimeError(f"Staged output already exists: {output_path}")

    scene = bpy.context.scene
    armature = find_armature(args.armature)
    actions = sorted(bpy.data.actions, key=lambda item: item.name)
    if not actions:
        raise RuntimeError("No Actions found.")
    armature.animation_data_create()
    original_action = armature.animation_data.action
    original_frame = scene.frame_current
    original_use_nla = armature.animation_data.use_nla
    armature.animation_data.use_nla = False

    ordered_bones = tuple(sorted(armature.data.bones, key=bone_depth))
    bone_names = tuple(bone.name for bone in ordered_bones)
    frames_by_action = {action.name: frames_for(action) for action in actions}
    rest_world = {
        bone.name: {
            "head": armature.matrix_world @ bone.head_local,
            "tail": armature.matrix_world @ bone.tail_local,
            "rotation": (armature.matrix_world @ bone.matrix_local).to_quaternion(),
        }
        for bone in ordered_bones
    }
    samples: dict[str, dict[int, dict[str, Matrix]]] = {}
    for action_index, action in enumerate(actions, 1):
        armature.animation_data.action = action
        action_samples: dict[int, dict[str, Matrix]] = {}
        for frame in frames_by_action[action.name]:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            action_samples[frame] = {
                bone_name: normalized_pose_world(
                    armature,
                    armature.pose.bones[bone_name],
                )
                for bone_name in bone_names
            }
        samples[action.name] = action_samples
        print(f"CAPTURED_IDENTITY_REBAKE {action_index:02d}/{len(actions)} {action.name}")

    for action in actions:
        clear_action_curves(action)
    armature.animation_data.action = None
    for pose_bone in armature.pose.bones:
        pose_bone.matrix_basis.identity()

    if armature.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    identity_error = matrix_error(armature.matrix_world, Matrix.Identity(4))
    if identity_error > 1e-6:
        raise RuntimeError(
            f"Armature transform normalization failed: matrix_error={identity_error}"
        )

    max_rest_error = 0.0
    worst_rest = None
    for bone_name in bone_names:
        bone = armature.data.bones[bone_name]
        expected = rest_world[bone_name]
        rotation_error = bone.matrix_local.to_quaternion().rotation_difference(
            expected["rotation"]
        ).angle
        rotation_error = min(rotation_error, abs(math.tau - rotation_error))
        error = max(
            (bone.head_local - expected["head"]).length,
            (bone.tail_local - expected["tail"]).length,
            rotation_error,
        )
        if error > max_rest_error:
            max_rest_error = error
            worst_rest = bone_name
    if max_rest_error > args.max_matrix_error:
        raise RuntimeError(
            "Armature rest-pose normalization failed: "
            f"max_error={max_rest_error} worst_bone={worst_rest}"
        )

    for pose_bone in armature.pose.bones:
        pose_bone.rotation_mode = "QUATERNION"

    for action_index, action in enumerate(actions, 1):
        armature.animation_data.action = action
        for frame in frames_by_action[action.name]:
            scene.frame_set(frame)
            for bone_name in bone_names:
                armature.pose.bones[bone_name].matrix = samples[action.name][frame][
                    bone_name
                ]
                bpy.context.view_layer.update()
            for bone_name in bone_names:
                key_pose_transform(armature.pose.bones[bone_name], frame)
        for bag in channelbags(action):
            for curve in bag.fcurves:
                for point in curve.keyframe_points:
                    point.interpolation = "LINEAR"
        print(f"REBAKED_IDENTITY {action_index:02d}/{len(actions)} {action.name}")

    max_pose_error = 0.0
    worst_pose = None
    for action_index, action in enumerate(actions, 1):
        armature.animation_data.action = action
        for frame in frames_by_action[action.name]:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            for bone_name in bone_names:
                actual = armature.matrix_world @ armature.pose.bones[bone_name].matrix
                error = matrix_error(actual, samples[action.name][frame][bone_name])
                if error > max_pose_error:
                    max_pose_error = error
                    worst_pose = (action.name, frame, bone_name)
        print(f"VERIFIED_IDENTITY {action_index:02d}/{len(actions)} {action.name}")
    if max_pose_error > args.max_matrix_error:
        raise RuntimeError(
            "Identity Action rebake failed: "
            f"max_error={max_pose_error} worst={worst_pose}. Output was not saved."
        )

    armature.animation_data.action = (
        original_action if original_action in actions else actions[0]
    )
    armature.animation_data.use_nla = original_use_nla
    scene.frame_set(original_frame)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path), check_existing=False)
    print(
        f"SUCCESS actions={len(actions)} identity_error={identity_error} "
        f"max_rest_error={max_rest_error} max_pose_error={max_pose_error}"
    )
    print(f"OUTPUT {output_path}")


if __name__ == "__main__":
    main()
