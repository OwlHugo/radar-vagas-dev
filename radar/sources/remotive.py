"""Remotive public API (one request per run; their limit is 4 per day).

Terms: link back to the Remotive URL and mention Remotive as the source.
"""

from __future__ import annotations

import re
from typing import Any

from radar.classify import location_is_brazil_eligible
from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

API = "https://remotive.com/api/remote-jobs"
CATEGORIES = ("software-dev", "devops", "data", "qa")
_MONEY = re.compile(r"\$?\s?(\d{2,3})\s?k", re.I)


def parse_salary(text: str) -> tuple[float | None, float | None, str | None]:
    values = [float(v) * 1000 for v in _MONEY.findall(text or "")]
    if not values:
        return None, None, None
    return min(values), max(values), "USD"


def parse_item(item: dict[str, Any]) -> RawJob | None:
    location = str(item.get("candidate_required_location") or "")
    if not location_is_brazil_eligible(location):
        return None
    smin, smax, cur = parse_salary(str(item.get("salary") or ""))
    return RawJob(
        source="remotive",
        source_id=str(item.get("id")),
        url=str(item.get("url") or ""),
        title=str(item.get("title") or ""),
        company=str(item.get("company_name") or ""),
        description=strip_html(item.get("description")),
        posted_at=parse_date(item.get("publication_date")),
        location=location,
        workplace_hint="remote",
        contract_hint=str(item.get("job_type") or "").replace("full_time", ""),
        tags=[str(t) for t in item.get("tags") or []],
        salary_min=smin,
        salary_max=smax,
        salary_currency=cur,
        salary_period="year" if cur else None,
        brazil_eligible=True,
        origin_hint=Origin.FOREIGN,
    )


class RemotiveSource(Source):
    name = "remotive"
    homepage = "https://remotive.com"
    attribution = "Remotive"

    async def fetch(self) -> list[RawJob]:
        seen: dict[str, RawJob] = {}
        for category in CATEGORIES:
            data = await self.http.get_json(API, params={"category": category})
            for item in data.get("jobs") or []:
                raw = parse_item(item)
                if raw is not None:
                    seen.setdefault(raw.source_id, raw)
        return list(seen.values())
