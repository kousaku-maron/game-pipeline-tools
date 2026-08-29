"""Batch-import loose player-retargeted HKX files as Blender Actions.

Required environment variable:
    HKX_DIR: Directory recursively containing the HKX files to import.

Optional environment variables:
    ACTION_PREFIX: Prefix for created Actions. Defaults to HKX_DIR slug.
    MODEL_NAME: Soulstruct model label. Defaults to ACTION_PREFIX.
    SKELETON_ANIBND: Player skeleton binder. Auto-detected for Blubber's pack.
    ARMATURE_NAME: Armature object name when it cannot be auto-selected.
"""

from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re
import time
import traceback

import bpy

from soulstruct.eldenring.containers import DivBinder
from soulstruct.havok.fromsoft.eldenring import AnimationHKX, SkeletonHKX
from soulstruct.blender.animation.types import SoulstructAnimation


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def find_armature() -> bpy.types.Object:
    requested_name = os.environ.get("ARMATURE_NAME", "")
    if requested_name:
        armature = bpy.data.objects.get(requested_name)
        if armature is None or armature.type != "ARMATURE":
            raise RuntimeError(f"ARMATURE_NAME={requested_name!r} is not an Armature object.")
        return armature

    active = bpy.context.view_layer.objects.active
    if active is not None:
        if active.type == "ARMATURE":
            return active
        if active.type == "MESH" and active.parent and active.parent.type == "ARMATURE":
            return active.parent

    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if len(armatures) == 1:
        return armatures[0]

    preferred = bpy.data.objects.get("ER_Base_Male Armature")
    if preferred is not None and preferred.type == "ARMATURE":
        return preferred

    names = ", ".join(obj.name for obj in armatures) or "none"
    raise RuntimeError(f"Select one Armature or set ARMATURE_NAME. Found: {names}")


def detect_skeleton_anibnd(hkx_dir: Path) -> Path:
    configured = os.environ.get("SKELETON_ANIBND", "")
    if configured:
        return Path(configured).expanduser().resolve()

    for parent in (hkx_dir, *hkx_dir.parents):
        if parent.name.startswith("All Characters-"):
            candidate = parent.parent / "BlubberRepoVisual_07_24_2024" / "c0000.anibnd.dcx"
            if candidate.is_file():
                return candidate
            break
    raise RuntimeError("Could not auto-detect c0000.anibnd.dcx; set SKELETON_ANIBND.")


class BatchLogger:
    def __init__(self, label: str):
        self.label = label
        self.warning_counts: Counter[str] = Counter()

    def info(self, message: str) -> None:
        print(f"[{self.label}] {message}")

    def debug(self, message: str) -> None:
        print(f"[{self.label}:debug] {message}")

    def warning(self, message: str) -> None:
        if " is missing from FLVER Armature" in message and "'" in message:
            bone_name = message.split("'", 2)[1]
            self.warning_counts[bone_name] += 1
        else:
            print(f"[{self.label}:warning] {message}")


def load_player_skeleton(path: Path) -> SkeletonHKX:
    binder = DivBinder.from_path(path)
    skeleton_entry = next(
        (entry for entry in binder.entries if entry.name.lower().endswith("skeleton.hkx")),
        None,
    )
    if skeleton_entry is None:
        raise RuntimeError(f"Skeleton.hkx was not found in {path}")
    return SkeletonHKX.from_bytes(skeleton_entry.get_uncompressed_data())


def write_report(
    report_name: str,
    source_dir: Path,
    created: list[str],
    skipped: list[str],
    failed: list[tuple[str, str]],
    logger: BatchLogger,
) -> None:
    report = bpy.data.texts.get(report_name) or bpy.data.texts.new(report_name)
    report.clear()
    report.write(f"HKX batch import report: {source_dir.name}\n")
    report.write("=" * 72 + "\n\n")
    report.write(f"Source: {source_dir}\n")
    report.write(f"Created: {len(created)}\nSkipped: {len(skipped)}\nFailed: {len(failed)}\n\n")
    if created:
        report.write("Created Actions\n---------------\n" + "\n".join(created) + "\n\n")
    if skipped:
        report.write("Skipped Existing Actions\n------------------------\n" + "\n".join(skipped) + "\n\n")
    if failed:
        report.write("Failed HKX Files\n----------------\n")
        for name, error in failed:
            report.write(f"{name}: {error}\n")
        report.write("\n")
    if logger.warning_counts:
        report.write("Missing FLVER Bones\n-------------------\n")
        for bone_name, count in sorted(logger.warning_counts.items()):
            report.write(f"{bone_name}: {count} animations\n")


if not bpy.data.filepath:
    raise RuntimeError("Save a duplicate of base.blend before importing HKX files.")
if Path(bpy.data.filepath).name.lower() == "base.blend":
    raise RuntimeError("Refusing to modify base.blend directly. Duplicate and rename it first.")

configured_hkx_dir = os.environ.get("HKX_DIR", "")
if not configured_hkx_dir:
    raise RuntimeError("Set HKX_DIR to the character directory containing loose HKX files.")
hkx_dir = Path(configured_hkx_dir).expanduser().resolve()
if not hkx_dir.is_dir():
    raise RuntimeError(f"HKX_DIR does not exist: {hkx_dir}")

action_prefix = os.environ.get("ACTION_PREFIX", slugify(hkx_dir.name))
model_name = os.environ.get("MODEL_NAME", action_prefix)
skeleton_anibnd = detect_skeleton_anibnd(hkx_dir)
armature = find_armature()

if bpy.context.mode != "OBJECT" and bpy.ops.object.mode_set.poll():
    bpy.ops.object.mode_set(mode="OBJECT")

scene = bpy.context.scene
scene.animation_import_settings.to_60_fps = False
scene.render.fps = 30
scene.render.fps_base = 1.0

skeleton_hkx = load_player_skeleton(skeleton_anibnd)
hkx_paths = sorted(hkx_dir.rglob("*.hkx"))
if not hkx_paths:
    raise RuntimeError(f"No HKX files found under {hkx_dir}")

logger = BatchLogger(f"{action_prefix} Import")
created: list[str] = []
skipped: list[str] = []
failed: list[tuple[str, str]] = []
started = time.perf_counter()
print(f"[{action_prefix} Import] Starting {len(hkx_paths)} HKX files on {armature.name!r}.")

for index, hkx_path in enumerate(hkx_paths, 1):
    relative_parent = hkx_path.parent.relative_to(hkx_dir)
    variant = slugify(str(relative_parent)) if str(relative_parent) != "." else ""
    action_name = f"{action_prefix}|{hkx_path.stem}"
    if variant and not hkx_path.stem.startswith(f"{variant}_"):
        action_name = f"{action_prefix}|{variant}|{hkx_path.stem}"
    print(f"[{action_prefix} Import] [{index}/{len(hkx_paths)}] {hkx_path.relative_to(hkx_dir)}")

    if bpy.data.actions.get(action_name):
        skipped.append(action_name)
        continue

    try:
        animation_hkx = AnimationHKX.from_path(hkx_path)
        blender_animation = SoulstructAnimation.new_from_hkx_animation(
            logger,
            bpy.context,
            animation_hkx=animation_hkx,
            skeleton_hkx=skeleton_hkx,
            name=hkx_path.stem,
            armature_obj=armature,
            model_name=model_name,
        )
        blender_animation.action.name = action_name
        blender_animation.action.use_fake_user = True
        created.append(action_name)
    except Exception as ex:
        traceback.print_exc()
        failed.append((str(hkx_path.relative_to(hkx_dir)), str(ex)))

report_name = f"{action_prefix}_Import_Report"
write_report(report_name, hkx_dir, created, skipped, failed, logger)

if created:
    preview_action = bpy.data.actions.get(created[0])
    armature.animation_data_create()
    armature.animation_data.action = preview_action
    scene.frame_start = int(preview_action.frame_range[0])
    scene.frame_end = int(preview_action.frame_range[1])
    scene.frame_set(scene.frame_start)

if failed:
    raise RuntimeError(
        f"Imported {len(created)} of {len(hkx_paths)} HKX files; {len(failed)} failed. "
        f"See Blender text {report_name!r}. File was not saved."
    )

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, check_existing=False)
success_marker = os.environ.get("SUCCESS_MARKER", "")
if success_marker:
    Path(success_marker).expanduser().resolve().write_text("ok\n")
elapsed = time.perf_counter() - started
print(
    f"[{action_prefix} Import] SUCCESS in {elapsed:.1f}s: "
    f"created={len(created)}, skipped={len(skipped)}, failed=0, saved={bpy.data.filepath}"
)
