"""Command line validator: python -m app.tools.validate_pack <pack dir> [...]"""
import argparse
import sys
from pathlib import Path

from app.engine.validator import validate_pack


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate unpacked Unwritten packs.")
    parser.add_argument("packs", nargs="+", type=Path, help="pack directories")
    parser.add_argument("--partial", action="store_true", help="missing files are warnings (work in progress)")
    parser.add_argument("--world", type=Path, help="world pack folder, to check a storyline's references")
    args = parser.parse_args(argv)

    failed = False
    for pack in args.packs:
        if not pack.is_dir():
            print(f"Not a directory: {pack}", file=sys.stderr)
            return 2
        report = validate_pack(pack, partial=args.partial, world=args.world)
        print(report.render())
        failed = failed or report.errors > 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
