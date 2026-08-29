"""Encode every Blender Action as a Take in a Cascadeur-native FBX.

The raw Cascadeur export supplies the static Joint graph, IDs, PreRotation
metadata, axes, units, and one prototype animation graph. This script samples
the validated Blender Action pack and clones only that animation graph. It never
calls Blender's FBX import/export scene operator for the final artifact.
"""

from __future__ import annotations

import argparse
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

FBX_BINARY_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
FBX_TIME_SECOND = 46_186_158_000
CHANNELS = ("d|X", "d|Y", "d|Z")
PROPERTIES = ("Lcl Translation", "Lcl Rotation", "Lcl Scaling")
ANIMATION_TYPES = {
    "AnimationStack",
    "AnimationLayer",
    "AnimationCurveNode",
    "AnimationCurve",
}
# Blender Z-up meters -> Cascadeur FBX Y-up centimeters.
CONVERSION = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)))


def script_arguments() -> argparse.Namespace:
    values = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--template-fbx", required=True)
    parser.add_argument("--output-fbx", required=True)
    parser.add_argument("--root-bone", default="Root")
    parser.add_argument("--armature")
    parser.add_argument("--fps", type=int, default=30)
    return parser.parse_args(values)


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


def property_record_or_none(item, name: str):
    matches = [
        child
        for child in properties70(item)
        if child[0] == "P" and child[1] and child[1][0] == name
    ]
    if len(matches) > 1:
        raise RuntimeError(
            f"Duplicate {item[0]} {item[1][1] if item[1] else ''} {name}"
        )
    return matches[0] if matches else None


def property_record(item, name: str):
    record = property_record_or_none(item, name)
    if record is None:
        raise RuntimeError(
            f"Missing {item[0]} {item[1][1] if item[1] else ''} {name}"
        )
    return record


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


def model_name(item) -> str:
    raw_name = str(item[1][1])
    suffix = "::Model"
    if not raw_name.endswith(suffix):
        raise RuntimeError(f"Unexpected Cascadeur Model name: {raw_name!r}")
    return raw_name[: -len(suffix)]


def normalized_rotation(matrix: Matrix) -> Matrix:
    return matrix.to_3x3().normalized()


def finite_vector(value: Vector, label: str) -> None:
    if any(not math.isfinite(float(component)) for component in value):
        raise RuntimeError(f"Non-finite vector at {label}: {tuple(value)}")


def find_armature(requested_name: str | None) -> bpy.types.Object:
    if requested_name:
        armature = bpy.data.objects.get(requested_name)
        if armature is None or armature.type != "ARMATURE":
            raise RuntimeError(f"--armature is not an Armature: {requested_name!r}")
        return armature
    armatures = [item for item in bpy.context.scene.objects if item.type == "ARMATURE"]
    return only(armatures, "Armature")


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
            raise RuntimeError(f"Joint hierarchy contains a cycle: {sorted(remaining)}")
    return ordered


def vector_property(item, name: str, default: tuple[float, float, float]) -> Vector:
    record = property_record_or_none(item, name)
    values = record[1][-3:] if record is not None else default
    return Vector(tuple(float(value) for value in values))


def rotation_property(item, name: str) -> Matrix:
    record = property_record_or_none(item, name)
    values = record[1][-3:] if record is not None else (0.0, 0.0, 0.0)
    return Euler(tuple(math.radians(float(value)) for value in values), "XYZ").to_matrix()


def set_vector_property(item, name: str, value: Vector) -> None:
    finite_vector(value, f"static {model_name(item)} {name}")
    record = property_record_or_none(item, name)
    if record is None:
        if name not in {"Lcl Translation", "Lcl Rotation"}:
            raise RuntimeError(f"Cannot synthesize unsupported Model property: {name}")
        record = [
            "P",
            [name, name, "", "A+", 0.0, 0.0, 0.0],
            "SSSSDDD",
            [],
        ]
        properties70(item).append(record)
    record[1][-3:] = [float(component) for component in value]


def main() -> None:
    args = script_arguments()
    if not bpy.data.filepath:
        raise RuntimeError("Open the Root Motion Action Blend before encoding.")
    if args.fps <= 0 or FBX_TIME_SECOND % args.fps != 0:
        raise RuntimeError(f"--fps must divide the FBX time second exactly: {args.fps}")
    fbx_time_frame = FBX_TIME_SECOND // args.fps

    template_path = Path(args.template_fbx).expanduser().resolve(strict=True)
    destination = Path(args.output_fbx).expanduser().resolve()
    if template_path.suffix.lower() != ".fbx" or not template_path.is_file():
        raise RuntimeError(f"--template-fbx must be an existing .fbx: {template_path}")
    if destination.suffix.lower() != ".fbx":
        raise RuntimeError(f"--output-fbx must end in .fbx: {destination}")
    if destination.exists():
        raise RuntimeError(f"Staged output already exists: {destination}")
    with template_path.open("rb") as stream:
        if stream.read(len(FBX_BINARY_MAGIC)) != FBX_BINARY_MAGIC:
            raise RuntimeError(f"Template is not a binary FBX: {template_path}")

    armature = find_armature(args.armature)
    actions = sorted(bpy.data.actions, key=lambda action: action.name)
    if not actions:
        raise RuntimeError("The Blend contains no Actions.")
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

    with tempfile.TemporaryDirectory(prefix="cascadeur-multitake-encode-") as temporary:
        temporary_root = Path(temporary)
        staged_template = temporary_root / "template.fbx"
        shutil.copy2(template_path, staged_template)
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
            raise RuntimeError("Template contains malformed or duplicate object IDs.")

        non_joint_models = [
            item
            for item in all_template_objects
            if item[0] == "Model" and (len(item[1]) < 3 or item[1][2] != "LimbNode")
        ]
        if non_joint_models:
            raise RuntimeError(
                "Animation-only template contains non-Joint Models: "
                f"{[item[1][1:] for item in non_joint_models]}"
            )
        joints = [item for item in all_template_objects if item[0] == "Model"]
        if not joints:
            raise RuntimeError("Template contains no Joints.")
        joints_by_name = {model_name(item): item for item in joints}
        if len(joints_by_name) != len(joints):
            raise RuntimeError("Template contains duplicate Joint names.")
        joint_name_by_id = {
            object_id(item): name for name, item in joints_by_name.items()
        }
        joint_id_set = set(joint_name_by_id)
        template_names = list(joints_by_name)

        template_parents = {}
        parent_connection_by_name = {}
        for name, joint in joints_by_name.items():
            parent_connections = [
                connection
                for connection in connections[3]
                if connection[0] == "C"
                and len(connection[1]) >= 3
                and connection[1][0] == "OO"
                and connection[1][1] == object_id(joint)
                and (
                    connection[1][2] in joint_id_set
                    or connection[1][2] == 0
                )
            ]
            parent_connection = only(
                parent_connections, f"{name} Joint parent connection"
            )
            parent_id = parent_connection[1][2]
            template_parents[name] = joint_name_by_id[parent_id] if parent_id else ""
            parent_connection_by_name[name] = parent_connection

        template_order = ordered_joint_names(template_names, template_parents)
        if args.root_bone not in joints_by_name:
            raise RuntimeError(f"Template is missing Root bone: {args.root_bone!r}")
        if template_parents[args.root_bone]:
            raise RuntimeError(f"Configured Root is not a template root: {args.root_bone!r}")

        actual_parents = {
            bone.name: bone.parent.name if bone.parent else ""
            for bone in armature.data.bones
        }
        if set(actual_parents) != set(template_parents):
            raise RuntimeError(
                "Blend bone set differs from Cascadeur template: "
                f"missing={sorted(set(template_parents) - set(actual_parents))} "
                f"extra={sorted(set(actual_parents) - set(template_parents))}"
            )
        hierarchy_changes = {
            name: (template_parents[name], actual_parents[name])
            for name in template_names
            if template_parents[name] != actual_parents[name]
        }
        unsupported_changes = {
            name: change
            for name, change in hierarchy_changes.items()
            if not (
                name != args.root_bone
                and change[0] == ""
                and change[1] == args.root_bone
            )
        }
        if unsupported_changes:
            raise RuntimeError(
                "Only top-level auxiliary Joints may be parented to Root: "
                f"{unsupported_changes}"
            )
        names = ordered_joint_names(template_names, actual_parents)
        if [name for name in names if not actual_parents[name]] != [args.root_bone]:
            raise RuntimeError(
                "Encoded hierarchy must have exactly one configured Root: "
                f"{[name for name in names if not actual_parents[name]]}"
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
                "Cascadeur template animation graph changed: "
                f"stacks={len(prototype_stacks)} layers={len(prototype_layers)} "
                f"nodes={len(prototype_curve_nodes)} curves={len(prototype_curves)} "
                f"joints={len(names)}"
            )
        node_attribute_count = sum(
            item[0] == "NodeAttribute" for item in all_template_objects
        )
        if node_attribute_count != len(names):
            raise RuntimeError(
                f"Expected one NodeAttribute per Joint; found {node_attribute_count} "
                f"for {len(names)} Joints."
            )

        if int(property_record(global_settings, "UpAxis")[1][-1]) != 1:
            raise RuntimeError("Cascadeur template is not Y-up.")
        if abs(float(property_record(global_settings, "UnitScaleFactor")[1][-1]) - 1.0) > 1e-9:
            raise RuntimeError("Cascadeur template is not authored in centimeters.")

        animation_object_ids = {
            object_id(item)
            for item in all_template_objects
            if item[0] in ANIMATION_TYPES
        }
        static_objects = [
            item
            for item in all_template_objects
            if object_id(item) not in animation_object_ids
        ]
        animation_objects = [
            item
            for item in all_template_objects
            if object_id(item) in animation_object_ids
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
            raise RuntimeError("Template AnimationLayer is connected incorrectly.")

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

        pre_rotations = {
            name: rotation_property(joints_by_name[name], "PreRotation")
            for name in template_names
        }
        model_local_rotations = {
            name: pre_rotations[name]
            @ rotation_property(joints_by_name[name], "Lcl Rotation")
            for name in template_names
        }
        model_local_positions = {
            name: vector_property(
                joints_by_name[name], "Lcl Translation", (0.0, 0.0, 0.0)
            )
            for name in template_names
        }
        model_global_rotations = {}
        model_global_positions = {}
        for name in template_order:
            parent = template_parents[name]
            if parent:
                model_global_rotations[name] = (
                    model_global_rotations[parent] @ model_local_rotations[name]
                )
                model_global_positions[name] = (
                    model_global_positions[parent]
                    + model_global_rotations[parent] @ model_local_positions[name]
                )
            else:
                model_global_rotations[name] = model_local_rotations[name]
                model_global_positions[name] = model_local_positions[name]

        root_id = object_id(joints_by_name[args.root_bone])
        for name, (_old_parent, new_parent) in hierarchy_changes.items():
            parent_connection_by_name[name][1][2] = root_id
            parent_rotation = model_global_rotations[new_parent]
            parent_position = model_global_positions[new_parent]
            local_position = parent_rotation.transposed() @ (
                model_global_positions[name] - parent_position
            )
            local_rotation = (
                parent_rotation.transposed() @ model_global_rotations[name]
            )
            curve_rotation = pre_rotations[name].transposed() @ local_rotation
            local_euler = curve_rotation.to_euler("XYZ")
            set_vector_property(
                joints_by_name[name], "Lcl Translation", local_position
            )
            set_vector_property(
                joints_by_name[name],
                "Lcl Rotation",
                Vector(tuple(math.degrees(float(value)) for value in local_euler)),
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
            expected_times = [frame * fbx_time_frame for frame in range(frame_count)]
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
                    parent = actual_parents[name]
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

            time_stop = (frame_count - 1) * fbx_time_frame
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
            (frame_end - frame_start) * fbx_time_frame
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

    print(
        f"SUCCESS actions={len(action_specs)} takes={len(action_specs)} "
        f"joints={len(names)} hierarchy_changes={hierarchy_changes}"
    )
    print(f"FBX_OUTPUT {destination}")


if __name__ == "__main__":
    main()
