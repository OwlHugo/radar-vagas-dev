"""Phase 3: history and trends, BRL x USD, companies, open data, monthly report."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from radar.analysis.trends import build_trends, load_history, movers, weekly_trend_by_tech

TODAY = date(2026, 11, 29)


def write_week(d: Path, week: str, by_tech: dict[str, int], **extra: object) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{week}.json").write_text(json.dumps({"week": week, "by_tech": by_tech, **extra}))


# ---------------------------------------------------------------- trends
def test_load_history(tmp_path: Path) -> None:
    write_week(tmp_path, "2026-47", {"Python": 10})
    write_week(tmp_path, "2026-48", {"Python": 12, "Go": 3})
    assert load_history(tmp_path) == {"2026-47": {"Python": 10}, "2026-48": {"Python": 12, "Go": 3}}


def test_weekly_trend_by_tech(tmp_path: Path) -> None:
    write_week(tmp_path, "2026-47", {"Python": 10, "Go": 4})
    write_week(tmp_path, "2026-48", {"Python": 12, "Go": 2, "Rust": 1})
    trend = weekly_trend_by_tech(tmp_path, top=2)
    assert [t["tech"] for t in trend] == ["Python", "Go"]
    assert trend[0]["counts"] == [10, 12]
    assert trend[0]["change_pct"] == 20.0
    assert trend[1]["change_pct"] == -50.0


def test_load_history_skips_broken_files(tmp_path: Path) -> None:
    write_week(tmp_path, "2026-48", {"Go": 1})
    (tmp_path / "2026-47.json").write_text("{not json")
    (tmp_path / "2026-46.json").write_text("[]")
    assert load_history(tmp_path) == {"2026-48": {"Go": 1}}


def test_movers_use_share_and_need_two_weeks(tmp_path: Path) -> None:
    write_week(tmp_path, "2026-48", {"Python": 50}, total=100, generated="2026-11-29")
    one = build_trends(tmp_path)
    assert one["movers"] is None and one["first_date"] == "2026-11-29"
    # the total halves (a source fell): Python keeps its share, Go grows, Java falls
    write_week(tmp_path, "2026-49", {"Python": 25, "Go": 30, "Java": 5}, total=50)
    write_week(tmp_path, "2026-48", {"Python": 50, "Go": 20, "Java": 40}, total=100)
    weeks: dict[str, dict[str, Any]] = {
        w: json.loads((tmp_path / f"{w}.json").read_text()) for w in ("2026-48", "2026-49")
    }
    m = movers(weeks, min_jobs=1)
    assert m is not None
    assert [r["tech"] for r in m["up"]] == ["Go"]
    assert m["up"][0]["share_pp"] == 40.0
    assert [r["tech"] for r in m["down"]] == ["Java"]
    assert "Python" not in {r["tech"] for r in m["up"] + m["down"]}
    t = build_trends(tmp_path)
    assert t["weeks"] == ["2026-48", "2026-49"] and t["totals"] == [100, 50]
    assert t["series"]["Go"] == [20, 30]
