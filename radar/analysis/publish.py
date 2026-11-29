"""Write the analysis files the page and the open data read (``radar analyze``)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from radar.analysis.companies import build_companies
from radar.analysis.currency import build_currency, fx_rate
from radar.analysis.export import write_export
from radar.analysis.trends import build_trends, load_weeks
from radar.models import Job


def load_jobs(data_dir: Path) -> list[Job]:
    path = data_dir / "jobs-latest.json"
    if not path.exists():
        return []
    return [Job(**j) for j in json.loads(path.read_text("utf-8")).get("jobs", [])]


def publish(data_dir: Path, today: date, fetch_fx: bool = True) -> list[Path]:
    """Every derived file, from ``data/history`` and ``data/jobs-latest.json``."""
    from radar.collect import write_json

    written: list[Path] = []
    trends = data_dir / "trends.json"
    write_json(trends, build_trends(data_dir / "history"))
    written.append(trends)
    jobs = load_jobs(data_dir)
    currency = data_dir / "currency.json"
    write_json(currency, build_currency(jobs, fx_rate(data_dir, today, fetch=fetch_fx)))
    written.append(currency)
    companies = data_dir / "companies.json"
    write_json(companies, build_companies(jobs, load_weeks(data_dir / "history")))
    written.append(companies)
    written += write_export(data_dir / "export", jobs, load_weeks(data_dir / "history"), today)
    return written
