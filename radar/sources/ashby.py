"""Ashby posting API: api.ashbyhq.com/posting-api/job-board/<slug>."""

from __future__ import annotations

from typing import Any

from radar.classify import location_is_brazil_eligible
from radar.models import RawJob
from radar.sources.ats import AtsSource, company_origin, salary_period
from radar.sources.base import parse_date

_ASHBY_EMPLOYMENT = {
    "FullTime": "full-time",
    "PartTime": "part-time",
    "Intern": "internship",
    "Contract": "contractor",
    "Temporary": "contractor",
}


def parse_ashby(job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
    if job.get("isListed") is False:
        return None
    locs = [str(job.get("location") or "")]
    countries = [
        str(((job.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or "")
    ]
    for sec in job.get("secondaryLocations") or []:
        locs.append(str(sec.get("location") or ""))
        countries.append(
            str(((sec.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or "")
        )
    loc_text = "; ".join(x for x in locs if x)
    in_brazil = any(c.lower() in {"brazil", "brasil", "br"} for c in countries)
    if not (in_brazil or location_is_brazil_eligible(loc_text)):
        return None
    smin = smax = None
    currency = period = None
    for comp in (job.get("compensation") or {}).get("summaryComponents") or []:
        if comp.get("compensationType") == "Salary":
            smin, smax = comp.get("minValue"), comp.get("maxValue")
            currency = comp.get("currencyCode")
            period = salary_period(str(comp.get("interval") or ""))
            break
    workplace = str(job.get("workplaceType") or ("Remote" if job.get("isRemote") else ""))
    return RawJob(
        source="ashby",
        source_id=f"{company['slug']}:{job.get('id')}",
        url=str(job.get("jobUrl") or ""),
        title=str(job.get("title") or ""),
        company=str(company.get("name") or company["slug"]),
        description=str(job.get("descriptionPlain") or ""),
        posted_at=parse_date(job.get("publishedAt")),
        location=loc_text,
        country="BR" if in_brazil else "",
        workplace_hint=workplace,
        contract_hint=_ASHBY_EMPLOYMENT.get(str(job.get("employmentType")), ""),
        salary_min=smin,
        salary_max=smax,
        salary_currency=currency,
        salary_period=period,
        brazil_eligible=True,
        origin_hint=company_origin(company),
    )


class AshbySource(AtsSource):
    name = "ashby"
    provider = "ashby"
    homepage = "https://www.ashbyhq.com"

    def url(self, slug: str) -> str:
        return f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"

    def jobs_of(self, data: Any) -> list[dict[str, Any]]:
        return list(data.get("jobs") or [])

    def parse(self, job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
        return parse_ashby(job, company)
