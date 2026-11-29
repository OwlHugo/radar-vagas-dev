"""Remotar public jobs API.

DISABLED by default: Remotar's terms expressly forbid copies made by robots/crawlers. See
docs/sources.md. Implemented and tested with a fixture so it can be enabled with permission.
"""

from __future__ import annotations

import asyncio
from typing import Any

from radar.models import Origin, RawJob
from radar.sources.base import DEV_TERMS_PT, Source, parse_date, strip_html

API = "https://api.remotar.com.br/jobs"
MAX_PAGES = 5


def parse_item(item: dict[str, Any]) -> RawJob:
    tags = [str((t.get("tag") or {}).get("name") or "") for t in item.get("jobTags") or []]
    tag_text = " ".join(tags)
    salary = item.get("jobSalary") or {}
    smin = smax = None
    currency = None
    if salary.get("type") not in (None, "uninformed"):
        # values come in cents
        smin = (salary.get("from") or 0) / 100 or None
        smax = (salary.get("to") or 0) / 100 or None
        currency = salary.get("currency") or "BRL"
    company = (item.get("company") or {}).get("name") or item.get("companyDisplayName") or ""
    url = item.get("externalLink") or f"https://remotar.com.br/job/{item['id']}"
    return RawJob(
        source="remotar",
        source_id=str(item["id"]),
        url=str(url),
        title=str(item.get("title") or ""),
        company=str(company),
        description=strip_html(item.get("description")),
        posted_at=parse_date(item.get("createdAt")),
        city=str(item.get("city") or ""),
        state=str(item.get("state") or ""),
        country="BR",
        workplace_hint=f"{item.get('type') or ''} {tag_text}",
        contract_hint=tag_text,
        level_hint=tag_text,
        salary_min=smin,
        salary_max=smax,
        salary_currency=currency,
        salary_period="month" if currency else None,
        brazil_eligible=True,
        origin_hint=Origin.BR,
    )


class RemotarSource(Source):
    name = "remotar"
    homepage = "https://remotar.com.br"

    async def _term(self, term: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            data = await self.http.get_json(API, params={"search": term, "page": page})
            out.extend(data.get("data") or [])
            if page >= int((data.get("meta") or {}).get("last_page") or 1):
                break
        return out

    async def fetch(self) -> list[RawJob]:
        seen: dict[str, RawJob] = {}
        for batch in await asyncio.gather(*(self._term(t) for t in DEV_TERMS_PT[:15])):
            for item in batch:
                if item.get("active", True) and not item.get("expired"):
                    seen.setdefault(str(item["id"]), parse_item(item))
        return list(seen.values())
