"""Simple aggregate counts (used for data/history and the run report)."""

from __future__ import annotations

import itertools
from collections import Counter
from datetime import date
from typing import Any

from radar.models import Job

SALARY_BANDS_BRL_MONTH = [0, 3000, 6000, 10000, 15000, 20000, 30000]
SALARY_BANDS_USD_YEAR = [0, 30000, 60000, 90000, 120000, 160000, 200000]


def monthly_brl(job: Job) -> float | None:
    """Midpoint of the BRL salary per month, or None."""
    if job.salary_currency != "BRL":
        return None
    values = [v for v in (job.salary_min, job.salary_max) if v]
    if not values:
        return None
    mid = sum(values) / len(values)
    if job.salary_period == "year":
        mid /= 12
    elif job.salary_period == "hour":
        mid *= 168
    return mid


def yearly_usd(job: Job) -> float | None:
    """Midpoint of the USD salary per year, or None."""
    if job.salary_currency != "USD":
        return None
    values = [v for v in (job.salary_min, job.salary_max) if v]
    if not values:
        return None
    mid = sum(values) / len(values)
    if job.salary_period == "month":
        mid *= 12
    elif job.salary_period == "hour":
        mid *= 168 * 12
    return mid


def band(value: float, edges: list[int]) -> str:
    for low, high in itertools.pairwise(edges):
        if low <= value < high:
            return f"{low}-{high}"
    return f"{edges[-1]}+"


def aggregate(jobs: list[Job], week: str, generated: date) -> dict[str, Any]:
    techs: Counter[str] = Counter()
    for j in jobs:
        techs.update(j.techs)
    sources: Counter[str] = Counter()
    for j in jobs:
        sources.update(j.sources)
    salary: Counter[str] = Counter()
    for j in jobs:
        brl = monthly_brl(j)
        if brl:
            salary[f"BRL/month {band(brl, SALARY_BANDS_BRL_MONTH)}"] += 1
        usd = yearly_usd(j)
        if usd:
            salary[f"USD/year {band(usd, SALARY_BANDS_USD_YEAR)}"] += 1
    return {
        "week": week,
        "generated": generated.isoformat(),
        "total": len(jobs),
        "by_source": dict(sources.most_common()),
        "by_tech": dict(techs.most_common()),
        "by_workplace": dict(Counter(j.workplace.value for j in jobs).most_common()),
        "by_contract": dict(Counter(j.contract.value for j in jobs).most_common()),
        "by_level": dict(Counter(j.level.value for j in jobs).most_common()),
        "by_area": dict(Counter(j.area.value for j in jobs).most_common()),
        "by_origin": dict(Counter(j.origin.value for j in jobs).most_common()),
        "by_english": dict(Counter(j.english.value for j in jobs).most_common()),
        "by_salary_band": dict(salary.most_common()),
        "with_salary": sum(1 for j in jobs if j.salary_min or j.salary_max),
        "by_currency": dict(
            Counter(
                j.salary_currency
                for j in jobs
                if j.salary_currency and (j.salary_min or j.salary_max)
            ).most_common()
        ),
        "by_company": dict(Counter(j.company for j in jobs).most_common()),
    }
