"""Expected behaviour of the analysis exercises. They are xfail until implemented."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from radar.analysis.currency import compare_brl_usd, monthly_midpoint
from radar.analysis.monthly import monthly_report, weeks_of_month
from radar.analysis.trends import load_history, weekly_trend_by_tech
from radar.models import Job, Tri

pytestmark = pytest.mark.xfail(raises=NotImplementedError, reason="exercise for the author")


def write_week(d: Path, week: str, by_tech: dict[str, int], **extra: object) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{week}.json").write_text(json.dumps({"week": week, "by_tech": by_tech, **extra}))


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


def _job(i: int, cur: str, smin: float, period: str, techs: list[str], en: Tri) -> Job:
    return Job(
        id=str(i),
        sources=["t"],
        urls={"t": "u"},
        url="u",
        title="Dev",
        company="c",
        first_seen=date(2026, 11, 29),
        salary_min=smin,
        salary_max=smin,
        salary_currency=cur,
        salary_period=period,
        techs=techs,
        english=en,
    )


def test_monthly_midpoint() -> None:
    assert monthly_midpoint(_job(1, "USD", 120000, "year", [], Tri.YES)) == 10000
    assert monthly_midpoint(_job(2, "BRL", 50, "hour", [], Tri.NO)) == 8400


def test_compare_brl_usd() -> None:
    jobs = [
        _job(1, "BRL", 8000, "month", ["Java"], Tri.NO),
        _job(2, "BRL", 12000, "month", ["Java", "AWS"], Tri.UNKNOWN),
        _job(3, "USD", 96000, "year", ["Python"], Tri.YES),
    ]
    brl, usd = compare_brl_usd(jobs)
    assert (brl["currency"], brl["jobs"], brl["median_monthly"]) == ("BRL", 2, 10000)
    assert brl["top_techs"][0] == ("Java", 2)
    assert usd["english_required_pct"] == 100.0


def test_weeks_of_month() -> None:
    assert weeks_of_month(2026, 11) == ["2026-45", "2026-46", "2026-47", "2026-48"]


def test_monthly_report(tmp_path: Path) -> None:
    write_week(tmp_path, "2026-47", {"Python": 10}, total=40)
    write_week(tmp_path, "2026-48", {"Python": 12}, total=42)
    text = monthly_report(tmp_path, 2026, 11)
    assert text.startswith("# ")
    assert "Python" in text
    with pytest.raises(FileNotFoundError):
        monthly_report(tmp_path, 2025, 1)
