"""Encode every Action as a Cascadeur-native FBX Take.

The canonical ``resources/cascadeur/fbx/cascy.fbx`` supplies the static Joint
hierarchy, object IDs, PreRotation values, coordinate system, and one prototype
animation graph. The script preserves that static graph and clones only its
animation objects once per Blender Action. It does not use Blender's FBX export
operator.
"""

from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

import bpy
from io_scene_fbx import encode_bin, fbx2json, json2fbx
from mathutils import Euler, Matrix, Vector


sys.modules.setdefault("encode_bin", encode_bin)

SCRIPT_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = SCRIPT_DIR.parents[2]
TEMPLATE_FBX = (
    REPOSITORY_ROOT / "resources" / "cascadeur" / "fbx" / "cascy.fbx"
).resolve()
FBX_BINARY_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
FBX_TIME_SECOND = 46_186_158_000
FPS = 30
FBX_TIME_FRAME = FBX_TIME_SECOND // FPS
CHANNELS = ("d|X", "d|Y", "d|Z")
PROPERTIES = ("Lcl Translation", "Lcl Rotation", "Lcl Scaling")
ANIMATION_TYPES = {
    "AnimationStack",
    "AnimationLayer",
    "AnimationCurveNode",
    "AnimationCurve",
}
CONVERSION = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)))


def output_path() -> Path:
    value = os.environ.get("FBX_OUTPUT", "")
    if not value:
        raise RuntimeError("Set FBX_OUTPUT.")
    path = Path(value).expanduser().resolve()
    if path.suffix.lower() != ".fbx":
        raise RuntimeError(f"FBX_OUTPUT must end in .fbx: {path}")
    return path


def only(items, description: str):
    values = list(items)
    if len(values) != 1:
        raise RuntimeError(f"Expected exactly one {description}, found {len(values)}")
    return values[0]


def section(document, name: str):
    return only((item for item in document if item[0] == name), f"FBX {name} section")


def object_id(item) -> int:
    if len(item) != 4 or not item[1] or not isinstance(item[1][0], int):
        raise RuntimeError(f"Malformed FBX object record: {item[:3]!r}")
    return item[1][0]


def properties70(item):
    return only(
        (child for child in item[3] if child[0] == "Properties70"),
        f"{item[0]} {item[1][1] if item[1] else ''} Properties70",
    )[3]


def property_record(item, name: str):
    return only(
        (
            child
            for child in properties70(item)
            if child[0] == "P" and child[1] and child[1][0] == name
        ),
        f"{item[0]} {item[1][1] if item[1] else ''} {name}",
    )


def child_record(item, name: str):
    return only((child for child in item[3] if child[0] == name), f"{name} record")


def definition_type(definitions, name: str):
    return only(
        (
            item
            for item in definitions[3]
            if item[0] == "ObjectType" and item[1] and item[1][0] == name
        ),
        f"Definitions ObjectType {name}",
    )


def definition_count_record(definitions, name: str):
    return child_record(definition_type(definitions, name), "Count")


def normalized_rotation(matrix: Matrix) -> Matrix:
    return matrix.to_3x3().normalized()


def finite_vector(value: Vector, label: str) -> None:
    if any(not math.isfinite(float(component)) for component in value):
        raise RuntimeError(f"Non-finite vector at {label}: {tuple(value)}")


def find_armature() -> bpy.types.Object:
    preferred = bpy.data.objects.get("CascyArmature")
    if preferred is not None and preferred.type == "ARMATURE":
        return preferred
    armatures = [item for item in bpy.context.scene.objects if item.type == "ARMATURE"]
    return only(armatures, "Cascy Armature")


def ordered_joint_names(template_names: list[str], parents: dict[str, str]) -> list[str]:
    ordered = []
    remaining = set(template_names)
    while remaining:
        before = len(remaining)
        for name in template_names:
            if name in remaining and (not parents[name] or parents[name] in ordered):
                ordered.append(name)
                remaining.remove(name)
        if len(remaining) == before:
            raise RuntimeError(f"Cascy template Joint hierarchy contains a cycle: {remaining}")
    return ordered


def main() -> None:
    if not bpy.data.filepath:
        raise RuntimeError("Open the Cascy Action Blend before exporting.")
    if not TEMPLATE_FBX.is_file() or TEMPLATE_FBX.stat().st_size <= 0:
        raise RuntimeError(f"Cascy template FBX is missing: {TEMPLATE_FBX}")
    with TEMPLATE_FBX.open("rb") as stream:
        if stream.read(len(FBX_BINARY_MAGIC)) != FBX_BINARY_MAGIC:
            raise RuntimeError(f"Cascy template is not a binary FBX: {TEMPLATE_FBX}")

    destination = output_path()
    if destination.exists() and os.environ.get("OVERWRITE", "0") != "1":
        raise RuntimeError(
            f"Output already exists: {destination}. Set OVERWRITE=1 to replace it."
        )

    armature = find_armature()
    actions = sorted(bpy.data.actions, key=lambda action: action.name)
    if not actions:
        raise RuntimeError("The Cascy Blend contains no Actions.")
    action_specs = []
    for action in actions:
        frame_start = math.floor(action.frame_range[0])
        frame_end = math.ceil(action.frame_range[1])
        if frame_end < frame_start:
            raise RuntimeError(f"Action has an invalid frame range: {action.name!r}")
        action_specs.append((action, frame_start, frame_end))

    armature.animation_data_create()
    armature.animation_data.use_nla = False
    destination.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="cascy-multitake-") as temporary:
        temporary_root = Path(temporary)
        staged_template = temporary_root / "template.fbx"
        shutil.copy2(TEMPLATE_FBX, staged_template)
        fbx2json.fbx2json(str(staged_template))
        template_json = staged_template.with_suffix(".json")
        document = json.loads(template_json.read_text(encoding="ascii"))

        definitions = section(document, "Definitions")
        objects = section(document, "Objects")
        connections = section(document, "Connections")
        takes = section(document, "Takes")
        global_settings = section(document, "GlobalSettings")
        all_template_objects = list(objects[3])
        all_template_ids = {
            object_id(item)
            for item in all_template_objects
            if len(item) == 4 and item[1] and isinstance(item[1][0], int)
        }
        if len(all_template_ids) != len(all_template_objects):
            raise RuntimeError("Cascy template contains malformed or duplicate object IDs.")
        template_by_id = {object_id(item): item for item in all_template_objects}

        joints = [
            item
            for item in all_template_objects
            if item[0] == "Model" and len(item[1]) >= 3 and item[1][2] == "LimbNode"
        ]
        if len(joints) != 66:
            raise RuntimeError(f"Cascy template has {len(joints)} Joints, expected 66.")
        joints_by_name = {
            item[1][1].removesuffix("::Model"): item for item in joints
        }
        if len(joints_by_name) != len(joints):
            raise RuntimeError("Cascy template contains duplicate Joint names.")
        joint_name_by_id = {
            object_id(item): name for name, item in joints_by_name.items()
        }
        joint_id_set = set(joint_name_by_id)
        template_names = list(joints_by_name)
        parents = {}
        for name, joint in joints_by_name.items():
            parent_ids = [
                connection[1][2]
                for connection in connections[3]
                if connection[0] == "C"
                and len(connection[1]) >= 3
                and connection[1][0] == "OO"
                and connection[1][1] == object_id(joint)
                and connection[1][2] in joint_id_set
            ]
            if len(parent_ids) > 1:
                raise RuntimeError(f"Joint has multiple Joint parents: {name!r}")
            parents[name] = joint_name_by_id[parent_ids[0]] if parent_ids else ""
        names = ordered_joint_names(template_names, parents)
        roots = [name for name in names if not parents[name]]
        if roots != ["pelvis"]:
            raise RuntimeError(f"Cascy template root changed: {roots}")

        actual_signature = {
            bone.name: bone.parent.name if bone.parent else ""
            for bone in armature.data.bones
        }
        if actual_signature != parents:
            missing = sorted(set(parents) - set(actual_signature))
            extra = sorted(set(actual_signature) - set(parents))
            wrong_parent = sorted(
                name
                for name in set(actual_signature) & set(parents)
                if actual_signature[name] != parents[name]
            )
            raise RuntimeError(
                "Cascy Blend hierarchy differs from the template: "
                f"missing={missing} extra={extra} wrong_parent={wrong_parent}"
            )

        prototype_stacks = [
            item for item in all_template_objects if item[0] == "AnimationStack"
        ]
        prototype_layers = [
            item for item in all_template_objects if item[0] == "AnimationLayer"
        ]
        prototype_curve_nodes = [
            item for item in all_template_objects if item[0] == "AnimationCurveNode"
        ]
        prototype_curves = [
            item for item in all_template_objects if item[0] == "AnimationCurve"
        ]
        curve_nodes_per_action = len(names) * len(PROPERTIES)
        curves_per_action = curve_nodes_per_action * len(CHANNELS)
        if (
            len(prototype_stacks) != 1
            or len(prototype_layers) != 1
            or len(prototype_curve_nodes) != curve_nodes_per_action
            or len(prototype_curves) != curves_per_action
        ):
            raise RuntimeError(
                "Cascy template animation graph changed: "
                f"stacks={len(prototype_stacks)} layers={len(prototype_layers)} "
                f"nodes={len(prototype_curve_nodes)} curves={len(prototype_curves)}"
            )

        if int(property_record(global_settings, "UpAxis")[1][-1]) != 1:
            raise RuntimeError("Cascy template is not Y-up.")
        if abs(
            float(property_record(global_settings, "UnitScaleFactor")[1][-1]) - 1.0
        ) > 1e-9:
            raise RuntimeError("Cascy template is not authored in centimeters.")

        animation_object_ids = {
            object_id(item)
            for item in all_template_objects
            if item[0] in ANIMATION_TYPES
        }
        static_objects = [
            item for item in all_template_objects if object_id(item) not in animation_object_ids
        ]
        animation_objects = [
            item for item in all_template_objects if object_id(item) in animation_object_ids
        ]
        static_connections = []
        animation_connections = []
        for connection in connections[3]:
            if connection[0] != "C" or len(connection[1]) < 3:
                raise RuntimeError(f"Malformed FBX connection: {connection!r}")
            source_id = connection[1][1]
            target_id = connection[1][2]
            if source_id in animation_object_ids or target_id in animation_object_ids:
                animation_connections.append(connection)
            else:
                static_connections.append(connection)

        prototype_stack_id = object_id(prototype_stacks[0])
        prototype_layer_id = object_id(prototype_layers[0])
        layer_for_stack = only(
            (
                connection[1][1]
                for connection in animation_connections
                if connection[1][0] == "OO"
                and connection[1][2] == prototype_stack_id
            ),
            "prototype AnimationLayer-to-AnimationStack connection",
        )
        if layer_for_stack != prototype_layer_id:
            raise RuntimeError("Cascy template AnimationLayer is connected incorrectly.")

        prototype_node_by_joint_property = {}
        prototype_curve_by_node_channel = {}
        for name in names:
            joint_id = object_id(joints_by_name[name])
            for property_name in PROPERTIES:
                node_id = only(
                    (
                        connection[1][1]
                        for connection in animation_connections
                        if connection[1][0] == "OP"
                        and len(connection[1]) >= 4
                        and connection[1][2] == joint_id
                        and connection[1][3] == property_name
                    ),
                    f"prototype {name} {property_name} AnimationCurveNode",
                )
                prototype_node_by_joint_property[(name, property_name)] = node_id
                for channel in CHANNELS:
                    curve_id = only(
                        (
                            connection[1][1]
                            for connection in animation_connections
                            if connection[1][0] == "OP"
                            and len(connection[1]) >= 4
                            and connection[1][2] == node_id
                            and connection[1][3] == channel
                        ),
                        f"prototype {name} {property_name} {channel} AnimationCurve",
                    )
                    prototype_curve_by_node_channel[(node_id, channel)] = curve_id

        pre_rotations = {}
        model_local_rotations = {}
        model_global_rotations = {}
        for name in names:
            joint = joints_by_name[name]
            pre_values = property_record(joint, "PreRotation")[1][-3:]
            pre_rotation = Euler(
                tuple(math.radians(float(value)) for value in pre_values), "XYZ"
            ).to_matrix()
            lcl_values = property_record(joint, "Lcl Rotation")[1][-3:]
            lcl_rotation = Euler(
                tuple(math.radians(float(value)) for value in lcl_values), "XYZ"
            ).to_matrix()
            pre_rotations[name] = pre_rotation
            model_local_rotations[name] = pre_rotation @ lcl_rotation
            parent = parents[name]
            model_global_rotations[name] = (
                model_global_rotations[parent] @ model_local_rotations[name]
                if parent
                else model_local_rotations[name]
            )

        rest_rotations = {}
        for name in names:
            rest_world = armature.matrix_world @ armature.data.bones[name].matrix_local
            blender_rest_rotation = normalized_rotation(rest_world)
            rest_rotations[name] = (
                CONVERSION @ blender_rest_rotation @ CONVERSION.transposed()
            )

        prototype_take = only(
            (item for item in takes[3] if item[0] == "Take"),
            "prototype FBX Take",
        )
        current_take = only(
            (item for item in takes[3] if item[0] == "Current"),
            "FBX Current record",
        )
        current_take[1][0] = actions[0].name
        new_takes = [current_take]
        new_objects = list(static_objects)
        new_connections = list(static_connections)
        next_id = max(all_template_ids) + 1
        scene = bpy.context.scene

        for action_index, (action, frame_start, frame_end) in enumerate(action_specs, 1):
            armature.animation_data.action = action
            scene.frame_start = frame_start
            scene.frame_end = frame_end
            frame_count = frame_end - frame_start + 1
            expected_times = [frame * FBX_TIME_FRAME for frame in range(frame_count)]
            values = {
                name: {
                    "Lcl Translation": [[], [], []],
                    "Lcl Rotation": [[], [], []],
                    "Lcl Scaling": [[1.0] * frame_count for _ in range(3)],
                }
                for name in names
            }
            previous_eulers = {name: None for name in names}
            print(
                f"ENCODE_ACTION {action_index}/{len(action_specs)} "
                f"name={action.name} frames={frame_count}"
            )

            for frame in range(frame_start, frame_end + 1):
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                global_rotations = {}
                global_positions = {}
                for name in names:
                    world = armature.matrix_world @ armature.pose.bones[name].matrix
                    blender_rotation = normalized_rotation(world)
                    cascadeur_rotation = (
                        CONVERSION @ blender_rotation @ CONVERSION.transposed()
                    )
                    rotation_delta = (
                        cascadeur_rotation @ rest_rotations[name].transposed()
                    )
                    global_rotations[name] = (
                        rotation_delta @ model_global_rotations[name]
                    )
                    position = (CONVERSION @ world.translation) * 100.0
                    finite_vector(position, f"frame={frame} position {name}")
                    global_positions[name] = position

                for name in names:
                    parent = parents[name]
                    if parent:
                        local_rotation = (
                            global_rotations[parent].transposed()
                            @ global_rotations[name]
                        )
                        local_position = (
                            global_rotations[parent].transposed()
                            @ (global_positions[name] - global_positions[parent])
                        )
                    else:
                        local_rotation = global_rotations[name]
                        local_position = global_positions[name]
                    curve_rotation = pre_rotations[name].transposed() @ local_rotation
                    curve_euler = curve_rotation.to_euler(
                        "XYZ", previous_eulers[name]
                    )
                    previous_eulers[name] = curve_euler.copy()
                    for axis in range(3):
                        values[name]["Lcl Translation"][axis].append(
                            float(local_position[axis])
                        )
                        values[name]["Lcl Rotation"][axis].append(
                            math.degrees(float(curve_euler[axis]))
                        )

            id_map = {}
            clones = []
            clone_by_id = {}
            for prototype in animation_objects:
                clone = copy.deepcopy(prototype)
                old_id = object_id(prototype)
                new_id = next_id
                next_id += 1
                id_map[old_id] = new_id
                clone[1][0] = new_id
                clones.append(clone)
                clone_by_id[new_id] = clone
            cloned_stack = clone_by_id[id_map[prototype_stack_id]]
            cloned_layer = clone_by_id[id_map[prototype_layer_id]]
            cloned_stack[1][1] = f"{action.name}::AnimStack"
            cloned_layer[1][1] = f"{action.name}::AnimLayer"

            for name in names:
                for property_name in PROPERTIES:
                    prototype_node_id = prototype_node_by_joint_property[
                        (name, property_name)
                    ]
                    cloned_node = clone_by_id[id_map[prototype_node_id]]
                    for axis, channel in enumerate(CHANNELS):
                        channel_values = values[name][property_name][axis]
                        property_record(cloned_node, channel)[1][-1] = channel_values[0]
                        prototype_curve_id = prototype_curve_by_node_channel[
                            (prototype_node_id, channel)
                        ]
                        cloned_curve = clone_by_id[id_map[prototype_curve_id]]
                        child_record(cloned_curve, "KeyTime")[1][0] = list(
                            expected_times
                        )
                        child_record(cloned_curve, "KeyValueFloat")[1][0] = list(
                            channel_values
                        )
                        references = child_record(
                            cloned_curve, "KeyAttrRefCount"
                        )[1][0]
                        if len(references) != 1:
                            raise RuntimeError(
                                f"Unexpected curve attributes at {name} "
                                f"{property_name} {channel}."
                            )
                        references[0] = frame_count

            cloned_connections = []
            for prototype_connection in animation_connections:
                cloned_connection = copy.deepcopy(prototype_connection)
                for id_index in (1, 2):
                    old_id = cloned_connection[1][id_index]
                    if old_id in id_map:
                        cloned_connection[1][id_index] = id_map[old_id]
                cloned_connections.append(cloned_connection)
            new_objects.extend(clones)
            new_connections.extend(cloned_connections)

            time_stop = (frame_count - 1) * FBX_TIME_FRAME
            take = copy.deepcopy(prototype_take)
            take[1][0] = action.name
            child_record(take, "FileName")[1][0] = action.name + ".tak"
            child_record(take, "LocalTime")[1][:] = [0, time_stop]
            child_record(take, "ReferenceTime")[1][:] = [0, time_stop]
            new_takes.append(take)

        objects[3][:] = new_objects
        connections[3][:] = new_connections
        takes[3][:] = new_takes
        max_time_stop = max(
            (frame_end - frame_start) * FBX_TIME_FRAME
            for _action, frame_start, frame_end in action_specs
        )
        property_record(global_settings, "TimeSpanStart")[1][-1] = 0
        property_record(global_settings, "TimeSpanStop")[1][-1] = max_time_stop

        action_count = len(action_specs)
        definition_count_record(definitions, "AnimationStack")[1][0] = action_count
        definition_count_record(definitions, "AnimationLayer")[1][0] = action_count
        definition_count_record(definitions, "AnimationCurveNode")[1][0] = (
            action_count * curve_nodes_per_action
        )
        definition_count_record(definitions, "AnimationCurve")[1][0] = (
            action_count * curves_per_action
        )
        child_record(definitions, "Count")[1][0] = len(new_objects) + 1

        encoded_json = temporary_root / "encoded.json"
        with encoded_json.open("w", encoding="ascii") as stream:
            json.dump(document, stream, ensure_ascii=True, separators=(",", ":"))
        json2fbx.json2fbx(str(encoded_json))
        staged_output = encoded_json.with_suffix(".fbx")
        if not staged_output.is_file() or staged_output.stat().st_size <= 0:
            raise RuntimeError("FBX encoder did not create the output file.")
        with staged_output.open("rb") as stream:
            if stream.read(len(FBX_BINARY_MAGIC)) != FBX_BINARY_MAGIC:
                raise RuntimeError("Encoded output is not a binary FBX.")
        os.replace(staged_output, destination)

    success_marker = os.environ.get("SUCCESS_MARKER", "")
    if success_marker:
        marker = Path(success_marker).expanduser().resolve()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("ok\n", encoding="utf-8")

    print(f"SUCCESS actions={len(action_specs)} takes={len(action_specs)} joints=66")
    print(f"FBX_OUTPUT {destination}")


if __name__ == "__main__":
    main()
