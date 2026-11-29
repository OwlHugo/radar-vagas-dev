"""Write the analysis files the page and the open data read (``radar analyze``)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from radar.analysis.trends import build_trends


def publish(data_dir: Path, today: date) -> list[Path]:
    """Every derived file, from ``data/history`` and ``data/jobs-latest.json``."""
    from radar.collect import write_json

    written: list[Path] = []
    trends = data_dir / "trends.json"
    write_json(trends, build_trends(data_dir / "history"))
    written.append(trends)
    return written
