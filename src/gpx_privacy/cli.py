"""Command-line interface for GPX track tools."""

import argparse
import json
import os
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from .track import MAX_INPUT_BYTES, GPXError, inspect_gpx, redact_gpx


def _write_new_file(path: Path, data: bytes) -> None:
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
        os.link(temp_path, path)
    finally:
        temp_path.unlink()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect", help="print track geometry statistics as JSON")
    inspect.add_argument("source", type=Path)
    redact = commands.add_parser("redact", help="write a geometry-only GPX file with protected endpoints")
    redact.add_argument("source", type=Path)
    redact.add_argument("output", type=Path)
    redact.add_argument("--radius-m", type=float, default=500, help="radius in meters (default: 500)")
    args = parser.parse_args(argv)

    try:
        with args.source.open("rb") as source:
            data = source.read(MAX_INPUT_BYTES + 1)
        if args.command == "inspect":
            print(json.dumps(asdict(inspect_gpx(data)), indent=2))
        else:
            _write_new_file(args.output, redact_gpx(data, args.radius_m))
    except FileExistsError:
        print(f"gpx-privacy: output already exists: {args.output}", file=sys.stderr)
        return 1
    except (GPXError, OSError) as error:
        print(f"gpx-privacy: {error}", file=sys.stderr)
        return 1
    return 0
