"""Adzuna API (Brazil). Off unless ADZUNA_APP_ID and ADZUNA_APP_KEY are set.

Docs: https://developer.adzuna.com/docs/search
"""

from __future__ import annotations

import asyncio
from typing import Any

from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

API = "https://api.adzuna.com/v1/api/jobs/br/search/{page}"
TERMS = ("desenvolvedor", "programador", "engenheiro de software", "developer", "devops")
MAX_PAGES = 3

_CONTRACT = {"permanent": "clt", "contract": "contractor"}


def parse_item(item: dict[str, Any]) -> RawJob:
    location = item.get("location") or {}
    area = [str(a) for a in location.get("area") or []]
    smin, smax = item.get("salary_min"), item.get("salary_max")
    return RawJob(
        source="adzuna",
        source_id=str(item.get("id")),
        url=str(item.get("redirect_url") or ""),
        title=strip_html(item.get("title")),
        company=str((item.get("company") or {}).get("display_name") or ""),
        description=strip_html(item.get("description")),
        posted_at=parse_date(item.get("created")),
        location=str(location.get("display_name") or ", ".join(area)),
        city=area[-1] if len(area) >= 3 else "",
        country="BR",
        workplace_hint=strip_html(item.get("title")),
        contract_hint=_CONTRACT.get(str(item.get("contract_type") or ""), ""),
        salary_min=smin,
        salary_max=smax,
        salary_currency="BRL" if (smin or smax) else None,
        # Adzuna salaries are annual
        salary_period="year" if (smin or smax) else None,
        brazil_eligible=True,
        origin_hint=Origin.UNKNOWN,
    )


class AdzunaSource(Source):
    name = "adzuna"
    homepage = "https://www.adzuna.com.br"
    attribution = "Jobs by Adzuna"
    required_env = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")

    async def _term(self, term: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            data = await self.http.get_json(
                API.format(page=page),
                params={
                    "app_id": self.ctx.env["ADZUNA_APP_ID"],
                    "app_key": self.ctx.env["ADZUNA_APP_KEY"],
                    "what": term,
                    "results_per_page": 50,
                    "max_days_old": 30,
                    "content-type": "application/json",
                },
            )
            results = list(data.get("results") or [])
            out.extend(results)
            if len(results) < 50:
                break
        return out

    async def fetch(self) -> list[RawJob]:
        seen: dict[str, RawJob] = {}
        for batch in await asyncio.gather(*(self._term(t) for t in TERMS)):
            for item in batch:
                seen.setdefault(str(item.get("id")), parse_item(item))
        return list(seen.values())
