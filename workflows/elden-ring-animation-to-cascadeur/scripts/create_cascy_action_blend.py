"""Retarget every source Action onto the canonical Cascy FBX skeleton.

The source Blend may contain animated Armature object transforms. Each Action
is evaluated in world space, so that global motion is baked directly onto
Cascy's pelvis without creating an intermediate Root-Motion Blend.

Required environment variables:

    CASCY_FBX_INPUT
    CASCY_BLEND_OUTPUT

Optional environment variables:

    SOURCE_ARMATURE_NAME
    RETARGET_SCALE: Positive translation scale; zero means automatic.
    MAX_MATRIX_ERROR: Full-frame bake tolerance, default 1e-4.
    OVERWRITE: Set to 1 to replace the exact output.
    SUCCESS_MARKER
"""

from __future__ import annotations

import math
import os
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


CASCY_ARMATURE = "CascyArmature"
CASCY_MESH = "CascyMesh"
CASCY_ROOT = "pelvis"
SOURCE_HIPS = "Pelvis"

# Target Cascy joint -> Elden Ring c0000 joint. Unmapped end joints and helpers
# inherit their mapped parent and are still keyed on every frame.
ELDEN_RING_TO_CASCY = {
    "pelvis": "Pelvis",
    "stomach": "Spine",
    "chest": "Spine2",
    "neck": "Neck",
    "head": "Head",
    "clavicle_l": "L_Clavicle",
    "arm_l": "L_UpperArm",
    "arm_twist_l": "L_UpArmTwist",
    "forearm_l": "L_Forearm",
    "hand_l": "L_Hand",
    "clavicle_r": "R_Clavicle",
    "arm_r": "R_UpperArm",
    "arm_twist_r": "R_UpArmTwist",
    "forearm_r": "R_Forearm",
    "hand_r": "R_Hand",
    "thigh_l": "L_Thigh",
    "calf_l": "L_Calf",
    "foot_l": "L_Foot",
    "toe_l": "L_Toe0",
    "thigh_r": "R_Thigh",
    "calf_r": "R_Calf",
    "foot_r": "R_Foot",
    "toe_r": "R_Toe0",
}

for side, source_side in (("l", "L"), ("r", "R")):
    for target_digit, source_digit in (
        ("thumb", "0"),
        ("index", "1"),
        ("middle", "2"),
        ("ring", "3"),
        ("pinky", "4"),
    ):
        ELDEN_RING_TO_CASCY[f"f_{target_digit}1_{side}"] = (
            f"{source_side}_Finger{source_digit}"
        )
        ELDEN_RING_TO_CASCY[f"f_{target_digit}2_{side}"] = (
            f"{source_side}_Finger{source_digit}1"
        )
        ELDEN_RING_TO_CASCY[f"f_{target_digit}3_{side}"] = (
            f"{source_side}_Finger{source_digit}2"
        )


def required_path(environment_name: str, suffix: str) -> Path:
    value = os.environ.get(environment_name, "")
    if not value:
        raise RuntimeError(f"Set {environment_name}.")
    path = Path(value).expanduser().resolve()
    if path.suffix.lower() != suffix:
        raise RuntimeError(f"{environment_name} must end in {suffix}: {path}")
    return path


def find_source_armature() -> bpy.types.Object:
    requested = os.environ.get("SOURCE_ARMATURE_NAME", "")
    if requested:
        item = bpy.data.objects.get(requested)
        if item is None or item.type != "ARMATURE":
            raise RuntimeError(
                f"SOURCE_ARMATURE_NAME is not an Armature: {requested!r}"
            )
        return item

    armatures = [item for item in bpy.context.scene.objects if item.type == "ARMATURE"]
    if len(armatures) == 1:
        return armatures[0]

    preferred = bpy.data.objects.get("ER_Base_Male Armature")
    if preferred is not None and preferred.type == "ARMATURE":
        return preferred

    raise RuntimeError(
        f"Could not select one source Armature: {[item.name for item in armatures]}"
    )


def bone_depth(bone: bpy.types.Bone) -> int:
    depth = 0
    parent = bone.parent
    while parent is not None:
        depth += 1
        parent = parent.parent
    return depth


def normalized_rotation(matrix: Matrix) -> Quaternion:
    return matrix.to_3x3().normalized().to_quaternion().normalized()


def matrix_error(left: Matrix, right: Matrix) -> float:
    return max(
        abs(left[row][column] - right[row][column])
        for row in range(4)
        for column in range(4)
    )


def key_pose_transform(pose_bone: bpy.types.PoseBone, frame: int) -> None:
    pose_bone.keyframe_insert("location", frame=frame, group=pose_bone.name)
    pose_bone.keyframe_insert(
        "rotation_quaternion", frame=frame, group=pose_bone.name
    )
    pose_bone.keyframe_insert("scale", frame=frame, group=pose_bone.name)


def action_fcurves(action: bpy.types.Action):
    if getattr(action, "is_action_layered", False):
        for layer in action.layers:
            for strip in layer.strips:
                for channelbag in getattr(strip, "channelbags", ()):
                    yield from channelbag.fcurves
        return
    yield from action.fcurves


def rest_basis(
    armature: bpy.types.Object,
    left_leg: str,
    right_leg: str,
    pelvis: str,
    head: str,
) -> Matrix:
    def world_head(name: str) -> Vector:
        return armature.matrix_world @ armature.data.bones[name].head_local

    left = world_head(left_leg)
    right = world_head(right_leg)
    pelvis_position = world_head(pelvis)
    head_position = world_head(head)
    right_axis = (right - left).normalized()
    up_axis = (head_position - pelvis_position).normalized()
    right_axis = (right_axis - up_axis * right_axis.dot(up_axis)).normalized()
    forward_axis = right_axis.cross(up_axis).normalized()
    up_axis = forward_axis.cross(right_axis).normalized()
    basis = Matrix.Identity(4)
    for row in range(3):
        basis[row][0] = right_axis[row]
        basis[row][1] = forward_axis[row]
        basis[row][2] = up_axis[row]
    return basis


def leg_length(
    armature: bpy.types.Object,
    pelvis: str,
    left_foot: str,
    right_foot: str,
) -> float:
    pelvis_position = armature.matrix_world @ armature.data.bones[pelvis].head_local
    left = armature.matrix_world @ armature.data.bones[left_foot].head_local
    right = armature.matrix_world @ armature.data.bones[right_foot].head_local
    return (pelvis_position - ((left + right) * 0.5)).length


def reset_pose(armature: bpy.types.Object) -> None:
    for pose_bone in armature.pose.bones:
        pose_bone.matrix_basis.identity()


def main() -> None:
    if not bpy.data.filepath:
        raise RuntimeError("Open the source HKX Action Blend before retargeting.")

    source_blend = Path(bpy.data.filepath).resolve()
    cascy_fbx = required_path("CASCY_FBX_INPUT", ".fbx")
    blend_output = required_path("CASCY_BLEND_OUTPUT", ".blend")
    if not cascy_fbx.is_file() or cascy_fbx.stat().st_size <= 0:
        raise RuntimeError(f"Cascy FBX does not exist or is empty: {cascy_fbx}")
    if blend_output == source_blend:
        raise RuntimeError("Refusing to overwrite the source Blend.")
    if blend_output.exists() and os.environ.get("OVERWRITE", "0") != "1":
        raise RuntimeError(
            f"Output already exists: {blend_output}. Set OVERWRITE=1 to replace it."
        )

    max_matrix_error = float(os.environ.get("MAX_MATRIX_ERROR", "1e-4"))
    if not math.isfinite(max_matrix_error) or max_matrix_error <= 0:
        raise RuntimeError("MAX_MATRIX_ERROR must be a positive finite number.")

    configured_scale = float(os.environ.get("RETARGET_SCALE", "0"))
    if not math.isfinite(configured_scale) or configured_scale < 0:
        raise RuntimeError(
            "RETARGET_SCALE must be positive, or zero for automatic scaling."
        )

    source = find_source_armature()
    required_source_bones = set(ELDEN_RING_TO_CASCY.values()) | {SOURCE_HIPS}
    missing_source = sorted(required_source_bones - set(source.data.bones.keys()))
    if missing_source:
        raise RuntimeError(
            f"Elden Ring source skeleton is missing mapped bones: {missing_source}"
        )

    source_actions = sorted(bpy.data.actions, key=lambda action: action.name)
    if not source_actions:
        raise RuntimeError("The source Blend contains no Actions.")
    action_specs = []
    for action in source_actions:
        frame_start = math.floor(action.frame_range[0])
        frame_end = math.ceil(action.frame_range[1])
        if frame_end < frame_start:
            raise RuntimeError(f"Action has an invalid frame range: {action.name!r}")
        action_specs.append((action.name, action, frame_start, frame_end))

    source.animation_data_create()
    source.animation_data.use_nla = False
    source.animation_data.action = None
    scene = bpy.context.scene
    scene.frame_set(scene.frame_current)
    bpy.context.view_layer.update()
    source_static_world = source.matrix_world.copy()

    objects_before_import = set(scene.objects)
    actions_before_import = set(bpy.data.actions)
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    import_result = bpy.ops.import_scene.fbx(
        filepath=str(cascy_fbx),
        global_scale=1.0,
        use_manual_orientation=False,
        use_anim=False,
        ignore_leaf_bones=False,
        force_connect_children=False,
        automatic_bone_orientation=False,
        use_prepost_rot=True,
    )
    if import_result != {"FINISHED"}:
        raise RuntimeError(f"Cascy FBX import failed: {import_result}")

    imported_objects = set(scene.objects) - objects_before_import
    imported_armatures = sorted(
        (item for item in imported_objects if item.type == "ARMATURE"),
        key=lambda item: item.name,
    )
    if len(imported_armatures) != 1:
        raise RuntimeError(
            "Cascy FBX must contain exactly one Armature: "
            f"{[item.name for item in imported_armatures]}"
        )
    target = imported_armatures[0]
    target_meshes = sorted(
        (item for item in imported_objects if item.type == "MESH"),
        key=lambda item: item.name,
    )

    for imported_action in set(bpy.data.actions) - actions_before_import:
        bpy.data.actions.remove(imported_action)
    if target.animation_data is not None:
        target.animation_data_clear()

    if target.parent is not None:
        target_world = target.matrix_world.copy()
        target.parent = None
        target.matrix_world = target_world
    for mesh in target_meshes:
        if mesh.parent is not None and mesh.parent != target:
            mesh_world = mesh.matrix_world.copy()
            mesh.parent = None
            mesh.matrix_world = mesh_world

    missing_target = sorted(set(ELDEN_RING_TO_CASCY) - set(target.data.bones.keys()))
    if missing_target:
        raise RuntimeError(f"Cascy target is missing mapped bones: {missing_target}")

    scene.render.fps = 30
    scene.render.fps_base = 1.0
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    source.matrix_world = source_static_world
    source_basis = rest_basis(source, "L_Thigh", "R_Thigh", SOURCE_HIPS, "Head")
    target_basis = rest_basis(target, "thigh_l", "thigh_r", CASCY_ROOT, "head")
    alignment = target_basis @ source_basis.inverted()
    alignment_rotation = normalized_rotation(alignment)
    translation_scale = configured_scale or (
        leg_length(target, CASCY_ROOT, "foot_l", "foot_r")
        / leg_length(source, SOURCE_HIPS, "L_Foot", "R_Foot")
    )
    if not math.isfinite(translation_scale) or translation_scale <= 0:
        raise RuntimeError(f"Invalid retarget translation scale: {translation_scale}")

    source_rest_world = {
        name: source_static_world @ source.data.bones[name].matrix_local
        for name in required_source_bones
    }
    target_rest_world = {
        name: target.matrix_world @ target.data.bones[name].matrix_local
        for name in target.data.bones.keys()
    }

    target.animation_data_create()
    target.animation_data.use_nla = False
    target.animation_data.action = None
    ordered_target_bones = tuple(sorted(target.data.bones, key=bone_depth))
    target_bone_names = tuple(bone.name for bone in ordered_target_bones)
    for pose_bone in target.pose.bones:
        pose_bone.rotation_mode = "QUATERNION"

    temporary_prefix = "__source_hkx_action__"
    if any(action.name.startswith(temporary_prefix) for action in bpy.data.actions):
        raise RuntimeError(
            f"Source Action uses the reserved prefix: {temporary_prefix!r}"
        )
    for index, (_name, action, _start, _end) in enumerate(action_specs):
        action.name = f"{temporary_prefix}{index:04d}"

    output_actions = []
    global_max_pose_error = 0.0
    for action_index, (output_name, source_action, frame_start, frame_end) in enumerate(
        action_specs, 1
    ):
        source.animation_data.action = source_action
        output_action = bpy.data.actions.new(output_name)
        if output_action.name != output_name:
            raise RuntimeError(
                "Could not reserve exact target Action name: "
                f"expected={output_name!r} actual={output_action.name!r}"
            )
        output_action.use_fake_user = True
        output_action["source_action"] = output_name
        output_action["frame_start"] = frame_start
        output_action["frame_end"] = frame_end
        target.animation_data.action = output_action

        frames = tuple(range(frame_start, frame_end + 1))
        scene.frame_start = frame_start
        scene.frame_end = frame_end
        scene.frame_set(frame_start)
        bpy.context.view_layer.update()

        source_first_pelvis = source.matrix_world @ source.pose.bones[SOURCE_HIPS].matrix
        source_first_delta = (
            source_first_pelvis.translation
            - source_rest_world[SOURCE_HIPS].translation
        )
        aligned_first_delta = alignment_rotation @ source_first_delta
        aligned_first_delta.z = 0.0

        expected_samples: dict[int, dict[str, Matrix]] = {}
        previous_quaternions: dict[str, Quaternion] = {}
        print(
            f"RETARGET_ACTION {action_index}/{len(action_specs)} "
            f"name={output_name} frames={len(frames)}"
        )

        for frame in frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            source_pose_world = {
                source_name: source.matrix_world
                @ source.pose.bones[source_name].matrix
                for source_name in required_source_bones
            }

            reset_pose(target)
            bpy.context.view_layer.update()

            for bone in ordered_target_bones:
                target_name = bone.name
                source_name = ELDEN_RING_TO_CASCY.get(target_name)
                if source_name is None:
                    continue

                source_rest_rotation = normalized_rotation(
                    source_rest_world[source_name]
                )
                source_pose_rotation = normalized_rotation(
                    source_pose_world[source_name]
                )
                source_delta = source_pose_rotation @ source_rest_rotation.inverted()
                aligned_delta = (
                    alignment_rotation
                    @ source_delta
                    @ alignment_rotation.inverted()
                )
                desired_world_rotation = aligned_delta @ normalized_rotation(
                    target_rest_world[target_name]
                )
                desired_armature_rotation = (
                    normalized_rotation(target.matrix_world).inverted()
                    @ desired_world_rotation
                )

                pose_bone = target.pose.bones[target_name]
                target_matrix = desired_armature_rotation.to_matrix().to_4x4()
                target_matrix.translation = pose_bone.matrix.translation.copy()
                if target_name == CASCY_ROOT:
                    source_delta_translation = (
                        source_pose_world[source_name].translation
                        - source_rest_world[source_name].translation
                    )
                    aligned_translation = (
                        alignment_rotation @ source_delta_translation
                    )
                    aligned_translation.x -= aligned_first_delta.x
                    aligned_translation.y -= aligned_first_delta.y
                    aligned_translation *= translation_scale
                    desired_world_position = (
                        target_rest_world[target_name].translation
                        + aligned_translation
                    )
                    target_matrix.translation = (
                        target.matrix_world.inverted() @ desired_world_position
                    )

                pose_bone.matrix = target_matrix
                bpy.context.view_layer.update()

            for pose_bone in target.pose.bones:
                quaternion = pose_bone.rotation_quaternion.copy().normalized()
                previous = previous_quaternions.get(pose_bone.name)
                if previous is not None:
                    quaternion.make_compatible(previous)
                pose_bone.rotation_quaternion = quaternion
                previous_quaternions[pose_bone.name] = quaternion.copy()
                key_pose_transform(pose_bone, frame)

            bpy.context.view_layer.update()
            expected_samples[frame] = {
                name: target.matrix_world @ target.pose.bones[name].matrix
                for name in target_bone_names
            }

        for curve in action_fcurves(output_action):
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"

        action_max_error = 0.0
        action_worst = None
        target.animation_data.action = output_action
        for frame in frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            for bone_name in target_bone_names:
                actual = target.matrix_world @ target.pose.bones[bone_name].matrix
                error = matrix_error(actual, expected_samples[frame][bone_name])
                if error > action_max_error:
                    action_max_error = error
                    action_worst = (frame, bone_name)
        del expected_samples

        if action_max_error > max_matrix_error:
            raise RuntimeError(
                "Cascy retarget bake failed: "
                f"action={output_name} max_error={action_max_error} "
                f"worst={action_worst}"
            )
        global_max_pose_error = max(global_max_pose_error, action_max_error)
        output_actions.append(output_action)

    preserved_objects = set(target_meshes) | {target}
    for scene_object in list(scene.objects):
        if scene_object not in preserved_objects:
            bpy.data.objects.remove(scene_object, do_unlink=True)
    for action in list(bpy.data.actions):
        if action not in output_actions:
            bpy.data.actions.remove(action)

    expected_action_names = {item[0] for item in action_specs}
    if {action.name for action in bpy.data.actions} != expected_action_names:
        raise RuntimeError("Final Cascy Blend Action set changed during cleanup.")

    target.name = CASCY_ARMATURE
    for index, mesh in enumerate(target_meshes):
        mesh.name = CASCY_MESH if index == 0 else f"{CASCY_MESH}_{index + 1}"

    target.animation_data_create()
    target.animation_data.use_nla = False
    target.animation_data.action = output_actions[0]
    target["cascy_profile_id"] = "cascy"
    target["cascy_reference_fbx"] = cascy_fbx.name
    target["source_blend"] = source_blend.name
    target["animation_count"] = len(output_actions)
    target["retarget_translation_scale"] = translation_scale
    target["root_motion_carrier"] = CASCY_ROOT
    target["root_motion_source"] = "evaluated_armature_world_pelvis"
    target["mapped_bone_count"] = len(ELDEN_RING_TO_CASCY)

    scene.frame_start = action_specs[0][2]
    scene.frame_end = action_specs[0][3]
    scene.frame_set(action_specs[0][2])
    bpy.context.view_layer.update()

    blend_output.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_output), check_existing=False)
    if not blend_output.is_file() or blend_output.stat().st_size == 0:
        raise RuntimeError(f"Cascy Blend was not created: {blend_output}")

    success_marker = os.environ.get("SUCCESS_MARKER", "")
    if success_marker:
        marker = Path(success_marker).expanduser().resolve()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("ok\n", encoding="utf-8")

    print(
        f"SUCCESS actions={len(output_actions)} bones={len(target_bone_names)} "
        f"mapped={len(ELDEN_RING_TO_CASCY)} scale={translation_scale} "
        f"max_pose_error={global_max_pose_error}"
    )
    print(f"BLEND_OUTPUT {blend_output}")


if __name__ == "__main__":
    main()
