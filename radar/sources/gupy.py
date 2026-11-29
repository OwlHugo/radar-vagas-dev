"""Gupy job-search portal API (title-only search, ~100 results per query).

DISABLED by default: Gupy's candidate terms forbid aggregating or duplicating parts of the
platform. See docs/sources.md. The collector stays implemented (and tested with a fixture) so it
can be switched on in config/sources.yaml if Gupy grants permission.
"""

from __future__ import annotations

import asyncio
from typing import Any

from radar.models import Origin, RawJob
from radar.sources.base import DEV_TERMS_PT, Source, parse_date, strip_html

API = "https://portal.gupy.io/api/job-search/jobs"
WORKPLACES = ("remote", "hybrid", "on-site")
CONTRACT_TYPES = {
    "vacancy_legal_entity": "pj",
    "vacancy_type_effective": "clt",
    "vacancy_type_internship": "estagio",
    "vacancy_type_apprentice": "estagio",
    "vacancy_type_temporary": "temporary",
    "vacancy_type_associate": "",
    "vacancy_type_talent_pool": "",
}


def parse_item(item: dict[str, Any]) -> RawJob:
    return RawJob(
        source="gupy",
        source_id=str(item["id"]),
        url=str(item.get("jobUrl") or ""),
        title=str(item.get("name") or ""),
        company=str(item.get("careerPageName") or ""),
        description=strip_html(item.get("description")),
        posted_at=parse_date(item.get("publishedDate")),
        city=str(item.get("city") or ""),
        state=str(item.get("state") or ""),
        country="BR",
        workplace_hint=str(item.get("workplaceType") or ""),
        contract_hint=CONTRACT_TYPES.get(str(item.get("type") or ""), ""),
        brazil_eligible=True,
        origin_hint=Origin.BR,
    )


class GupySource(Source):
    name = "gupy"
    homepage = "https://portal.gupy.io"

    async def _query(self, term: str, workplace: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        offset = 0
        while True:
            data = await self.http.get_json(
                API,
                params={
                    "jobName": term,
                    "limit": 100,
                    "offset": offset,
                    "workplaceType": workplace,
                },
            )
            page = data.get("data") or []
            items.extend(page)
            total = int((data.get("pagination") or {}).get("total") or 0)
            offset += 100
            if not page or offset >= total or offset >= 500:
                return items

    async def fetch(self) -> list[RawJob]:
        tasks = [self._query(t, w) for t in DEV_TERMS_PT for w in WORKPLACES]
        seen: dict[str, RawJob] = {}
        for batch in await asyncio.gather(*tasks):
            for item in batch:
                if str(item.get("id")) not in seen:
                    seen[str(item["id"])] = parse_item(item)
        return list(seen.values())
