"""Brazil (BRL) vs dollar-paid (USD) jobs: how many, which stacks, which pay."""

from __future__ import annotations

from typing import TypedDict

from radar.models import Job


class CurrencyComparison(TypedDict):
    currency: str  # "BRL" or "USD"
    jobs: int  # jobs that inform a salary in this currency
    median_monthly: float | None  # median of the salary midpoint, per month, in that currency
    top_techs: list[tuple[str, int]]  # 10 most common technologies among those jobs
    english_required_pct: float | None  # share of those jobs with english == "yes"


def monthly_midpoint(job: Job) -> float | None:
    """Midpoint of min/max converted to a monthly value (year / 12, hour * 168)."""
    raise NotImplementedError


def compare_brl_usd(jobs: list[Job]) -> list[CurrencyComparison]:
    """One entry for BRL and one for USD, in that order. No FX conversion: each currency
    stays in its own unit (converting is a later, explicit step with a dated rate)."""
    raise NotImplementedError
