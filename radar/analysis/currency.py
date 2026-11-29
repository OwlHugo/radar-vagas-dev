"""Brazil (BRL) vs dollar-paid (USD) jobs: how many, which stacks, which pay."""

from __future__ import annotations

import json
import logging
import os
import statistics
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import httpx

from radar.models import Job

log = logging.getLogger(__name__)

PTAX_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
)


class CurrencyComparison(TypedDict):
    currency: str  # "BRL" or "USD"
    jobs: int  # jobs that inform a salary in this currency
    median_monthly: float | None  # median of the salary midpoint, per month, in that currency
    top_techs: list[tuple[str, int]]  # 10 most common technologies among those jobs
    english_required_pct: float | None  # share of those jobs with english == "yes"
    p25_monthly: NotRequired[float | None]
    p75_monthly: NotRequired[float | None]
    levels: NotRequired[dict[str, int]]
    median_monthly_brl: NotRequired[float | None]


class FxRate(TypedDict):
    rate: float  # BRL per 1 USD (PTAX, selling rate)
    date: str  # ISO date of the quote
    source: str
    url: str


def monthly_midpoint(job: Job) -> float | None:
    """Midpoint of min/max converted to a monthly value (year / 12, hour * 168)."""
    values = [v for v in (job.salary_min, job.salary_max) if v]
    if not values:
        return None
    mid = sum(values) / len(values)
    if job.salary_period == "year":
        return mid / 12
    if job.salary_period == "hour":
        return mid * 168
    return mid


def _quantile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return round(values[0], 2)
    cuts = statistics.quantiles(values, n=4, method="inclusive")
    return round(cuts[0] if q == 0.25 else cuts[2], 2)


def compare_brl_usd(jobs: list[Job]) -> list[CurrencyComparison]:
    """One entry for BRL and one for USD, in that order. No FX conversion: each currency
    stays in its own unit (converting is a later, explicit step with a dated rate)."""
    out: list[CurrencyComparison] = []
    for cur in ("BRL", "USD"):
        group = [j for j in jobs if j.salary_currency == cur and monthly_midpoint(j)]
        mids = sorted(m for j in group if (m := monthly_midpoint(j)))
        techs: Counter[str] = Counter()
        for j in group:
            techs.update(j.techs)
        english = sum(1 for j in group if j.english == "yes")
        out.append(
            {
                "currency": cur,
                "jobs": len(group),
                "median_monthly": round(statistics.median(mids), 2) if mids else None,
                "top_techs": techs.most_common(10),
                "english_required_pct": round(english / len(group) * 100, 1) if group else None,
                "p25_monthly": _quantile(mids, 0.25),
                "p75_monthly": _quantile(mids, 0.75),
                "levels": dict(Counter(j.level.value for j in group).most_common()),
            }
        )
    return out


def parse_ptax(payload: dict[str, Any]) -> FxRate | None:
    """The latest quote of a PTAX period answer."""
    values = payload.get("value") or []
    if not values:
        return None
    last = max(values, key=lambda v: str(v.get("dataHoraCotacao")))
    return {
        "rate": float(last["cotacaoVenda"]),
        "date": str(last["dataHoraCotacao"])[:10],
        "source": "Banco Central do Brasil, PTAX (cotação de venda)",
        "url": "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/aplicacao",
    }


def fetch_ptax(today: date, client: httpx.Client | None = None) -> FxRate | None:
    """Latest PTAX selling rate up to ``today`` (weekends and holidays have no quote, so the
    last ten days are asked). ``None`` when the Central Bank does not answer."""
    params = {
        "@dataInicial": f"'{(today - timedelta(days=10)).strftime('%m-%d-%Y')}'",
        "@dataFinalCotacao": f"'{today.strftime('%m-%d-%Y')}'",
        "$format": "json",
        "$top": "100",
    }
    own = client is None
    http = client or httpx.Client(timeout=20)
    try:
        resp = http.get(PTAX_URL, params=params)
        resp.raise_for_status()
        return parse_ptax(resp.json())
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.warning("PTAX unavailable: %r", exc)
        return None
    finally:
        if own:
            http.close()


def fx_rate(data_dir: Path, today: date, fetch: bool = True) -> FxRate | None:
    """Today's PTAX, kept in ``data/fx.json``; the last saved rate (with its own date) is
    used when the Central Bank does not answer. ``RADAR_FX=off`` never calls it."""
    path = data_dir / "fx.json"
    fetch = fetch and os.environ.get("RADAR_FX", "").lower() != "off"
    rate = fetch_ptax(today) if fetch else None
    if rate is not None:
        path.write_text(json.dumps(rate, ensure_ascii=False, indent=1) + "\n", "utf-8")
        return rate
    if path.exists():
        try:
            saved: FxRate = json.loads(path.read_text("utf-8"))
            return saved
        except ValueError:
            return None
    return None


def build_currency(jobs: list[Job], fx: FxRate | None) -> dict[str, Any]:
    groups = compare_brl_usd(jobs)
    for g in groups:
        med = g["median_monthly"]
        if g["currency"] == "BRL":
            g["median_monthly_brl"] = med
        else:
            g["median_monthly_brl"] = round(med * fx["rate"], 2) if med and fx else None
    return {
        "fx": fx,
        "total_jobs": len(jobs),
        "with_salary": sum(1 for j in jobs if monthly_midpoint(j) and j.salary_currency),
        "groups": groups,
    }
