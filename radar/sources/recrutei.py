"""Recrutei public vacancy pages (Next.js ``__NEXT_DATA__``).

There is no global search, but vacancy IDs are sequential. Each run scans a window around the
highest ID seen in the previous run (stored in ``data/state.json``) with bounded concurrency.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from radar.classify import is_dev_job
from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

PAGE = "https://jobs.recrutei.com.br/x/vacancy/{id}"
SEED_LOW, SEED_HIGH = 163_700, 167_800  # active range observed in Nov/2026
BACK, AHEAD = 2_500, 1_200  # ~115 new IDs/day: look back about three weeks
CONCURRENCY = 12

_NEXT = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


def extract_vacancy(page_html: str) -> dict[str, Any] | None:
    m = _NEXT.search(page_html)
    if not m:
        return None
    data = json.loads(m.group(1))
    ret = ((data.get("props") or {}).get("pageProps") or {}).get("retorno") or {}
    if not isinstance(ret, dict) or ret.get("error") or ret.get("past") or ret.get("finished"):
        return None
    vacancy = ret.get("vacancy")
    if not isinstance(vacancy, dict) or not vacancy.get("title"):
        return None
    company = ((ret.get("company") or {}).get("company") or {}).get("name") or ""
    return {**vacancy, "_company": company}


def _workplace(remote: Any) -> str:
    # what the vacancy page shows for each code (checked on live pages, Nov/2026):
    # 0 "<city>" (on-site), 1 "Remoto", 2 "<city> ou Remoto", 3 "<city> e Híbrido"
    try:
        code = int(remote or 0)
    except (TypeError, ValueError):
        return ""
    return {0: "presencial", 1: "remote", 2: "remote", 3: "hybrid"}.get(code, "")


def parse_vacancy(v: dict[str, Any]) -> RawJob:
    regime = v.get("regime") or {}
    regime_text = regime.get("description", "") if isinstance(regime, dict) else str(regime)
    smin = smax = None
    if v.get("show_remuneration"):
        if v.get("fixed_remuneration") and v.get("remuneration"):
            smin = smax = float(v["remuneration"])
        else:
            smin = float(v["remuneration_from"]) if v.get("remuneration_from") else None
            smax = float(v["remuneration_to"]) if v.get("remuneration_to") else None
    period_map = {"mes": "month", "mês": "month", "ano": "year", "hora": "hour"}
    period = period_map.get(str(v.get("remuneration_type") or "").lower(), "month")
    return RawJob(
        source="recrutei",
        source_id=str(v["id"]),
        url=PAGE.format(id=v["id"]),
        title=str(v.get("title") or ""),
        company=str(v.get("_company") or ""),
        description=strip_html(" ".join(str(v.get(k) or "") for k in ("description", "skills"))),
        posted_at=parse_date(v.get("published_at")),
        city=str(v.get("city") or "") if v.get("show_location") else "",
        state=str(v.get("state") or "") if v.get("show_location") else "",
        country="BR",
        workplace_hint=_workplace(v.get("remote")),
        contract_hint=regime_text if v.get("show_regime") else "",
        salary_min=smin,
        salary_max=smax,
        salary_currency="BRL" if (smin or smax) else None,
        salary_period=period if (smin or smax) else None,
        brazil_eligible=True,
        origin_hint=Origin.BR,
    )


class RecruteiSource(Source):
    name = "recrutei"
    homepage = "https://recrutei.com.br"
    back: int = BACK
    ahead: int = AHEAD

    def window(self) -> tuple[int, int]:
        last = self.ctx.state.get("recrutei_max_id")
        if not isinstance(last, int):
            return SEED_LOW, SEED_HIGH
        return last - self.back, last + self.ahead

    async def _one(self, sem: asyncio.Semaphore, vid: int) -> dict[str, Any] | None:
        async with sem:
            resp = await self.http.get(PAGE.format(id=vid))
        if resp.status_code != 200:
            return None
        return extract_vacancy(resp.text)

    async def fetch(self) -> list[RawJob]:
        low, high = self.window()
        sem = asyncio.Semaphore(CONCURRENCY)
        results = await asyncio.gather(
            *(self._one(sem, i) for i in range(low, high + 1)), return_exceptions=True
        )
        vacancies = [r for r in results if isinstance(r, dict)]
        errors = sum(isinstance(r, BaseException) for r in results)
        if vacancies:
            self.ctx.state["recrutei_max_id"] = max(int(v["id"]) for v in vacancies)
        if errors > len(results) // 2:
            raise RuntimeError(f"{errors}/{len(results)} recrutei pages failed")
        if not vacancies:
            raise RuntimeError(f"no open vacancy found in IDs {low}-{high}")
        today = self.ctx.today
        out: list[RawJob] = []
        for v in vacancies:
            expires = parse_date(v.get("expired_at"))
            if expires is not None and expires < today:
                continue
            if v.get("type") not in (None, "Pública") or not is_dev_job(str(v.get("title"))):
                continue
            out.append(parse_vacancy(v))
        return out
