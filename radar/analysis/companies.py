"""Who hires the most: open jobs now and weeks in a row with an open job."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Any

from radar.models import Job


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
    jobs: list[Job], weeks: dict[str, dict[str, Any]], top: int = 25
) -> dict[str, Any]:
    open_now = Counter(j.company for j in jobs)
    origin: dict[str, str] = {}
    for j in jobs:
        if j.origin != "unknown":
            origin.setdefault(j.company, j.origin.value)
    runs = streaks(weeks)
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
    }
