"""Import single-Take Cascadeur FBXs into one canonical Blender Action pack."""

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
    parser.add_argument("--source", action="append", required=True, metavar="TAKE=FBX")
    parser.add_argument("--output-blend", required=True)
    parser.add_argument("--armature-name", default="Armature")
    parser.add_argument("--max-matrix-error", type=float, default=1e-4)
    return parser.parse_args(values)


def parse_sources(values: list[str]) -> list[tuple[Path, str]]:
    result = []
    names = set()
    for value in values:
        name, separator, raw_path = value.partition("=")
        if not separator or not name or not raw_path:
            raise RuntimeError(f"--source must be TAKE=FBX: {value!r}")
        if name in names:
            raise RuntimeError(f"Duplicate Take name: {name!r}")
        path = Path(raw_path).expanduser().resolve(strict=True)
        if not path.is_file() or path.suffix.lower() != ".fbx":
            raise RuntimeError(f"Source must be an existing .fbx: {path}")
        names.add(name)
        result.append((path, name))
    return result


def matrix_error(left: Matrix, right: Matrix) -> float:
    return max(
        abs(left[row][column] - right[row][column])
        for row in range(4)
        for column in range(4)
    )


def imported_items(before_objects: set, before_actions: set):
    objects = [item for item in bpy.data.objects if item not in before_objects]
    actions = [item for item in bpy.data.actions if item not in before_actions]
    armatures = [item for item in objects if item.type == "ARMATURE"]
    if len(armatures) != 1:
        raise RuntimeError(
            f"Expected one imported Armature; found {[item.name for item in armatures]}"
        )
    if len(actions) != 1:
        raise RuntimeError(
            f"Expected one imported Action; found {[item.name for item in actions]}"
        )
    return objects, armatures[0], actions[0]


def skeleton_signature(armature: bpy.types.Object) -> dict[str, tuple]:
    return {
        bone.name: (
            bone.parent.name if bone.parent else None,
            tuple(value for row in bone.matrix_local for value in row),
        )
        for bone in armature.data.bones
    }


def validate_skeleton(
    reference: bpy.types.Object,
    candidate: bpy.types.Object,
    source: Path,
    tolerance: float,
) -> None:
    expected = skeleton_signature(reference)
    actual = skeleton_signature(candidate)
    if expected.keys() != actual.keys():
        raise RuntimeError(
            f"Skeleton mismatch in {source.name}: "
            f"missing={sorted(expected.keys() - actual.keys())} "
            f"extra={sorted(actual.keys() - expected.keys())}"
        )
    for bone_name, (parent_name, matrix_values) in expected.items():
        candidate_parent, candidate_values = actual[bone_name]
        if candidate_parent != parent_name:
            raise RuntimeError(
                f"Parent mismatch in {source.name}: {bone_name} "
                f"expected={parent_name!r} actual={candidate_parent!r}"
            )
        error = max(
            abs(left - right)
            for left, right in zip(matrix_values, candidate_values)
        )
        if error > tolerance:
            raise RuntimeError(
                f"Rest-pose mismatch in {source.name}: bone={bone_name} error={error}"
            )
    object_error = matrix_error(reference.matrix_world, candidate.matrix_world)
    if object_error > tolerance:
        raise RuntimeError(
            f"Armature transform mismatch in {source.name}: error={object_error}"
        )


def frames_to_sample(action: bpy.types.Action) -> tuple[int, ...]:
    start = math.floor(action.frame_range[0])
    end = math.ceil(action.frame_range[1])
    return tuple(dict.fromkeys((start, (start + end) // 2, end)))


def validate_action_transfer(
    reference: bpy.types.Object,
    candidate: bpy.types.Object,
    action: bpy.types.Action,
    source: Path,
    tolerance: float,
) -> None:
    scene = bpy.context.scene
    reference.animation_data_create()
    candidate.animation_data_create()
    reference.animation_data.use_nla = False
    candidate.animation_data.use_nla = False
    reference.animation_data.action = action
    candidate.animation_data.action = action
    validation_bones = sorted(
        bone.name
        for bone in reference.pose.bones
        if bone.name in candidate.pose.bones
    )
    if len(validation_bones) < 2:
        raise RuntimeError(f"Too few common validation bones in {source.name}")

    max_error = 0.0
    worst = None
    for frame in frames_to_sample(action):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        for bone_name in validation_bones:
            expected = candidate.matrix_world @ candidate.pose.bones[bone_name].matrix
            actual = reference.matrix_world @ reference.pose.bones[bone_name].matrix
            error = matrix_error(actual, expected)
            if error > max_error:
                max_error = error
                worst = (frame, bone_name)
    if max_error > tolerance:
        raise RuntimeError(
            f"Action transfer failed for {source.name}: "
            f"max_matrix_error={max_error} worst={worst}"
        )
    print(f"TRANSFER_OK {source.name} max_matrix_error={max_error} worst={worst}")


def remove_objects(
    objects: list[bpy.types.Object], keep: bpy.types.Object | None = None
) -> None:
    for item in objects:
        if item != keep:
            bpy.data.objects.remove(item, do_unlink=True)


def main() -> None:
    args = script_arguments()
    if not math.isfinite(args.max_matrix_error) or args.max_matrix_error <= 0.0:
        raise RuntimeError("--max-matrix-error must be positive and finite.")
    sources = parse_sources(args.source)
    output_path = Path(args.output_blend).expanduser().resolve()
    if output_path.suffix.lower() != ".blend":
        raise RuntimeError(f"--output-blend must end in .blend: {output_path}")
    if output_path.exists():
        raise RuntimeError(f"Staged output already exists: {output_path}")

    for item in list(bpy.data.objects):
        bpy.data.objects.remove(item, do_unlink=True)
    for item in list(bpy.data.actions):
        bpy.data.actions.remove(item)

    scene = bpy.context.scene
    scene.render.fps = 30
    scene.render.fps_base = 1.0
    canonical = None
    created_actions: list[bpy.types.Action] = []

    for index, (fbx_path, action_name) in enumerate(sources, 1):
        before_objects = set(bpy.data.objects)
        before_actions = set(bpy.data.actions)
        bpy.ops.import_scene.fbx(filepath=str(fbx_path), anim_offset=0.0)
        objects, imported_armature, action = imported_items(
            before_objects, before_actions
        )
        action.name = action_name
        action.use_fake_user = True

        if canonical is None:
            canonical = imported_armature
            canonical.name = args.armature_name
            remove_objects(objects, keep=canonical)
        else:
            validate_skeleton(
                canonical,
                imported_armature,
                fbx_path,
                args.max_matrix_error,
            )
            validate_action_transfer(
                canonical,
                imported_armature,
                action,
                fbx_path,
                args.max_matrix_error,
            )
            remove_objects(objects)

        created_actions.append(action)
        print(f"IMPORTED {index:02d}/{len(sources)} {fbx_path.name} -> {action.name}")

    if canonical is None:
        raise RuntimeError("No canonical Armature was created.")
    canonical.animation_data_create()
    canonical.animation_data.use_nla = False
    canonical.animation_data.action = created_actions[0]
    bpy.context.view_layer.objects.active = canonical
    canonical.select_set(True)
    scene.frame_start = math.floor(created_actions[0].frame_range[0])
    scene.frame_end = math.ceil(created_actions[0].frame_range[1])
    scene.frame_set(scene.frame_start)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path), check_existing=False)
    print(
        f"SUCCESS actions={len(created_actions)} bones={len(canonical.data.bones)} "
        f"actions={[action.name for action in created_actions]}"
    )
    print(f"OUTPUT {output_path}")


if __name__ == "__main__":
    main()
