"""Export the active Cascadeur scene as an animation-only FBX.

Executed inside Cascadeur by ``export_animation_fbx.py``. The scene is never
modified or saved. A staged JSON report is used only to return the verified
result to the host process and is deleted after a successful commit.
"""

import json
import os
import traceback

import csc


def write_report(path, value):
    temporary = path + "." + str(value.get("run_id")) + ".tmp"
    with open(temporary, "x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


args = globals().get("GAME_PIPELINE_EXPORT_ARGS", {})
run_id = args.get("run_id")
report_path = args.get("report")
output_path = args.get("output")
expected_scene = args.get("scene")
animation_size_before = None
animation_size_after = None

try:
    if not run_id or not report_path:
        raise RuntimeError("run_id and staged report path are required")
    if not output_path or not os.path.isabs(output_path):
        raise RuntimeError("An absolute staged FBX output is required")
    if not expected_scene or not os.path.isabs(expected_scene):
        raise RuntimeError("An absolute .casc source path is required")
    if os.path.splitext(output_path)[1].lower() != ".fbx":
        raise ValueError("Output must use the .fbx extension")
    if os.path.exists(output_path):
        raise FileExistsError("Staged output already exists: {!r}".format(output_path))

    app = csc.app.get_application()
    view_scene = app.get_scene_manager().current_scene()
    scene_path = view_scene.get_path_name()
    if os.path.realpath(scene_path) != os.path.realpath(expected_scene):
        raise RuntimeError(
            "Unexpected active scene: {!r}; expected {!r}".format(
                scene_path, expected_scene
            )
        )

    scene = view_scene.domain_scene()
    animation_size_before = scene.data_viewer().get_animation_size()
    if (
        isinstance(animation_size_before, bool)
        or not isinstance(animation_size_before, int)
        or animation_size_before <= 0
    ):
        raise RuntimeError(
            "Cascadeur returned an invalid animation size: {!r}".format(
                animation_size_before
            )
        )

    settings = csc.fbx.FbxSettings()
    settings.mode = csc.fbx.FbxSettingsMode.Binary
    settings.up_axis = csc.fbx.FbxSettingsAxis.Y
    settings.apply_euler_filter = True
    settings.bake_animation = True

    tool = app.get_tools_manager().get_tool("FbxSceneLoader")
    if tool is None or not hasattr(tool, "get_fbx_loader"):
        raise RuntimeError("FbxSceneLoader.get_fbx_loader is unavailable")
    loader = tool.get_fbx_loader(view_scene)
    loader.set_settings(settings)
    if not hasattr(loader, "export_joints"):
        raise RuntimeError("Cascadeur animation export method is unavailable")
    loader.export_joints(output_path)
    if not os.path.isfile(output_path) or os.path.getsize(output_path) <= 0:
        raise RuntimeError(
            "Cascadeur returned without creating a non-empty FBX. "
            "Check the active license and Event Log."
        )

    animation_size_after = scene.data_viewer().get_animation_size()
    if animation_size_after != animation_size_before:
        raise RuntimeError(
            "Animation size changed during export: before={} after={}".format(
                animation_size_before, animation_size_after
            )
        )

    animation_boundary = None
    try:
        boundary = view_scene.animation_boundary()
        animation_boundary = {
            "first_visible_frame": int(boundary.first_visible_frame),
            "last_visible_frame": int(boundary.last_visible_frame),
        }
    except Exception:
        pass

    result = {
        "ok": True,
        "run_id": run_id,
        "cascadeur_version": args.get("cascadeur_version"),
        "scene_path": scene_path,
        "output": args.get("final_output"),
        "staged_output": output_path,
        "method": "export_joints",
        "settings": {
            "filter": "animation",
            "mode": "binary",
            "up_axis": "y",
            "apply_euler_filter": True,
            "bake_animation": True,
        },
        "animation_boundary": animation_boundary,
        "animation_size": animation_size_after,
        "scene_data_modified": False,
        "scene_saved": False,
        "output_size": os.path.getsize(output_path),
    }
except Exception:
    result = {
        "ok": False,
        "run_id": run_id,
        "cascadeur_version": args.get("cascadeur_version"),
        "error": traceback.format_exc(),
        "animation_size_before": animation_size_before,
        "animation_size_after": animation_size_after,
        "scene_saved": False,
    }

write_report(report_path, result)
