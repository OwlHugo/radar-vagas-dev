"""Week-over-week trend per technology, from ``data/history/YYYY-WW.json`` files."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, TypedDict

log = logging.getLogger(__name__)


class TechTrend(TypedDict):
    tech: str
    weeks: list[str]  # ISO weeks in ascending order, e.g. ["2026-47", "2026-48"]
    counts: list[int]  # job count for this tech in each week (0 when absent)
    change_pct: float | None  # last week vs previous week, None when previous is 0


def load_weeks(history_dir: Path) -> dict[str, dict[str, Any]]:
    """Every readable history file, ``{week: file contents}``, weeks in ascending order."""
    out: dict[str, dict[str, Any]] = {}
    for path in sorted(history_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("skipping broken history file %s: %r", path.name, exc)
            continue
        if not isinstance(data, dict) or not isinstance(data.get("by_tech"), dict):
            log.warning("skipping history file without by_tech: %s", path.name)
            continue
        out[str(data.get("week") or path.stem)] = data
    return dict(sorted(out.items()))


def load_history(history_dir: Path) -> dict[str, dict[str, int]]:
    """Read every history file and return ``{week: {tech: count}}``.

    Weeks with a missing or broken file are skipped (and logged).
    """
    return {
        w: {k: int(v) for k, v in d["by_tech"].items()} for w, d in load_weeks(history_dir).items()
    }


def _change(prev: int, last: int) -> float | None:
    return round((last - prev) / prev * 100, 1) if prev else None


def weekly_trend_by_tech(history_dir: Path, top: int = 15) -> list[TechTrend]:
    """Trend of the ``top`` technologies of the most recent week.

    Sorted by the latest count (desc). ``change_pct`` = (last - previous) / previous * 100,
    rounded to one decimal.
    """
    hist = load_history(history_dir)
    if not hist:
        return []
    weeks = list(hist)
    latest = hist[weeks[-1]]
    names = sorted(latest, key=lambda t: (-latest[t], t.lower()))[:top]
    out: list[TechTrend] = []
    for tech in names:
        counts = [hist[w].get(tech, 0) for w in weeks]
        change = _change(counts[-2], counts[-1]) if len(counts) > 1 else None
        out.append({"tech": tech, "weeks": weeks, "counts": counts, "change_pct": change})
    return out


def movers(
    weeks: dict[str, dict[str, Any]], n: int = 5, min_jobs: int = 20
) -> dict[str, Any] | None:
    """What rose and fell the most between the last two weeks, by share of the week's jobs
    (so a source that went down does not look like every technology fell). ``None`` with
    fewer than two weeks."""
    if len(weeks) < 2:
        return None
    (pw, prev), (lw, last) = list(weeks.items())[-2:]
    pt, lt = int(prev.get("total") or 0), int(last.get("total") or 0)
    if not pt or not lt:
        return None
    rows = []
    for tech in set(prev["by_tech"]) | set(last["by_tech"]):
        a, b = int(prev["by_tech"].get(tech, 0)), int(last["by_tech"].get(tech, 0))
        if max(a, b) < min_jobs:
            continue
        delta = round((b / lt - a / pt) * 100, 2)
        rows.append({"tech": tech, "prev": a, "last": b, "share_pp": delta,
                     "change_pct": _change(a, b)})  # fmt: skip
    rows.sort(key=lambda r: (-r["share_pp"], r["tech"]))
    return {
        "from": pw,
        "to": lw,
        "up": [r for r in rows if r["share_pp"] > 0][:n],
        "down": [r for r in reversed(rows) if r["share_pp"] < 0][:n],
    }


def build_trends(history_dir: Path, top: int = 40) -> dict[str, Any]:
    """What the page needs: weeks, totals, per-tech series and the movers."""
    weeks = load_weeks(history_dir)
    names = list(weeks)
    first = weeks[names[0]].get("generated") if names else None
    series = {t["tech"]: t["counts"] for t in weekly_trend_by_tech(history_dir, top=top)}
    return {
        "weeks": names,
        "first_date": first,
        "totals": [int(weeks[w].get("total") or 0) for w in names],
        "series": series,
        "movers": movers(weeks),
    }
