"""Render consistent orthographic turnaround views from the open Blender file.

Run with Blender, for example:

    blender -b model.blend --python render_model_turnaround.py -- \
      --output /absolute/path/to/turnaround --resolution 2048 \
      --front-axis=-Y --up-axis=+Z

The source .blend is never saved. By default the script renders every visible mesh
in its current pose. Use repeated --object or --collection options to restrict it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector


AXIS_VECTORS = {
    "+X": Vector((1.0, 0.0, 0.0)),
    "-X": Vector((-1.0, 0.0, 0.0)),
    "+Y": Vector((0.0, 1.0, 0.0)),
    "-Y": Vector((0.0, -1.0, 0.0)),
    "+Z": Vector((0.0, 0.0, 1.0)),
    "-Z": Vector((0.0, 0.0, -1.0)),
}


def axis_name(value: str) -> str:
    normalized = value.strip().upper()
    if normalized in {"X", "Y", "Z"}:
        normalized = f"+{normalized}"
    if normalized not in AXIS_VECTORS:
        choices = ", ".join(AXIS_VECTORS)
        raise argparse.ArgumentTypeError(f"axis must be one of: {choices}")
    return normalized


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render four consistent orthographic views of a Blender model."
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--resolution", type=int, default=2048)
    parser.add_argument("--padding", type=float, default=0.12)
    parser.add_argument(
        "--front-axis",
        type=axis_name,
        default="-Y",
        metavar="AXIS",
        help="Direction the model faces in world space (default: -Y).",
    )
    parser.add_argument(
        "--up-axis",
        type=axis_name,
        default="+Z",
        metavar="AXIS",
        help="Model up direction in world space (default: +Z).",
    )
    parser.add_argument(
        "--object",
        dest="object_names",
        action="append",
        default=[],
        metavar="NAME",
        help="Render only this mesh object; repeat to include multiple objects.",
    )
    parser.add_argument(
        "--collection",
        dest="collection_names",
        action="append",
        default=[],
        metavar="NAME",
        help="Render meshes in this collection and its children; repeat as needed.",
    )
    parser.add_argument(
        "--exclude-object",
        dest="excluded_object_names",
        action="append",
        default=[],
        metavar="NAME",
        help="Exclude a mesh object from rendering; repeat as needed.",
    )
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    return parser.parse_args(argv)


def view_directions(front: Vector, up: Vector) -> dict[str, Vector]:
    if abs(front.dot(up)) > 1e-6:
        raise ValueError("--front-axis and --up-axis must be perpendicular")
    left = up.cross(front).normalized()
    return {
        "front": front,
        "left": left,
        "back": -front,
        "right": -left,
    }


def rendered_meshes(
    scene: bpy.types.Scene,
    object_names: list[str],
    collection_names: list[str],
    excluded_object_names: list[str],
) -> list[bpy.types.Object]:
    requested: set[bpy.types.Object] = set()

    for name in object_names:
        obj = scene.objects.get(name)
        if obj is None:
            raise ValueError(f'Mesh object not found in scene: "{name}"')
        if obj.type != "MESH":
            raise ValueError(f'Object is not a mesh: "{name}" ({obj.type})')
        requested.add(obj)

    for name in collection_names:
        collection = bpy.data.collections.get(name)
        if collection is None:
            raise ValueError(f'Collection not found: "{name}"')
        requested.update(obj for obj in collection.all_objects if obj.type == "MESH")

    candidates = requested or {obj for obj in scene.objects if obj.type == "MESH"}
    excluded = set(excluded_object_names)
    meshes = [
        obj
        for obj in scene.objects
        if obj in candidates
        and obj.name not in excluded
        and not obj.hide_render
        and obj.visible_get()
    ]

    if not meshes:
        raise RuntimeError("No visible renderable mesh objects matched the selection")

    # Object/collection selection must affect both bounds and the actual render.
    # This is an in-memory change only because the source file is never saved.
    selected = set(meshes)
    for obj in scene.objects:
        if obj.type == "MESH" and obj not in selected:
            obj.hide_render = True
    return meshes


def evaluated_bounds(
    objects: list[bpy.types.Object],
) -> tuple[Vector, Vector]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points: list[Vector] = []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        points.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    if not points:
        raise RuntimeError("No visible renderable mesh objects were found")
    minimum = Vector(
        (
            min(point.x for point in points),
            min(point.y for point in points),
            min(point.z for point in points),
        )
    )
    maximum = Vector(
        (
            max(point.x for point in points),
            max(point.y for point in points),
            max(point.z for point in points),
        )
    )
    return minimum, maximum


def make_camera(
    scene: bpy.types.Scene,
    ortho_scale: float,
    distance: float,
    model_extent: float,
) -> bpy.types.Object:
    camera_data = bpy.data.cameras.new("_TurnaroundCamera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = ortho_scale
    camera_data.lens = 50.0
    near_distance = max(distance - model_extent, model_extent)
    camera_data.clip_start = max(near_distance * 1.0e-3, 1.0e-6)
    camera_data.clip_end = max(
        distance + model_extent * 2.0,
        camera_data.clip_start * 10.0,
    )
    camera = bpy.data.objects.new("_TurnaroundCamera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    return camera


def make_area_light(
    scene: bpy.types.Scene,
    name: str,
    energy: float,
    size: float,
) -> bpy.types.Object:
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    light = bpy.data.objects.new(name, data)
    scene.collection.objects.link(light)
    return light


def aim_light(object_: bpy.types.Object, target: Vector) -> None:
    object_.rotation_euler = (target - object_.location).to_track_quat("-Z", "Y").to_euler()


def orient_camera(
    camera: bpy.types.Object,
    view_direction: Vector,
    up_direction: Vector,
) -> None:
    camera_right = up_direction.cross(view_direction).normalized()
    rotation = Matrix((camera_right, up_direction, view_direction)).transposed()
    camera.rotation_mode = "QUATERNION"
    camera.rotation_quaternion = rotation.to_quaternion()


def position_rig(
    camera: bpy.types.Object,
    lights: tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object],
    target: Vector,
    view_direction: Vector,
    up_direction: Vector,
    distance: float,
    model_extent: float,
) -> None:
    camera.location = target + view_direction * distance
    orient_camera(camera, view_direction, up_direction)

    camera_right = camera.matrix_world.to_quaternion() @ Vector((1.0, 0.0, 0.0))
    camera_up = camera.matrix_world.to_quaternion() @ Vector((0.0, 1.0, 0.0))
    toward_camera = view_direction

    key, fill, rim = lights
    key.location = (
        target
        + toward_camera * model_extent * 1.7
        - camera_right * model_extent * 1.1
        + camera_up * model_extent * 1.4
    )
    fill.location = (
        target
        + toward_camera * model_extent * 1.4
        + camera_right * model_extent * 1.35
        + camera_up * model_extent * 0.7
    )
    rim.location = (
        target
        - toward_camera * model_extent * 1.15
        - camera_right * model_extent * 0.7
        + camera_up * model_extent * 1.25
    )
    for light in lights:
        aim_light(light, target)


def configure_render(scene: bpy.types.Scene, resolution: int) -> None:
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True

    world = scene.world or bpy.data.worlds.new("_TurnaroundWorld")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.72, 0.72, 0.72, 1.0)
    background.inputs["Strength"].default_value = 0.65

    view_settings = scene.view_settings
    if hasattr(view_settings, "look"):
        try:
            view_settings.look = "AgX - Medium High Contrast"
        except TypeError:
            pass


def make_contact_sheet(paths: list[Path], output: Path, resolution: int) -> None:
    loaded = [bpy.data.images.load(str(path), check_existing=False) for path in paths]
    try:
        sheet = bpy.data.images.new(
            "_TurnaroundContactSheet",
            width=resolution * 2,
            height=resolution * 2,
            alpha=True,
            float_buffer=False,
        )
        panels = []
        for image in loaded:
            pixels = np.empty(resolution * resolution * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
            panels.append(pixels.reshape((resolution, resolution, 4)))

        canvas = np.ones((resolution * 2, resolution * 2, 4), dtype=np.float32)
        # Blender pixel arrays run bottom-to-top. The resulting visual order is:
        # top: front, left; bottom: back, right.
        canvas[resolution:, :resolution] = panels[0]
        canvas[resolution:, resolution:] = panels[1]
        canvas[:resolution, :resolution] = panels[2]
        canvas[:resolution, resolution:] = panels[3]
        sheet.pixels.foreach_set(canvas.reshape(-1))
        sheet.filepath_raw = str(output)
        sheet.file_format = "PNG"
        sheet.save()
        bpy.data.images.remove(sheet)
    finally:
        for image in loaded:
            bpy.data.images.remove(image)


def main() -> None:
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    front = AXIS_VECTORS[args.front_axis]
    up = AXIS_VECTORS[args.up_axis]
    directions = view_directions(front, up)
    meshes = rendered_meshes(
        scene,
        args.object_names,
        args.collection_names,
        args.excluded_object_names,
    )
    minimum, maximum = evaluated_bounds(meshes)
    center = (minimum + maximum) * 0.5
    size = maximum - minimum

    # A square frame and one shared scale keep pixels-per-meter identical across
    # all four views, regardless of the selected front/up axes.
    model_extent = max(size.x, size.y, size.z)
    if model_extent <= 0.0:
        raise RuntimeError("Selected mesh objects have zero-sized bounds")
    ortho_scale = model_extent * (1.0 + args.padding)
    distance = model_extent * 3.0

    configure_render(scene, args.resolution)
    camera = make_camera(scene, ortho_scale, distance, model_extent)
    # Keep illumination visually stable for models authored at different scales.
    light_energy_scale = model_extent * model_extent
    light_size = model_extent * 2.25
    lights = (
        make_area_light(
            scene, "_TurnaroundKey", 168.0 * light_energy_scale, light_size
        ),
        make_area_light(
            scene, "_TurnaroundFill", 84.0 * light_energy_scale, light_size
        ),
        make_area_light(
            scene,
            "_TurnaroundRim",
            123.0 * light_energy_scale,
            light_size * 0.75,
        ),
    )

    paths: list[Path] = []
    for name, view_direction in directions.items():
        position_rig(
            camera,
            lights,
            center,
            view_direction,
            up,
            distance,
            model_extent,
        )
        output = args.output / f"{name}.png"
        scene.render.filepath = str(output)
        bpy.ops.render.render(write_still=True)
        paths.append(output)

    make_contact_sheet(
        paths,
        args.output / "model_4view_2x2.png",
        args.resolution,
    )

    print("TURNAROUND_OUTPUT", args.output)
    print("TURNAROUND_FRONT_AXIS", args.front_axis)
    print("TURNAROUND_UP_AXIS", args.up_axis)
    print("TURNAROUND_MESHES", ", ".join(obj.name for obj in meshes))
    print("TURNAROUND_BOUNDS_MIN", tuple(round(value, 6) for value in minimum))
    print("TURNAROUND_BOUNDS_MAX", tuple(round(value, 6) for value in maximum))
    print("TURNAROUND_ORTHO_SCALE", round(ortho_scale, 6))


if __name__ == "__main__":
    main()
