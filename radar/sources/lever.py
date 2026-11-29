"""Lever postings API: api.lever.co/v0/postings/<slug>?mode=json."""

from __future__ import annotations

from typing import Any

from radar.classify import location_is_brazil_eligible
from radar.models import RawJob
from radar.sources.ats import AtsSource, company_origin, salary_period
from radar.sources.base import parse_date, strip_html


def parse_lever(job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
    cats = job.get("categories") or {}
    locs = [str(cats.get("location") or ""), *[str(x) for x in cats.get("allLocations") or []]]
    loc_text = "; ".join(dict.fromkeys(x for x in locs if x))
    if not (job.get("country") == "BR" or location_is_brazil_eligible(loc_text)):
        return None
    desc_parts = [str(job.get("descriptionPlain") or "")]
    for block in job.get("lists") or []:
        desc_parts.append(strip_html(block.get("content")))
    desc_parts.append(str(job.get("additionalPlain") or ""))
    salary = job.get("salaryRange") or {}
    return RawJob(
        source="lever",
        source_id=f"{company['slug']}:{job['id']}",
        url=str(job.get("hostedUrl") or ""),
        title=str(job.get("text") or ""),
        company=str(company.get("name") or company["slug"]),
        description="\n".join(desc_parts),
        posted_at=parse_date(job.get("createdAt")),
        location=loc_text,
        country="BR" if job.get("country") == "BR" else "",
        workplace_hint=str(job.get("workplaceType") or ""),
        contract_hint=str(cats.get("commitment") or ""),
        salary_min=salary.get("min"),
        salary_max=salary.get("max"),
        salary_currency=salary.get("currency"),
        salary_period=salary_period(str(salary.get("interval") or "")),
        brazil_eligible=True,
        origin_hint=company_origin(company),
    )


class LeverSource(AtsSource):
    name = "lever"
    provider = "lever"
    homepage = "https://www.lever.co"

    def url(self, slug: str) -> str:
        return f"https://api.lever.co/v0/postings/{slug}?mode=json"

    def jobs_of(self, data: Any) -> list[dict[str, Any]]:
        return list(data) if isinstance(data, list) else []

    def parse(self, job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
        return parse_lever(job, company)
