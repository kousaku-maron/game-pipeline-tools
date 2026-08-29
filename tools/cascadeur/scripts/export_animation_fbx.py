#!/usr/bin/env python3
"""Run one deterministic, animation-only Cascadeur FBX export."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
import uuid


SCRIPT_DIR = Path(__file__).resolve().parent
IN_APP_SCRIPT = SCRIPT_DIR / "export_animation_fbx_in_cascadeur.py"
MAC_EXECUTABLE = Path("/Applications/Cascadeur.app/Contents/MacOS/cascadeur")
LINUX_EXECUTABLES = (
    Path("/opt/Cascadeur/cascadeur"),
    Path("/usr/local/bin/cascadeur"),
)
FBX_BINARY_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
FBX_BINARY_FOOTER_MAGIC = bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b")


class ExportFailure(RuntimeError):
    def __init__(self, message: str, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def windows_executables() -> list[Path]:
    candidates = []
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if root:
            candidates.append(Path(root) / "Cascadeur" / "cascadeur.exe")
    return candidates


def validate_executable(raw_path: str | Path, label: str) -> Path:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        raise ExportFailure(f"{label} must be absolute: {path}")
    path = path.resolve(strict=True)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ExportFailure(f"{label} is not executable: {path}")
    return path


def resolve_executable(explicit: str | None = None) -> Path:
    if explicit:
        return validate_executable(explicit, "--cascadeur")
    configured = os.environ.get("CASCADEUR_EXECUTABLE")
    if configured:
        return validate_executable(configured, "CASCADEUR_EXECUTABLE")

    candidates: list[Path] = []
    on_path = shutil.which("cascadeur")
    if on_path:
        candidates.append(Path(on_path))
    if sys.platform == "darwin":
        candidates.append(MAC_EXECUTABLE)
    elif sys.platform.startswith("linux"):
        candidates.extend(LINUX_EXECUTABLES)
    elif sys.platform == "win32":
        candidates.extend(windows_executables())
    for candidate in candidates:
        try:
            return validate_executable(candidate, "discovered Cascadeur executable")
        except (ExportFailure, FileNotFoundError):
            continue
    raise ExportFailure(
        "Cascadeur was not found. Pass --cascadeur or set CASCADEUR_EXECUTABLE."
    )


def verify_cascadeur_cli(executable: Path) -> str:
    try:
        completed = subprocess.run(
            [str(executable), "--help"],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired as error:
        raise ExportFailure("Timed out while identifying Cascadeur", 8) from error
    help_text = "\n".join(
        part.strip() for part in (completed.stdout, completed.stderr) if part.strip()
    )
    match = re.search(r"Program version:\s*(.+)", help_text)
    if completed.returncode != 0 or match is None or "--run-python-code" not in help_text:
        raise ExportFailure(
            f"Executable did not identify itself as a compatible Cascadeur CLI: {executable}"
        )
    return match.group(1).strip()


def file_identity(path: Path):
    if path.is_symlink():
        raise ExportFailure(f"Path must not be a symbolic link: {path}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ExportFailure(f"Path is not a regular file: {path}")
    stat = path.stat()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)


def staged_path(final_path: Path, run_id: str, label: str, suffix: str) -> Path:
    return final_path.parent / f".{final_path.stem}.{run_id}.{label}{suffix}"


def wait_for_stable_file(path: Path, deadline: float, stable_seconds: float = 0.75) -> bool:
    signature = None
    stable_since = None
    while time.monotonic() < deadline:
        if path.is_file() and path.stat().st_size > 0:
            current = (path.stat().st_size, path.stat().st_mtime_ns)
            if current == signature:
                if stable_since is not None and time.monotonic() - stable_since >= stable_seconds:
                    return True
            else:
                signature = current
                stable_since = time.monotonic()
        else:
            signature = None
            stable_since = None
        time.sleep(0.1)
    return False


def validate_binary_fbx(path: Path) -> int:
    size = path.stat().st_size
    if size < 200:
        raise ExportFailure(f"FBX is too small to contain its structure: {path}", 7)
    with path.open("rb") as handle:
        header = handle.read(64)
        if not header.startswith(FBX_BINARY_MAGIC):
            raise ExportFailure(f"Output is not a binary FBX: {path}", 7)
        version = struct.unpack("<I", header[23:27])[0]
        if version < 6000 or version > 10000:
            raise ExportFailure(f"FBX version is implausible: {version}", 7)
        handle.seek(27)
        if version >= 7500:
            node_header = handle.read(25)
            if len(node_header) != 25:
                raise ExportFailure("FBX top-level node is truncated", 7)
            end_offset, _, _, name_length = struct.unpack("<QQQB", node_header)
        else:
            node_header = handle.read(13)
            if len(node_header) != 13:
                raise ExportFailure("FBX top-level node is truncated", 7)
            end_offset, _, _, name_length = struct.unpack("<IIIB", node_header)
        if end_offset <= handle.tell() or end_offset > size or name_length <= 0:
            raise ExportFailure("FBX top-level node is malformed", 7)
        name = handle.read(name_length)
        if len(name) != name_length or not name.isascii():
            raise ExportFailure("FBX top-level node name is invalid", 7)
        handle.seek(-16, os.SEEK_END)
        if handle.read(16) != FBX_BINARY_FOOTER_MAGIC:
            raise ExportFailure("FBX footer magic is missing", 7)
    return version


def commit_staged(
    staged: Path,
    final: Path,
    initial_identity,
    overwrite: bool,
) -> None:
    if file_identity(final) != initial_identity:
        raise ExportFailure(
            f"Commit target changed while exporting; staged FBX was preserved: {staged}",
            9,
        )
    if initial_identity is None:
        try:
            os.link(staged, final, follow_symlinks=False)
        except FileExistsError as error:
            raise ExportFailure(
                f"Commit target appeared while exporting; staged FBX was preserved: {staged}",
                9,
            ) from error
        staged.unlink()
        return
    if not overwrite:
        raise ExportFailure(f"Target exists without --overwrite: {final}", 9)
    os.replace(staged, final)


def run_export(args: argparse.Namespace) -> dict:
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ExportFailure("--timeout must be a positive finite number")
    if not IN_APP_SCRIPT.is_file():
        raise ExportFailure(f"Cascadeur in-app script is missing: {IN_APP_SCRIPT}")

    scene_path = Path(args.source_casc).expanduser().resolve(strict=True)
    if not scene_path.is_file() or scene_path.suffix.lower() != ".casc":
        raise ExportFailure(f"--source-casc must be an existing .casc: {scene_path}")
    output_path = Path(args.output_fbx).expanduser()
    if output_path.suffix.lower() != ".fbx":
        raise ExportFailure(f"--output-fbx must end in .fbx: {output_path}")
    if not output_path.is_absolute():
        output_path = (Path.cwd() / output_path).resolve()
    else:
        output_path = output_path.resolve(strict=False)
    if output_path == scene_path:
        raise ExportFailure("Source and output paths must differ")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_initial = file_identity(output_path)
    if output_initial is not None and not args.overwrite:
        raise ExportFailure(f"Output already exists; pass --overwrite: {output_path}")

    executable = resolve_executable(args.cascadeur)
    cascadeur_version = verify_cascadeur_cli(executable)
    source_identity = file_identity(scene_path)
    run_id = uuid.uuid4().hex
    staged_output = staged_path(output_path, run_id, "export", ".fbx")
    staged_report = staged_path(output_path, run_id, "report", ".json")
    if staged_output.exists() or staged_report.exists():
        raise ExportFailure("Unique staging path unexpectedly exists")

    payload = {
        "run_id": run_id,
        "scene": str(scene_path),
        "output": str(staged_output),
        "final_output": str(output_path),
        "report": str(staged_report),
        "cascadeur_version": cascadeur_version,
    }
    bootstrap = """
GAME_PIPELINE_EXPORT_ARGS = {payload!r}
try:
    import csc as _gp_csc
    import os as _gp_os
    _gp_app = _gp_csc.app.get_application()
    _gp_manager = _gp_app.get_scene_manager()
    _gp_view = _gp_manager.current_scene()
    _gp_active = _gp_view.get_path_name()
    _gp_requested = GAME_PIPELINE_EXPORT_ARGS["scene"]
    if _gp_os.path.realpath(_gp_active) != _gp_os.path.realpath(_gp_requested):
        _gp_loaded = _gp_app.get_data_source_manager().load_scene(_gp_requested)
        if _gp_loaded is not True:
            raise RuntimeError("Cascadeur failed to load explicit scene: {{!r}}".format(_gp_requested))
        _gp_view = _gp_manager.current_scene()
        _gp_active = _gp_view.get_path_name()
    if _gp_os.path.realpath(_gp_active) != _gp_os.path.realpath(_gp_requested):
        raise RuntimeError(
            "Unexpected active scene after load: {{!r}}; requested {{!r}}".format(
                _gp_active, _gp_requested
            )
        )
    exec(
        compile(open({script!r}, encoding="utf-8").read(), {script!r}, "exec"),
        globals(),
        globals(),
    )
except BaseException:
    import json as _gp_json
    import os as _gp_os
    import traceback as _gp_traceback
    _gp_report = GAME_PIPELINE_EXPORT_ARGS.get("report")
    if _gp_report:
        _gp_result = {{
            "ok": False,
            "run_id": GAME_PIPELINE_EXPORT_ARGS.get("run_id"),
            "error": _gp_traceback.format_exc(),
            "scene_saved": False,
        }}
        _gp_temp = _gp_report + ".bootstrap.tmp"
        with open(_gp_temp, "x", encoding="utf-8") as _gp_handle:
            _gp_json.dump(_gp_result, _gp_handle, ensure_ascii=False, indent=2)
        _gp_os.replace(_gp_temp, _gp_report)
""".format(payload=payload, script=str(IN_APP_SCRIPT))

    command = [str(executable), "--run-python-code", bootstrap, str(scene_path)]
    deadline = time.monotonic() + args.timeout
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=max(0.1, deadline - time.monotonic()),
        )
    except subprocess.TimeoutExpired as error:
        raise ExportFailure(
            "Cascadeur delivery timed out; do not retry automatically. "
            f"Inspect staged paths for run_id={run_id}: {staged_output}, {staged_report}",
            8,
        ) from error
    if completed.stdout:
        print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr)
    if completed.returncode != 0:
        raise ExportFailure(
            f"Cascadeur returned {completed.returncode}; inspect run_id={run_id}",
            completed.returncode,
        )
    if not wait_for_stable_file(staged_report, deadline):
        raise ExportFailure(
            "Timed out waiting for Cascadeur export report; do not retry automatically. "
            f"run_id={run_id} report={staged_report}",
            8,
        )

    try:
        result = json.loads(staged_report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ExportFailure(
            f"Cascadeur produced an invalid staged report: {staged_report}", 7
        ) from error
    if not isinstance(result, dict) or result.get("run_id") != run_id:
        raise ExportFailure(f"Cascadeur report identity mismatch: {staged_report}", 7)
    if result.get("ok") is not True:
        raise ExportFailure(
            "Cascadeur export failed:\n{}\nStaged report: {}".format(
                result.get("error", result), staged_report
            ),
            4,
        )
    if not wait_for_stable_file(staged_output, deadline):
        raise ExportFailure(
            "Timed out waiting for stable FBX output; do not retry automatically. "
            f"run_id={run_id} output={staged_output}",
            8,
        )
    fbx_version = validate_binary_fbx(staged_output)
    if file_identity(scene_path) != source_identity:
        raise ExportFailure(
            f"Source .casc changed during export; staged FBX was preserved: {staged_output}",
            9,
        )

    commit_staged(staged_output, output_path, output_initial, args.overwrite)
    validate_binary_fbx(output_path)
    staged_report.unlink()
    result["fbx_version"] = fbx_version
    result["output"] = str(output_path)
    result.pop("staged_output", None)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-casc", required=True)
    parser.add_argument("--output-fbx", required=True)
    parser.add_argument("--cascadeur")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        result = run_export(args)
    except (ExportFailure, FileNotFoundError) as error:
        exit_code = error.exit_code if isinstance(error, ExportFailure) else 2
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return exit_code
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
