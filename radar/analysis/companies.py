"""Who hires the most: open jobs now and weeks in a row with an open job."""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from radar.models import Job

AGGREGATORS_FILE = Path(__file__).resolve().parents[2] / "config" / "aggregators.yaml"


def load_aggregators(path: Path | None = None) -> list[str]:
    if path is None:
        cfg = os.environ.get("RADAR_CONFIG_DIR")
        path = Path(cfg) / "aggregators.yaml" if cfg else AGGREGATORS_FILE
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [str(t).strip().lower() for t in data.get("aggregators") or [] if str(t).strip()]


def is_aggregator(company: str, terms: Iterable[str]) -> bool:
    """Job board / agency reposting other companies' jobs (``config/aggregators.yaml``)."""
    name = company.lower()
    return any(t in name for t in terms)


def week_start(week: str) -> date:
    """Monday of an ISO week "YYYY-WW"."""
    year, num = (int(x) for x in week.split("-"))
    return date.fromisocalendar(year, num, 1)


def streaks(weeks: dict[str, dict[str, Any]]) -> dict[str, int]:
    """Company -> consecutive ISO weeks, ending at the latest week, with at least one job.
    A week without a history file breaks the run (no collect, no evidence)."""
    names = sorted(weeks)
    if not names:
        return {}
    out: dict[str, int] = {}
    for company in weeks[names[-1]].get("by_company") or {}:
        run, expected = 0, week_start(names[-1])
        for w in reversed(names):
            if week_start(w) != expected or not (weeks[w].get("by_company") or {}).get(company):
                break
            run += 1
            expected -= timedelta(days=7)
        out[company] = run
    return out


def build_companies(
    jobs: list[Job],
    weeks: dict[str, dict[str, Any]],
    top: int = 25,
    aggregators: list[str] | None = None,
) -> dict[str, Any]:
    terms = load_aggregators() if aggregators is None else aggregators
    skipped = Counter(j.company for j in jobs if is_aggregator(j.company, terms))
    jobs = [j for j in jobs if not is_aggregator(j.company, terms)]
    open_now = Counter(j.company for j in jobs)
    origin: dict[str, str] = {}
    for j in jobs:
        if j.origin != "unknown":
            origin.setdefault(j.company, j.origin.value)
    runs = {c: w for c, w in streaks(weeks).items() if not is_aggregator(c, terms)}
    by_open = [
        {"company": c, "jobs": n, "origin": origin.get(c, "unknown"), "weeks": runs.get(c, 1)}
        for c, n in sorted(open_now.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:top]
    ]
    by_streak = [
        {"company": c, "weeks": w, "jobs_now": open_now.get(c, 0)}
        for c, w in sorted(runs.items(), key=lambda kv: (-kv[1], -open_now.get(kv[0], 0), kv[0]))[
            :top
        ]
    ]
    return {
        "week": max(weeks) if weeks else None,
        "weeks_known": len(weeks),
        "companies_with_jobs": len(open_now),
        "by_open": by_open,
        "by_streak": by_streak,
        "aggregators_excluded": dict(skipped.most_common()),
    }
