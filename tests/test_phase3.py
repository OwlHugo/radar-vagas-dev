"""Phase 3: history and trends, BRL x USD, companies, open data, monthly report."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from radar.analysis.companies import build_companies, streaks
from radar.analysis.currency import (
    build_currency,
    compare_brl_usd,
    fetch_ptax,
    monthly_midpoint,
    parse_ptax,
)
from radar.analysis.export import write_export
from radar.analysis.monthly import monthly_report, weeks_of_month, write_month
from radar.analysis.trends import build_trends, load_history, movers, weekly_trend_by_tech
from radar.models import Job, Tri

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


# ---------------------------------------------------------------- BRL x USD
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


PTAX = {"value": [
    {"cotacaoCompra": 5.5, "cotacaoVenda": 5.6, "dataHoraCotacao": "2026-11-26 13:11:27.9"},
    {"cotacaoCompra": 5.54, "cotacaoVenda": 5.543, "dataHoraCotacao": "2026-11-27 13:21:50.5"},
]}  # fmt: skip


def test_ptax_takes_the_latest_quote_and_survives_an_outage() -> None:
    fx = parse_ptax(PTAX)
    assert fx is not None and (fx["rate"], fx["date"]) == (5.543, "2026-11-27")
    seen: list[str] = []

    def ok(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json=PTAX)

    with httpx.Client(transport=httpx.MockTransport(ok)) as c:
        assert fetch_ptax(TODAY, c) == fx
    assert "11-19-2026" in seen[0] and "11-29-2026" in seen[0]
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503))) as c:
        assert fetch_ptax(TODAY, c) is None


def test_build_currency_converts_usd_with_the_dated_rate() -> None:
    jobs = [
        _job(1, "BRL", 10000, "month", ["Java"], Tri.NO),
        _job(2, "USD", 60000, "year", ["Go"], Tri.YES),
        _job(3, "MXN", 1, "month", [], Tri.NO),
    ]
    fx = parse_ptax(PTAX)
    out = build_currency(jobs, fx)
    brl, usd = out["groups"]
    assert usd["median_monthly"] == 5000 and usd["median_monthly_brl"] == 27715.0
    assert brl["median_monthly_brl"] == 10000
    assert out["fx"]["date"] == "2026-11-27" and out["with_salary"] == 3
    assert build_currency(jobs, None)["groups"][1]["median_monthly_brl"] is None


# ---------------------------------------------------------------- companies
def test_streak_counts_consecutive_weeks_and_a_gap_breaks_it() -> None:
    weeks: dict[str, dict[str, Any]] = {
        "2026-44": {"by_company": {"Acme": 1, "Beta": 2}},
        # 2026-45 missing: no collect that week
        "2026-46": {"by_company": {"Acme": 3, "Beta": 1}},
        "2026-47": {"by_company": {"Acme": 2}},
        "2026-48": {"by_company": {"Acme": 5, "Beta": 4, "Gama": 1}},
    }
    assert streaks(weeks) == {"Acme": 3, "Beta": 1, "Gama": 1}
    assert streaks({"2026-01": {"by_company": {"X": 1}}, "2025-52": {"by_company": {"X": 1}}}) == {
        "X": 2
    }  # across the year boundary


def test_build_companies_ranks_by_open_jobs_then_streak() -> None:
    jobs = [_job(i, "BRL", 1, "month", [], Tri.NO) for i in range(3)]
    jobs[0].company = jobs[1].company = "Acme"
    jobs[2].company = "Beta"
    weeks: dict[str, dict[str, Any]] = {
        "2026-47": {"by_company": {"Beta": 1}},
        "2026-48": {"by_company": {"Acme": 2, "Beta": 1}},
    }
    out = build_companies(jobs, weeks)
    assert [(r["company"], r["jobs"]) for r in out["by_open"]] == [("Acme", 2), ("Beta", 1)]
    assert out["by_streak"][0] == {"company": "Beta", "weeks": 2, "jobs_now": 1}
    assert out["weeks_known"] == 2 and out["week"] == "2026-48"


# ---------------------------------------------------------------- open data
def test_export_has_no_posting_text_and_reads_back(tmp_path: Path) -> None:
    import csv

    import pyarrow.parquet as pq

    jobs = [_job(1, "BRL", 9000, "month", ["Go", "SQL"], Tri.NO)]
    weeks: dict[str, dict[str, Any]] = {"2026-48": {"total": 1, "by_tech": {"Go": 1}}}
    files = write_export(tmp_path / "export", jobs, weeks, TODAY)
    assert {f.name for f in files} >= {"jobs.csv", "jobs.parquet", "weekly.csv", "weekly.parquet"}
    with (tmp_path / "export" / "jobs.csv").open(encoding="utf-8") as fh:
        row = next(csv.DictReader(fh))
    assert row["techs"] == "Go; SQL" and row["url"] == "u"
    assert "description" not in row
    table = pq.read_table(tmp_path / "export" / "jobs.parquet")
    assert table.column("techs").to_pylist() == [["Go", "SQL"]]
    weekly = pq.read_table(tmp_path / "export" / "weekly.parquet").to_pylist()
    assert {"week": "2026-48", "dimension": "tech", "value": "Go", "count": 1} in weekly
    manifest = json.loads((tmp_path / "export" / "manifest.json").read_text())
    assert manifest["files"][0]["rows"] == 1


# ---------------------------------------------------------------- monthly report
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


def test_weeks_of_month_across_the_year() -> None:
    assert weeks_of_month(2026, 1) == ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05"]
    assert weeks_of_month(2027, 1)[0] == "2027-01"  # 1 Jan 2027 is a Friday: still 2026-53


def test_first_week_report_and_png(tmp_path: Path) -> None:
    hist = tmp_path / "data" / "history"
    write_week(
        hist, "2026-48", {"Python": 30, "Go": 10, "SQL": 5}, total=100, generated="2026-11-29",
        by_workplace={"remote": 60, "onsite": 20, "unknown": 20},
        by_contract={"clt": 10, "pj": 5, "unknown": 85}, with_salary=12,
    )  # fmt: skip
    (tmp_path / "data" / "last-run.json").write_text(
        json.dumps(
            {"sources": [{"source": "vagas123", "ok": False}, {"source": "lever", "ok": True}]}
        )
    )
    md, png = write_month(tmp_path, 2026, 11)
    assert "falhou: vagas123" in md.read_text(encoding="utf-8")
    text = md.read_text(encoding="utf-8")
    assert "Primeira semana" in text and "29/11/2026" in text
    assert "## Achados" in text and "## Método" in text and "## Limitações" in text
    assert "75% das vagas com modelo conhecido são remotas" in text
    from PIL import Image

    with Image.open(png) as im:
        assert im.size == (1080, 1350)
