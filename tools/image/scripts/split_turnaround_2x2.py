from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError


VIEW_NAMES = ("front", "left", "back", "right")


def positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Split a square 2x2 turnaround into multi-view front, left, "
            "back, and right PNG files."
        )
    )
    parser.add_argument("--input", required=True, type=Path, help="2x2 source image")
    parser.add_argument(
        "--output-dir", required=True, type=Path, help="directory for four PNG files"
    )
    parser.add_argument(
        "--min-view-size",
        type=positive_integer,
        default=256,
        help="minimum width and height for each split view; default: 256",
    )
    parser.add_argument(
        "--overwrite", action="store_true", help="replace only the four generated PNG files"
    )
    return parser.parse_args()


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 1


def main() -> int:
    args = parse_args()
    input_path = args.input.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()

    if not input_path.is_file():
        return fail(f"input image does not exist: {input_path}")
    if output_dir == Path(output_dir.anchor):
        return fail("output directory must not be the filesystem root")
    if output_dir.exists() and not output_dir.is_dir():
        return fail(f"output path exists and is not a directory: {output_dir}")

    try:
        with Image.open(input_path) as source:
            source.load()
            width, height = source.size

            if width != height:
                return fail(f"input must be square, got {width}x{height}: {input_path}")
            if width % 2 or height % 2:
                return fail(
                    f"input dimensions must be even for exact quadrants, got {width}x{height}"
                )

            view_width = width // 2
            view_height = height // 2
            if view_width < args.min_view_size or view_height < args.min_view_size:
                return fail(
                    "split views are smaller than --min-view-size: "
                    f"{view_width}x{view_height} < {args.min_view_size}"
                )

            output_paths = {
                name: output_dir / f"{name}.png" for name in VIEW_NAMES
            }
            if not args.overwrite:
                existing = [path for path in output_paths.values() if path.exists()]
                if existing:
                    return fail(
                        f"output already exists: {existing[0]} (use --overwrite to replace it)"
                    )
            for path in output_paths.values():
                if path.exists() and path.is_dir():
                    return fail(f"generated output path is a directory: {path}")

            boxes = {
                "front": (0, 0, view_width, view_height),
                "left": (view_width, 0, width, view_height),
                "back": (0, view_height, view_width, height),
                "right": (view_width, view_height, width, height),
            }

            output_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(
                prefix=".split-turnaround-", dir=output_dir.parent
            ) as temporary_dir_name:
                temporary_dir = Path(temporary_dir_name)
                temporary_paths: dict[str, Path] = {}
                for name in VIEW_NAMES:
                    temporary_path = temporary_dir / f"{name}.png"
                    source.crop(boxes[name]).save(temporary_path, format="PNG")
                    temporary_paths[name] = temporary_path

                if not args.overwrite:
                    appeared = [path for path in output_paths.values() if path.exists()]
                    if appeared:
                        return fail(f"output appeared while splitting: {appeared[0]}")

                for name in VIEW_NAMES:
                    os.replace(temporary_paths[name], output_paths[name])

    except (OSError, UnidentifiedImageError) as error:
        return fail(f"could not read or split image: {error}")

    print(f"Created four {view_width}x{view_height} multi-view inputs in: {output_dir}")
    for name in VIEW_NAMES:
        print(f"  {name}: {output_dir / f'{name}.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
