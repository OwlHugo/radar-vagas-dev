"""Greenhouse job board API: boards-api.greenhouse.io/v1/boards/<slug>/jobs?content=true."""

from __future__ import annotations

from typing import Any

from radar.classify import location_is_brazil_eligible
from radar.models import RawJob
from radar.sources.ats import AtsSource, company_origin
from radar.sources.base import parse_date, strip_html


def parse_greenhouse(job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
    location = str((job.get("location") or {}).get("name") or "")
    offices = "; ".join(str(o.get("name") or "") for o in job.get("offices") or [])
    loc_text = "; ".join(x for x in (location, offices) if x)
    if not location_is_brazil_eligible(loc_text):
        return None
    meta = " ".join(
        str(m.get("value") or "")
        for m in job.get("metadata") or []
        if isinstance(m.get("value"), str)
    )
    return RawJob(
        source="greenhouse",
        source_id=f"{company['slug']}:{job['id']}",
        url=str(job.get("absolute_url") or ""),
        title=str(job.get("title") or ""),
        company=str(company.get("name") or company["slug"]),
        description=strip_html(job.get("content")),
        posted_at=parse_date(job.get("first_published") or job.get("updated_at")),
        location=loc_text,
        workplace_hint=f"{loc_text} {meta}",
        contract_hint=meta,
        brazil_eligible=True,
        origin_hint=company_origin(company),
    )


class GreenhouseSource(AtsSource):
    name = "greenhouse"
    provider = "greenhouse"
    homepage = "https://www.greenhouse.com"

    def url(self, slug: str) -> str:
        return f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"

    def jobs_of(self, data: Any) -> list[dict[str, Any]]:
        return list(data.get("jobs") or [])

    def parse(self, job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
        return parse_greenhouse(job, company)
