"""Himalayas remote jobs API (free, no key; optional HIMALAYAS_API_KEY for higher limits).

Terms (himalayas.app/docs/remote-jobs-api): link with ``applicationLink``, show visible
Himalayas credit, do not pass the jobs on to other boards/aggregators or Google Jobs
(so the page emits no JobPosting structured data).
"""

from __future__ import annotations

import asyncio
from typing import Any

from radar.models import Origin, RawJob
from radar.sources.base import DEV_TERMS_EN, Source, parse_date, strip_html

API = "https://himalayas.app/jobs/api/search"
MAX_PAGES = 4

_SENIORITY = {"Entry-level": "entry", "Mid-level": "mid", "Senior": "senior", "Manager": "lead"}


def parse_item(item: dict[str, Any]) -> RawJob | None:
    restrictions = [str(x) for x in item.get("locationRestrictions") or []]
    if restrictions and not any(r.lower() in {"brazil", "brasil", "br"} for r in restrictions):
        return None
    only_brazil = bool(restrictions) and all(r.lower() in {"brazil", "br"} for r in restrictions)
    seniority = ",".join(_SENIORITY.get(str(s), str(s)) for s in item.get("seniority") or [])
    period = {"annual": "year", "monthly": "month", "hourly": "hour"}.get(
        str(item.get("salaryPeriod") or "annual"), "year"
    )
    smin, smax = item.get("minSalary"), item.get("maxSalary")
    return RawJob(
        source="himalayas",
        source_id=str(item.get("guid") or item.get("applicationLink")),
        url=str(item.get("applicationLink") or item.get("guid") or ""),
        title=str(item.get("title") or ""),
        company=str(item.get("companyName") or ""),
        description=strip_html(item.get("description")),
        posted_at=parse_date(item.get("pubDate")),
        location=", ".join(restrictions) or "Worldwide",
        workplace_hint="remote",
        contract_hint=str(item.get("employmentType") or "").replace("Full Time", ""),
        level_hint=seniority,
        tags=[str(c).replace("-", " ") for c in item.get("categories") or []][:10],
        salary_min=smin,
        salary_max=smax,
        salary_currency=item.get("currency") if (smin or smax) else None,
        salary_period=period if (smin or smax) else None,
        brazil_eligible=True,
        origin_hint=Origin.UNKNOWN if only_brazil else Origin.FOREIGN,
    )


class HimalayasSource(Source):
    name = "himalayas"
    homepage = "https://himalayas.app"
    attribution = "Remote jobs from Himalayas"

    def _headers(self) -> dict[str, str]:
        key = self.ctx.env.get("HIMALAYAS_API_KEY")
        return {"Authorization": f"Bearer {key}"} if key else {}

    async def _term(self, term: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            data = await self.http.get_json(
                API,
                params={"q": term, "country": "BR", "sort": "recent", "page": page},
                headers=self._headers(),
            )
            jobs = list(data.get("jobs") or [])
            out.extend(jobs)
            total = int(data.get("totalCount") or 0)
            if not jobs or page * int(data.get("limit") or 20) >= total:
                break
        return out

    async def fetch(self) -> list[RawJob]:
        seen: dict[str, RawJob] = {}
        for batch in await asyncio.gather(*(self._term(t) for t in DEV_TERMS_EN)):
            for item in batch:
                raw = parse_item(item)
                if raw is not None:
                    seen.setdefault(raw.source_id, raw)
        return list(seen.values())
