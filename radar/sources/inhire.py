"""inhire career pages (``api.inhire.app`` with the ``X-Tenant`` header).

Used two ways:
  * ``InhireSource`` lists the open jobs of the tenants in ``config/companies.yaml`` (and of
    tenants discovered in earlier runs);
  * ``enrich`` checks inhire links found in other sources: drops closed postings and fills the
    contract and work model from inhire's own fields.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from radar.classify import is_dev_job
from radar.models import Origin, RawJob
from radar.net import Http
from radar.sources.base import Source, parse_date, strip_html

API_LIST = "https://api.inhire.app/job-posts/public/pages"
API_JOB = "https://api.inhire.app/job-posts/public/pages/{job_id}"
JOB_URL = "https://{tenant}.inhire.app/vagas/{job_id}"
LINK = re.compile(
    r"https?://(?P<tenant>[a-z0-9-]+)\.inhire\.app/vagas/(?P<job>[0-9a-f-]{36})", re.I
)


def parse_job(tenant: str, data: dict[str, Any], origin: Origin = Origin.UNKNOWN) -> RawJob:
    contract = " ".join(str(c) for c in data.get("contractType") or [])
    return RawJob(
        source="inhire",
        source_id=f"{tenant}:{data['jobId']}",
        url=JOB_URL.format(tenant=tenant, job_id=data["jobId"]),
        title=str(data.get("displayName") or ""),
        company=str(data.get("tenantName") or tenant),
        description=strip_html(data.get("description")),
        posted_at=parse_date(data.get("publishedAt")),
        location=str(data.get("location") or ""),
        country="BR",
        workplace_hint=str(data.get("workplaceType") or ""),
        contract_hint=contract,
        brazil_eligible=True,
        origin_hint=origin,
    )


async def fetch_job(http: Http, tenant: str, job_id: str) -> dict[str, Any] | None:
    resp = await http.get(API_JOB.format(job_id=job_id), headers={"X-Tenant": tenant})
    if resp.status_code != 200:
        return None
    data = resp.json()
    return data if isinstance(data, dict) else None


async def enrich(http: Http, raws: list[RawJob]) -> list[RawJob]:
    """Update raws that link to inhire; drop the ones inhire reports as not published."""
    targets: list[tuple[int, str, str]] = []
    for i, raw in enumerate(raws):
        m = LINK.search(raw.url)
        if m:
            targets.append((i, m.group("tenant").lower(), m.group("job")))
    if not targets:
        return raws
    details = await asyncio.gather(
        *(fetch_job(http, t, j) for _, t, j in targets), return_exceptions=True
    )
    drop: set[int] = set()
    for (i, _tenant, _job), data in zip(targets, details, strict=True):
        if not isinstance(data, dict):
            continue
        if data.get("status") not in (None, "published"):
            drop.add(i)
            continue
        contract = " ".join(str(c) for c in data.get("contractType") or [])
        raws[i] = raws[i].model_copy(
            update={
                "workplace_hint": str(data.get("workplaceType") or raws[i].workplace_hint),
                "contract_hint": contract or raws[i].contract_hint,
            }
        )
    return [r for i, r in enumerate(raws) if i not in drop]


class InhireSource(Source):
    name = "inhire"
    homepage = "https://www.inhire.com.br"

    def tenants(self) -> list[dict[str, Any]]:
        configured = list((self.ctx.config.get("companies") or {}).get("inhire") or [])
        known = {str(c["slug"]) for c in configured}
        for slug in self.ctx.state.get("inhire_tenants") or []:
            if slug not in known:
                configured.append({"slug": slug, "origin": "br"})
        return configured

    async def _tenant(self, company: dict[str, Any]) -> list[RawJob]:
        tenant = str(company["slug"])
        resp = await self.http.get(API_LIST, headers={"X-Tenant": tenant})
        resp.raise_for_status()
        listing = resp.json().get("jobsPage") or []
        wanted = [
            j for j in listing
            if j.get("status") == "published" and is_dev_job(str(j.get("displayName") or ""))
        ]  # fmt: skip
        details = await asyncio.gather(
            *(fetch_job(self.http, tenant, str(j["jobId"])) for j in wanted)
        )
        origin = Origin(str(company.get("origin", "unknown")))
        return [parse_job(tenant, d, origin) for d in details if d]

    async def fetch(self) -> list[RawJob]:
        results = await asyncio.gather(
            *(self._tenant(c) for c in self.tenants()), return_exceptions=True
        )
        return [r for res in results if not isinstance(res, BaseException) for r in res]
