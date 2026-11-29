"""Command line: ``radar collect`` and ``radar build-site``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from radar.collect import collect, format_report
from radar.site import build_site


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="project root (default: .)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    p_collect = sub.add_parser("collect", help="run every enabled source and write data/")
    p_collect.add_argument(
        "--only", nargs="+", metavar="SOURCE", help="run only these sources (debugging)"
    )
    sub.add_parser("build-site", help="build site/ from data/")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.command == "collect":
        report = asyncio.run(collect(args.root, only=args.only))
        print(format_report(report))
        return 0 if any(r.ok and not r.skipped_reason for r in report.sources) else 1
    out = build_site(args.root)
    print(f"site written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
