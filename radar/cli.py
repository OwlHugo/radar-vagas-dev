"""Command line: ``radar collect``, ``radar build-site`` and ``radar eval``."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from radar.ai import check_providers
from radar.collect import collect, format_report
from radar.evaluation import format_summary, run_eval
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
    p_eval = sub.add_parser(
        "eval", help="measure the classification against eval/gold.jsonl (rules and AI)"
    )
    p_eval.add_argument(
        "--raw", type=Path, help="raw postings (.jsonl/.jsonl.gz); default: the last collect"
    )
    p_eval.add_argument("--no-ai", action="store_true", help="measure the rules only")
    sub.add_parser("analyze", help="rewrite trends, currency, companies and open data from data/")
    p_report = sub.add_parser("report", help="monthly report: reports/YYYY-MM.md and .png")
    p_report.add_argument("--month", required=True, metavar="YYYY-MM")
    sub.add_parser("ai-check", help="one real call per configured AI provider")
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
    if args.command == "analyze":
        from datetime import UTC, datetime

        from radar.analysis.publish import publish

        for path in publish(args.root / "data", datetime.now(UTC).date()):
            print(f"wrote {path}")
        return 0
    if args.command == "report":
        from radar.analysis.monthly import write_month

        year, month = (int(x) for x in args.month.split("-"))
        for path in write_month(args.root, year, month):
            print(f"wrote {path}")
        return 0
    if args.command == "ai-check":
        lines = asyncio.run(check_providers())
        print("\n".join(lines))
        return 0
    if args.command == "eval":
        summary = run_eval(args.root, raw_path=args.raw, use_ai=not args.no_ai)
        print(format_summary(summary))
        print(f"report written to {args.root / 'eval' / 'report.md'}")
        return 0 if summary["found"] else 1
    out = build_site(args.root)
    print(f"site written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
