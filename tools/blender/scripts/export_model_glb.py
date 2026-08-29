"""Export the current Blender scene as a game-ready GLB.

Target:
    Godot / real-time game engines

Required environment variable:
    GLB_OUTPUT

Optional environment variables:
    OVERWRITE
    SUCCESS_MARKER
"""

import os
from pathlib import Path

import bpy


def get_output_path() -> Path:
    value = os.environ.get("GLB_OUTPUT", "")
    if not value:
        raise RuntimeError("Set GLB_OUTPUT.")
    output_path = Path(value).expanduser().resolve()
    if output_path.suffix.lower() != ".glb":
        raise RuntimeError(f"GLB_OUTPUT must end in .glb: {output_path}")
    return output_path


def export_glb(output_path: Path) -> None:
    result = bpy.ops.export_scene.gltf(
        filepath=str(output_path),

        # --------------------------------------------------
        # Format
        # --------------------------------------------------
        export_format="GLB",

        # --------------------------------------------------
        # Geometry
        # --------------------------------------------------
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,

        # Do not apply destructive transformations/modifiers
        # as part of the export.
        export_apply=False,

        # --------------------------------------------------
        # Materials
        # --------------------------------------------------
        export_materials="EXPORT",

        # --------------------------------------------------
        # Scene objects
        # --------------------------------------------------
        use_selection=False,
        export_cameras=False,
        export_lights=False,

        # --------------------------------------------------
        # Armature / Skinning
        # --------------------------------------------------
        export_skins=True,

        # Export only bones that deform the mesh
        # (plus bones required to preserve hierarchy).
        export_def_bones=True,

        # Keep the original hierarchy.
        export_hierarchy_flatten_bones=False,

        # Keep the Armature object.
        export_armature_object_remove=False,

        # Do not generate extra leaf/end bones.
        export_leaf_bone=False,

        # Use Blender's armature rest pose as the GLB rest pose.
        export_rest_position_armature=True,

        # Standard game-friendly maximum.
        export_influence_nb=4,
        export_all_influences=False,

        # --------------------------------------------------
        # Shape Keys / Morph Targets
        # --------------------------------------------------
        export_morph=True,
        export_morph_normal=True,
        export_morph_tangent=False,

        # --------------------------------------------------
        # Animation
        #
        # Character/model GLBs contain no animations.
        # Export animations separately when needed.
        # --------------------------------------------------
        export_animations=False,

        # --------------------------------------------------
        # Compression
        #
        # Keep source GLB uncompressed.
        # Let the game engine handle runtime compression.
        # --------------------------------------------------
        export_draco_mesh_compression_enable=False,

        # Don't store these settings back into the .blend.
        will_save_settings=False,
    )

    if result != {"FINISHED"}:
        raise RuntimeError(f"GLB export failed: {result}")


def main() -> None:
    if not bpy.data.filepath:
        raise RuntimeError("Open the source Blend before exporting.")

    output_path = get_output_path()
    if output_path.exists() and os.environ.get("OVERWRITE", "0") != "1":
        raise RuntimeError(
            f"Output already exists: {output_path}. Set OVERWRITE=1 to replace it."
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Game Model GLB Export")
    print(f"Output: {output_path}")

    export_glb(output_path)

    print("Export completed.")
    print("=" * 60)

    success_marker = os.environ.get("SUCCESS_MARKER", "")
    if success_marker:
        marker = Path(success_marker).expanduser().resolve()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("ok\n", encoding="utf-8")


if __name__ == "__main__":
    main()
