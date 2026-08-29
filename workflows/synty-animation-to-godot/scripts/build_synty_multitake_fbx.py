"""Merge loose Synty Polygon animation FBXs into one strict Multi-Take FBX.

This script runs inside Blender only to reuse Blender's binary FBX decoder and
encoder. It never imports the source FBXs into a Blender scene and never calls
the FBX exporter. Existing Animation objects and curve payloads are cloned
verbatim and reconnected to one canonical 52-bone Synty graph.
"""

from __future__ import annotations

from collections import Counter
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from io_scene_fbx import encode_bin, fbx2json, json2fbx


sys.modules.setdefault("encode_bin", encode_bin)

FBX_BINARY_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
ANIMATION_TYPES = {
    "AnimationStack",
    "AnimationLayer",
    "AnimationCurveNode",
    "AnimationCurve",
}
EXPECTED_BONE_COUNT = 52
ALLOWED_BONE_COUNTS = {50, 52}
OPTIONAL_PROP_PARENTS = {
    "Prop_L": "Hand_L",
    "Prop_R": "Hand_R",
}
CRITICAL_MODEL_PROPERTIES = (
    "PreRotation",
    "PostRotation",
    "RotationOrder",
    "RotationOffset",
    "RotationPivot",
    "ScalingOffset",
    "ScalingPivot",
    "GeometricTranslation",
    "GeometricRotation",
    "GeometricScaling",
    "InheritType",
)
CRITICAL_GLOBAL_PROPERTIES = (
    "UpAxis",
    "UpAxisSign",
    "FrontAxis",
    "FrontAxisSign",
    "CoordAxis",
    "CoordAxisSign",
    "UnitScaleFactor",
    "OriginalUnitScaleFactor",
    "TimeMode",
    "CustomFrameRate",
)


def env_path(name: str, *, required: bool) -> Path | None:
    value = os.environ.get(name, "").strip()
    if not value:
        if required:
            raise RuntimeError(f"Set {name}.")
        return None
    return Path(value).expanduser().resolve()


def parse_positive_integer(name: str) -> int | None:
    value = os.environ.get(name, "").strip()
    if not value:
        return None
    try:
        parsed = int(value)
    except ValueError as error:
        raise RuntimeError(f"{name} must be a positive integer: {value!r}") from error
    if parsed <= 0:
        raise RuntimeError(f"{name} must be a positive integer: {value!r}")
    return parsed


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


def child_records(item, name: str):
    return [child for child in item[3] if child[0] == name]


def child_record(item, name: str):
    return only(child_records(item, name), f"{item[0]} {name} record")


def properties70(item):
    return child_record(item, "Properties70")[3]


def property_record_or_none(item, name: str):
    matches = [
        child
        for child in properties70(item)
        if child[0] == "P" and child[1] and child[1][0] == name
    ]
    if len(matches) > 1:
        raise RuntimeError(f"Duplicate {name!r} property in {item[0]}.")
    return matches[0] if matches else None


def property_record(item, name: str):
    record = property_record_or_none(item, name)
    if record is None:
        raise RuntimeError(f"Missing {name!r} property in {item[0]}.")
    return record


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


def model_name(model) -> str:
    raw_name = str(model[1][1])
    suffix = "::Model"
    if not raw_name.endswith(suffix):
        raise RuntimeError(f"Unexpected Synty Model name: {raw_name!r}")
    return raw_name[: -len(suffix)]


def fbx_is_binary(path: Path) -> bool:
    if not path.is_file() or path.suffix.lower() != ".fbx":
        return False
    with path.open("rb") as stream:
        return stream.read(len(FBX_BINARY_MAGIC)) == FBX_BINARY_MAGIC


def find_sources(source_root: Path, excluded_output: Path) -> list[Path]:
    if not source_root.is_dir():
        raise RuntimeError(f"Source directory was not found: {source_root}")
    logical_sources = sorted(
        (
            path
            for path in source_root.rglob("*")
            if path.is_file()
            and path.suffix.lower() == ".fbx"
            and path.resolve() != excluded_output
        ),
        key=lambda path: str(path.relative_to(source_root)).casefold(),
    )
    sources = logical_sources
    if not sources:
        raise RuntimeError(f"No FBX files found below: {source_root}")

    stems: dict[str, Path] = {}
    for source in sources:
        key = source.stem.casefold()
        if key in stems:
            raise RuntimeError(
                "Take names must be unique by filename stem: "
                f"{stems[key]} and {source}"
            )
        stems[key] = source
        if not fbx_is_binary(source):
            raise RuntimeError(f"Source is not a binary FBX: {source}")
    return sources


def choose_template(sources: list[Path], requested: Path | None) -> Path:
    if requested is not None:
        if not fbx_is_binary(requested):
            raise RuntimeError(f"Template is not an existing binary FBX: {requested}")
        return requested

    marker = b"Prop_L"
    for source in sources:
        if marker in source.read_bytes():
            return source
    raise RuntimeError(
        "No 52-bone source containing Prop_L/Prop_R was found. "
        "Pass --template-fbx through the shell wrapper."
    )


class DocumentLoader:
    def __init__(self, temporary_root: Path) -> None:
        self.temporary_root = temporary_root
        self.index = 0

    def load(self, source: Path):
        self.index += 1
        staged_fbx = self.temporary_root / f"source-{self.index:04d}.fbx"
        staged_json = staged_fbx.with_suffix(".json")
        shutil.copy2(source, staged_fbx)
        try:
            # Blender's converter is normally a one-file CLI and guards its
            # version-dependent parser globals against a second call. This
            # workflow intentionally decodes many files in one Blender process.
            fbx2json._BLOCK_SENTINEL_LENGTH = ...
            fbx2json._BLOCK_SENTINEL_DATA = ...
            fbx2json.fbx2json(str(staged_fbx))
            return json.loads(staged_json.read_text(encoding="ascii"))
        finally:
            if staged_json.exists():
                staged_json.unlink()
            if staged_fbx.exists():
                staged_fbx.unlink()


def bone_models(document) -> dict[str, list]:
    objects = section(document, "Objects")
    models = [item for item in objects[3] if item[0] == "Model"]
    non_bones = [
        item
        for item in models
        if len(item[1]) < 3 or item[1][2] != "LimbNode"
    ]
    if non_bones:
        raise RuntimeError(
            "Synty animation FBX contains non-bone Models: "
            f"{[item[1][1:] for item in non_bones]}"
        )
    result = {model_name(item): item for item in models}
    if len(result) != len(models):
        raise RuntimeError("Synty animation FBX contains duplicate bone names.")
    return result


def bone_parents(document, models: dict[str, list]) -> dict[str, str]:
    connections = section(document, "Connections")[3]
    name_by_id = {object_id(model): name for name, model in models.items()}
    result: dict[str, str] = {}
    for name, model in models.items():
        parent_ids = [
            connection[1][2]
            for connection in connections
            if connection[0] == "C"
            and len(connection[1]) >= 3
            and connection[1][0] == "OO"
            and connection[1][1] == object_id(model)
            and connection[1][2] in name_by_id
        ]
        if len(parent_ids) > 1:
            raise RuntimeError(f"Bone has multiple bone parents: {name!r}")
        result[name] = name_by_id[parent_ids[0]] if parent_ids else ""
    return result


def property_signature(item, names: tuple[str, ...]) -> tuple:
    signature = []
    for name in names:
        record = property_record_or_none(item, name)
        values = None
        if record is not None:
            # Autodesk exporters produce insignificant 1e-14 differences in
            # identical PreRotation metadata across otherwise matching files.
            values = tuple(
                round(value, 9) if isinstance(value, float) else value
                for value in record[1][1:]
            )
        signature.append((name, values))
    return tuple(signature)


def global_signature(document) -> tuple:
    return property_signature(section(document, "GlobalSettings"), CRITICAL_GLOBAL_PROPERTIES)


def validate_skeleton(
    source: Path,
    document,
    canonical_models: dict[str, list],
    canonical_parents: dict[str, str],
    canonical_global_signature: tuple,
) -> dict[str, list]:
    models = bone_models(document)
    if len(models) not in ALLOWED_BONE_COUNTS:
        raise RuntimeError(
            f"{source}: found {len(models)} bones, expected one of {sorted(ALLOWED_BONE_COUNTS)}"
        )

    expected_names = set(canonical_models)
    actual_names = set(models)
    missing = expected_names - actual_names
    extra = actual_names - expected_names
    if len(models) == 50 and missing != set(OPTIONAL_PROP_PARENTS):
        raise RuntimeError(
            f"{source}: 50-bone source must omit only Prop_L/Prop_R; "
            f"missing={sorted(missing)} extra={sorted(extra)}"
        )
    if len(models) == 52 and (missing or extra):
        raise RuntimeError(
            f"{source}: 52-bone source differs from template; "
            f"missing={sorted(missing)} extra={sorted(extra)}"
        )
    if extra:
        raise RuntimeError(f"{source}: unexpected bones: {sorted(extra)}")

    parents = bone_parents(document, models)
    wrong_parents = {
        name: (parents[name], canonical_parents[name])
        for name in actual_names
        if parents[name] != canonical_parents[name]
    }
    if wrong_parents:
        raise RuntimeError(f"{source}: bone hierarchy differs: {wrong_parents}")

    wrong_orientation = [
        name
        for name, model in models.items()
        if property_signature(model, CRITICAL_MODEL_PROPERTIES)
        != property_signature(canonical_models[name], CRITICAL_MODEL_PROPERTIES)
    ]
    if wrong_orientation:
        raise RuntimeError(
            f"{source}: bone orientation metadata differs: {wrong_orientation}"
        )
    if global_signature(document) != canonical_global_signature:
        raise RuntimeError(f"{source}: FBX axes, unit, or time mode differs from template.")

    node_attribute_count = sum(
        item[0] == "NodeAttribute" for item in section(document, "Objects")[3]
    )
    if node_attribute_count != len(models):
        raise RuntimeError(
            f"{source}: found {node_attribute_count} NodeAttributes for {len(models)} bones."
        )
    return models


def animation_payload(source: Path, document, models: dict[str, list]) -> dict:
    objects = section(document, "Objects")[3]
    connections = section(document, "Connections")[3]
    object_by_id = {object_id(item): item for item in objects}
    animation_objects = [item for item in objects if item[0] in ANIMATION_TYPES]
    animation_ids = {object_id(item) for item in animation_objects}
    if len(animation_ids) != len(animation_objects):
        raise RuntimeError(f"{source}: malformed or duplicate Animation object IDs.")

    stacks = [item for item in animation_objects if item[0] == "AnimationStack"]
    layers = [item for item in animation_objects if item[0] == "AnimationLayer"]
    if len(stacks) != 1 or not layers:
        raise RuntimeError(
            f"{source}: expected one Stack and at least one Layer, "
            f"found {len(stacks)} and {len(layers)}."
        )
    curve_node_by_id = {
        object_id(item): item
        for item in animation_objects
        if item[0] == "AnimationCurveNode"
    }
    takes = [item for item in section(document, "Takes")[3] if item[0] == "Take"]
    if len(takes) != 1:
        raise RuntimeError(f"{source}: expected one Take, found {len(takes)}.")

    model_name_by_id = {object_id(model): name for name, model in models.items()}
    animation_connections = []
    repaired_dangling_weight_links: Counter = Counter()
    for connection in connections:
        if connection[0] != "C" or len(connection[1]) < 3:
            raise RuntimeError(f"{source}: malformed FBX connection: {connection!r}")
        source_id = connection[1][1]
        target_id = connection[1][2]
        if source_id not in animation_ids and target_id not in animation_ids:
            continue
        unsupported_endpoint_ids = [
            endpoint_id
            for endpoint_id in (source_id, target_id)
            if endpoint_id not in animation_ids
            and endpoint_id not in model_name_by_id
            and endpoint_id != 0
        ]
        if unsupported_endpoint_ids:
            # Synty Idles contains a known malformed export in which a Weight
            # node has one d|Weight connection whose AnimationCurve object is
            # absent from Objects. There is no curve payload to clone. Omit
            # only that dangling connection while preserving the Weight node,
            # its layer, and every real AnimationCurve verbatim.
            if (
                len(unsupported_endpoint_ids) == 1
                and unsupported_endpoint_ids[0] == source_id
                and source_id not in object_by_id
                and connection[1][0] == "OP"
                and len(connection[1]) == 4
                and connection[1][3] == "d|Weight"
                and target_id in curve_node_by_id
                and curve_node_by_id[target_id][1][1:]
                == ["Weight::AnimCurveNode", ""]
            ):
                repaired_dangling_weight_links[target_id] += 1
                continue
            endpoint_id = unsupported_endpoint_ids[0]
            endpoint_kind = (
                "missing object"
                if endpoint_id not in object_by_id
                else "unsupported static object"
            )
            raise RuntimeError(
                f"{source}: animation targets {endpoint_kind} ID {endpoint_id}."
            )
        animation_connections.append(connection)

    stack_id = object_id(stacks[0])
    layer_ids = {object_id(layer) for layer in layers}
    connected_layer_ids = {
        connection[1][1]
        for connection in animation_connections
        if connection[1][0] == "OO"
        and connection[1][1] in layer_ids
        and connection[1][2] == stack_id
    }
    if connected_layer_ids != layer_ids:
        raise RuntimeError(
            f"{source}: not every AnimationLayer is connected to the single Stack."
        )

    curve_nodes = set(curve_node_by_id)
    curve_ids = {
        object_id(item)
        for item in animation_objects
        if item[0] == "AnimationCurve"
    }
    bone_target_nodes = {
        connection[1][1]
        for connection in animation_connections
        if connection[1][0] == "OP"
        and connection[1][1] in curve_nodes
        and connection[1][2] in model_name_by_id
    }

    # Some Autodesk exports use an AnimationCurveNode named Weight to animate
    # the blend weight of an AnimationLayer. This is animation metadata, not an
    # Armature/object transform track, and must remain connected verbatim.
    layer_weight_nodes = set()
    for node_id, node in curve_node_by_id.items():
        if node[1][1:] != ["Weight::AnimCurveNode", ""]:
            continue
        related = [
            connection
            for connection in animation_connections
            if node_id in connection[1][1:3]
        ]
        layer_links = [
            connection
            for connection in related
            if connection[1][0] == "OO"
            and connection[1][1] == node_id
            and connection[1][2] in layer_ids
        ]
        weight_curve_links = [
            connection
            for connection in related
            if connection[1][0] == "OP"
            and connection[1][1] in curve_ids
            and connection[1][2] == node_id
            and len(connection[1]) == 4
            and connection[1][3] == "d|Weight"
        ]
        repaired_link_count = repaired_dangling_weight_links[node_id]
        has_valid_weight_curve = bool(weight_curve_links) and repaired_link_count == 0
        has_single_repaired_link = not weight_curve_links and repaired_link_count == 1
        if (
            len(layer_links) == 1
            and (has_valid_weight_curve or has_single_repaired_link)
            and len(related) == len(layer_links) + len(weight_curve_links)
        ):
            layer_weight_nodes.add(node_id)

    supported_curve_nodes = bone_target_nodes | layer_weight_nodes
    if supported_curve_nodes != curve_nodes:
        unsupported_nodes = sorted(curve_nodes - supported_curve_nodes)
        unsupported_details = {
            node_id: {
                "record": next(
                    item[1][1:]
                    for item in animation_objects
                    if object_id(item) == node_id
                ),
                "connections": [
                    connection[1]
                    for connection in animation_connections
                    if node_id in connection[1][1:3]
                ],
            }
            for node_id in unsupported_nodes
        }
        raise RuntimeError(
            f"{source}: unsupported AnimationCurveNodes: {unsupported_details}"
        )

    take = takes[0]
    local_time = child_record(take, "LocalTime")[1]
    reference_time = child_record(take, "ReferenceTime")[1]
    if len(local_time) != 2 or len(reference_time) != 2:
        raise RuntimeError(f"{source}: malformed Take time range.")
    return {
        "objects": animation_objects,
        "connections": animation_connections,
        "take": take,
        "model_name_by_id": model_name_by_id,
        "layer_weight_node_count": len(layer_weight_nodes),
        "repaired_dangling_weight_link_count": sum(
            repaired_dangling_weight_links.values()
        ),
        "time_start": min(int(local_time[0]), int(reference_time[0])),
        "time_stop": max(int(local_time[1]), int(reference_time[1])),
    }


def normalized_curve_hash(item) -> str:
    clone = copy.deepcopy(item)
    clone[1][0] = 0
    return json.dumps(clone, ensure_ascii=True, separators=(",", ":"))


def append_animation(
    take_name: str,
    payload: dict,
    canonical_models: dict[str, list],
    next_id: int,
) -> tuple[list, list, list, int, Counter, Counter]:
    id_map: dict[int, int] = {}
    clones = []
    clone_by_id = {}
    for item in payload["objects"]:
        clone = copy.deepcopy(item)
        old_id = object_id(item)
        clone[1][0] = next_id
        id_map[old_id] = next_id
        clone_by_id[next_id] = clone
        clones.append(clone)
        next_id += 1

    stack_clones = [item for item in clones if item[0] == "AnimationStack"]
    stack_clones[0][1][1] = f"{take_name}::AnimStack"

    canonical_id_by_name = {
        name: object_id(model) for name, model in canonical_models.items()
    }
    mapped_connections = []
    for connection in payload["connections"]:
        clone = copy.deepcopy(connection)
        for endpoint_index in (1, 2):
            old_id = clone[1][endpoint_index]
            if old_id in id_map:
                clone[1][endpoint_index] = id_map[old_id]
            elif old_id in payload["model_name_by_id"]:
                bone_name = payload["model_name_by_id"][old_id]
                clone[1][endpoint_index] = canonical_id_by_name[bone_name]
            elif old_id != 0:
                raise RuntimeError(
                    f"Take {take_name!r} contains an unmappable object ID: {old_id}"
                )
        mapped_connections.append(clone)

    take = copy.deepcopy(payload["take"])
    take[1][0] = take_name
    child_record(take, "FileName")[1][0] = take_name + ".tak"

    source_curve_hashes = Counter(
        normalized_curve_hash(item)
        for item in payload["objects"]
        if item[0] == "AnimationCurve"
    )
    cloned_curve_hashes = Counter(
        normalized_curve_hash(item)
        for item in clones
        if item[0] == "AnimationCurve"
    )
    return (
        clones,
        mapped_connections,
        take,
        next_id,
        source_curve_hashes,
        cloned_curve_hashes,
    )


def validate_canonical(document, template_path: Path) -> tuple[dict, dict, tuple]:
    models = bone_models(document)
    if len(models) != EXPECTED_BONE_COUNT:
        raise RuntimeError(
            f"Template must contain {EXPECTED_BONE_COUNT} bones: "
            f"{template_path} has {len(models)}"
        )
    for prop_name, expected_parent in OPTIONAL_PROP_PARENTS.items():
        if prop_name not in models:
            raise RuntimeError(f"Template is missing {prop_name}: {template_path}")
    parents = bone_parents(document, models)
    for prop_name, expected_parent in OPTIONAL_PROP_PARENTS.items():
        if parents[prop_name] != expected_parent:
            raise RuntimeError(
                f"Template {prop_name} parent is {parents[prop_name]!r}, "
                f"expected {expected_parent!r}."
            )
    return models, parents, global_signature(document)


def encode_output(document, temporary_root: Path, destination: Path) -> None:
    encoded_json = temporary_root / "encoded.json"
    with encoded_json.open("w", encoding="ascii") as stream:
        json.dump(document, stream, ensure_ascii=True, separators=(",", ":"))
    json2fbx.json2fbx(str(encoded_json))
    staged_output = encoded_json.with_suffix(".fbx")
    if not fbx_is_binary(staged_output):
        raise RuntimeError("FBX encoder did not create a valid binary FBX.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staged_output, destination)


def main() -> None:
    source_root = env_path("SOURCE_DIR", required=True)
    destination = env_path("FBX_OUTPUT", required=True)
    excluded_output = env_path("EXCLUDED_FBX", required=False) or destination
    template_request = env_path("TEMPLATE_FBX", required=False)
    expected_takes = parse_positive_integer("EXPECTED_TAKES")
    dry_run = os.environ.get("DRY_RUN", "0") == "1"
    overwrite = os.environ.get("OVERWRITE", "0") == "1"
    assert source_root is not None and destination is not None

    if destination.suffix.lower() != ".fbx":
        raise RuntimeError(f"FBX_OUTPUT must end in .fbx: {destination}")
    if destination.exists() and not overwrite and not dry_run:
        raise RuntimeError(
            f"Output already exists: {destination}. Pass --overwrite through the wrapper."
        )

    sources = find_sources(source_root, excluded_output)
    if expected_takes is not None and len(sources) != expected_takes:
        raise RuntimeError(
            f"Found {len(sources)} source FBXs, expected {expected_takes}: {source_root}"
        )
    template_path = choose_template(sources, template_request)

    print(f"SOURCE_DIR {source_root}")
    print(f"TEMPLATE_FBX {template_path}")
    print(f"FBX_OUTPUT {destination}")
    print(f"SOURCE_COUNT {len(sources)}")

    with tempfile.TemporaryDirectory(prefix="synty-multitake-") as temporary:
        temporary_root = Path(temporary)
        loader = DocumentLoader(temporary_root)
        template_document = loader.load(template_path)
        canonical_models, canonical_parents, canonical_globals = validate_canonical(
            template_document,
            template_path,
        )

        definitions = section(template_document, "Definitions")
        objects_section = section(template_document, "Objects")
        connections_section = section(template_document, "Connections")
        takes_section = section(template_document, "Takes")
        global_settings = section(template_document, "GlobalSettings")
        template_objects = list(objects_section[3])
        template_animation_ids = {
            object_id(item) for item in template_objects if item[0] in ANIMATION_TYPES
        }
        static_objects = [
            item for item in template_objects if object_id(item) not in template_animation_ids
        ]
        static_connections = [
            connection
            for connection in connections_section[3]
            if connection[1][1] not in template_animation_ids
            and connection[1][2] not in template_animation_ids
        ]
        all_static_ids = {object_id(item) for item in static_objects}
        if len(all_static_ids) != len(static_objects):
            raise RuntimeError("Template contains malformed or duplicate static object IDs.")

        current_take = only(
            (item for item in takes_section[3] if item[0] == "Current"),
            "FBX Current Take record",
        )
        new_current_take = copy.deepcopy(current_take)
        new_current_take[1][0] = sources[0].stem
        new_objects = list(static_objects)
        new_connections = list(static_connections)
        new_takes = [new_current_take]
        next_id = max(all_static_ids) + 1
        source_curve_hashes: Counter = Counter()
        cloned_curve_hashes: Counter = Counter()
        minimum_time = None
        maximum_time = None
        bone_counts = Counter()
        layer_weight_node_count = 0
        repaired_dangling_weight_link_count = 0

        for index, source in enumerate(sources, 1):
            print(f"MERGE_SOURCE {index}/{len(sources)} {source}")
            document = loader.load(source)
            models = validate_skeleton(
                source,
                document,
                canonical_models,
                canonical_parents,
                canonical_globals,
            )
            bone_counts[len(models)] += 1
            payload = animation_payload(source, document, models)
            layer_weight_node_count += payload["layer_weight_node_count"]
            repaired_dangling_weight_link_count += payload[
                "repaired_dangling_weight_link_count"
            ]
            (
                clones,
                mapped_connections,
                take,
                next_id,
                source_hashes,
                clone_hashes,
            ) = append_animation(source.stem, payload, canonical_models, next_id)
            new_objects.extend(clones)
            new_connections.extend(mapped_connections)
            new_takes.append(take)
            source_curve_hashes.update(source_hashes)
            cloned_curve_hashes.update(clone_hashes)
            minimum_time = (
                payload["time_start"]
                if minimum_time is None
                else min(minimum_time, payload["time_start"])
            )
            maximum_time = (
                payload["time_stop"]
                if maximum_time is None
                else max(maximum_time, payload["time_stop"])
            )

        if source_curve_hashes != cloned_curve_hashes:
            raise RuntimeError("AnimationCurve payload changed while cloning source Takes.")
        final_ids = [object_id(item) for item in new_objects]
        if len(final_ids) != len(set(final_ids)):
            raise RuntimeError("Generated FBX object IDs are not unique.")

        objects_section[3][:] = new_objects
        connections_section[3][:] = new_connections
        takes_section[3][:] = new_takes
        for animation_type in ANIMATION_TYPES:
            definition_count_record(definitions, animation_type)[1][0] = sum(
                item[0] == animation_type for item in new_objects
            )
        child_record(definitions, "Count")[1][0] = len(new_objects) + 1
        if minimum_time is not None:
            start_record = property_record_or_none(global_settings, "TimeSpanStart")
            if start_record is not None:
                start_record[1][-1] = minimum_time
        if maximum_time is not None:
            stop_record = property_record_or_none(global_settings, "TimeSpanStop")
            if stop_record is not None:
                stop_record[1][-1] = maximum_time

        print(
            "VALIDATED "
            f"takes={len(sources)} bones=52 "
            f"sources_50={bone_counts[50]} sources_52={bone_counts[52]} "
            f"curves={sum(source_curve_hashes.values())} "
            f"layer_weight_nodes={layer_weight_node_count} "
            f"repaired_dangling_weight_links={repaired_dangling_weight_link_count} "
            "object_tracks=0"
        )
        if dry_run:
            print("DRY_RUN no files written")
            return
        encode_output(template_document, temporary_root, destination)

    print(
        f"SUCCESS takes={len(sources)} bones=52 "
        f"sources_50={bone_counts[50]} sources_52={bone_counts[52]} "
        f"repaired_dangling_weight_links={repaired_dangling_weight_link_count}"
    )
    print(f"FBX_OUTPUT {destination}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(f"ERROR: {error}") from error
