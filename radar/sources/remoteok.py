"""Remote OK public API (https://remoteok.com/api).

Terms: link back to the Remote OK URL (followable link) and mention Remote OK as the source.
Only postings whose location includes Brazil, LATAM or worldwide are kept.
"""

from __future__ import annotations

from typing import Any

from radar.classify import location_is_brazil_eligible
from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

API = "https://remoteok.com/api"


def parse_item(item: dict[str, Any]) -> RawJob | None:
    tags = [str(t) for t in item.get("tags") or []]
    if "non tech" in tags:
        return None
    location = str(item.get("location") or "")
    if not location_is_brazil_eligible(location):
        return None
    smin, smax = item.get("salary_min") or None, item.get("salary_max") or None
    return RawJob(
        source="remoteok",
        source_id=str(item.get("id")),
        url=str(item.get("url") or ""),
        title=str(item.get("position") or ""),
        company=str(item.get("company") or ""),
        description=strip_html(item.get("description")),
        posted_at=parse_date(item.get("date") or item.get("epoch")),
        location=location,
        workplace_hint="remote",
        contract_hint=" ".join(t for t in tags if t in {"contract", "contractor", "freelance"}),
        tags=tags,
        salary_min=smin,
        salary_max=smax,
        salary_currency="USD" if (smin or smax) else None,
        salary_period="year" if (smin or smax) else None,
        brazil_eligible=True,
        origin_hint=Origin.FOREIGN,
    )


class RemoteOkSource(Source):
    name = "remoteok"
    homepage = "https://remoteok.com"
    attribution = "Remote OK"

    async def fetch(self) -> list[RawJob]:
        data = await self.http.get_json(API)
        out: list[RawJob] = []
        for item in data if isinstance(data, list) else []:
            if not isinstance(item, dict) or "position" not in item:
                continue  # first element is the legal notice
            raw = parse_item(item)
            if raw is not None:
                out.append(raw)
        return out
