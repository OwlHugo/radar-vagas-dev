"""Week-over-week trend per technology, from ``data/history/YYYY-WW.json`` files."""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict


class TechTrend(TypedDict):
    tech: str
    weeks: list[str]  # ISO weeks in ascending order, e.g. ["2026-47", "2026-48"]
    counts: list[int]  # job count for this tech in each week (0 when absent)
    change_pct: float | None  # last week vs previous week, None when previous is 0


def load_history(history_dir: Path) -> dict[str, dict[str, int]]:
    """Read every history file and return ``{week: {tech: count}}``.

    Weeks with a missing or broken file are skipped (and should be logged).
    """
    raise NotImplementedError


def weekly_trend_by_tech(history_dir: Path, top: int = 15) -> list[TechTrend]:
    """Trend of the ``top`` technologies of the most recent week.

    Sorted by the latest count (desc). ``change_pct`` = (last - previous) / previous * 100,
    rounded to one decimal.
    """
    raise NotImplementedError
