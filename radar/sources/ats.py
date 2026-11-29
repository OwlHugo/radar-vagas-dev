"""Shared code for the public job-board APIs of applicant tracking systems (ATS).

Companies come from ``config/companies.yaml``. Only postings whose location includes Brazil,
LATAM or worldwide are kept. One module per ATS: greenhouse.py, lever.py, ashby.py.
"""

from __future__ import annotations

import asyncio
from typing import Any

from radar.classify import is_dev_job
from radar.models import Origin, RawJob
from radar.sources.base import Source


def company_origin(company: dict[str, Any]) -> Origin:
    try:
        return Origin(str(company.get("origin", "unknown")))
    except ValueError:
        return Origin.UNKNOWN


def salary_period(interval: str) -> str | None:
    i = interval.lower()
    if "year" in i or "annual" in i:
        return "year"
    if "month" in i:
        return "month"
    if "hour" in i:
        return "hour"
    return None


class AtsSource(Source):
    provider: str = ""

    def companies(self) -> list[dict[str, Any]]:
        return list((self.ctx.config.get("companies") or {}).get(self.provider) or [])

    def url(self, slug: str) -> str:
        raise NotImplementedError

    def jobs_of(self, data: Any) -> list[dict[str, Any]]:
        raise NotImplementedError

    def parse(self, job: dict[str, Any], company: dict[str, Any]) -> RawJob | None:
        raise NotImplementedError

    async def _company(self, company: dict[str, Any]) -> list[RawJob]:
        data = await self.http.get_json(self.url(str(company["slug"])))
        out: list[RawJob] = []
        for job in self.jobs_of(data):
            title = str(job.get("title") or job.get("text") or "")
            if not is_dev_job(title):
                continue
            raw = self.parse(job, company)
            if raw is not None:
                out.append(raw)
        return out

    async def fetch(self) -> list[RawJob]:
        companies = self.companies()
        results = await asyncio.gather(
            *(self._company(c) for c in companies), return_exceptions=True
        )
        out: list[RawJob] = []
        failures = 0
        for res in results:
            if isinstance(res, BaseException):
                failures += 1
                continue
            out.extend(res)
        if companies and failures == len(companies):
            raise RuntimeError(f"all {failures} {self.provider} boards failed")
        self.ctx.state.setdefault("ats_failures", {})[self.provider] = failures
        return out
