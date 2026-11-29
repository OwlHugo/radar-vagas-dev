"""GeekHunter public job board (server-rendered pages with schema.org JSON-LD).

``robots.txt`` (Nov/2026) allows ``/pt/vagas`` and the job pages ``/pt/<company>/jobs/<slug>``
for every user agent and only disallows ``/api/``, ``/jobs``, ``/vagas-*`` and account pages;
the terms of use forbid scraping only to hiring companies inside the platform. The listing
and the job pages are plain HTML with JSON-LD (``ItemList`` / ``JobPosting``), so no browser
is needed: one request per listing page (25 jobs) plus one per dev job, rate-limited.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from radar.classify import is_dev_job
from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

BASE = "https://www.geekhunter.com"
LIST_URL = BASE + "/pt/vagas?page={page}"
MAX_PAGES = 40
CONCURRENCY = 4

_LD = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.S)


def json_ld(page_html: str, kind: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for block in _LD.findall(page_html):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == kind:
                out.append(item)
    return out


def list_items(page_html: str) -> list[tuple[str, str]]:
    """(url, title) of the jobs on one listing page."""
    out: list[tuple[str, str]] = []
    for lst in json_ld(page_html, "ItemList"):
        for el in lst.get("itemListElement") or []:
            if isinstance(el, dict) and el.get("url") and "/jobs/" in str(el["url"]):
                out.append((str(el["url"]), str(el.get("name") or "")))
    return out


def _location(posting: dict[str, Any]) -> tuple[str, str, str]:
    locs = posting.get("jobLocation") or []
    for loc in locs if isinstance(locs, list) else [locs]:
        addr = (loc or {}).get("address") if isinstance(loc, dict) else None
        if isinstance(addr, dict):
            return (
                str(addr.get("addressLocality") or ""),
                str(addr.get("addressRegion") or ""),
                str(addr.get("addressCountry") or ""),
            )
    return "", "", ""


def _brazil_eligible(posting: dict[str, Any], country: str) -> bool:
    reqs = posting.get("applicantLocationRequirements") or []
    names = {
        str(r.get("name") or "").upper()
        for r in (reqs if isinstance(reqs, list) else [reqs])
        if isinstance(r, dict)
    }
    return bool(names & {"BRA", "BR", "BRAZIL", "BRASIL"}) or country.upper() in {"BR", "BRA"}


def contract_hint(employment: list[str]) -> str:
    """GeekHunter's schema.org employment types, as the job pages use them (checked on the
    262 dev jobs of Nov/2026: FULL_TIME goes with "CLT" in the text 33 times and never with
    "PJ"; CONTRACTOR goes with "PJ" 19 times and with "CLT" once; both = "CLT ou PJ")."""
    kinds = {e.upper().replace("-", "_") for e in employment}
    full, contractor = "FULL_TIME" in kinds, "CONTRACTOR" in kinds
    if full and contractor:
        return "CLT ou PJ"
    if contractor:
        return "PJ"
    if full:
        return "CLT"
    if "INTERN" in kinds:
        return "estágio"
    return " ".join(sorted(kinds)).replace("_", " ").lower()


def parse_posting(posting: dict[str, Any], url: str) -> RawJob:
    city, state, country = _location(posting)
    remote = str(posting.get("jobLocationType") or "").upper() == "TELECOMMUTE"
    employment = posting.get("employmentType") or []
    if isinstance(employment, str):
        employment = [employment]
    salary = posting.get("baseSalary") or {}
    value = salary.get("value") if isinstance(salary, dict) else None
    smin = smax = None
    period = None
    if isinstance(value, dict):
        smin = value.get("minValue") or value.get("value")
        smax = value.get("maxValue") or value.get("value")
        period = {"MONTH": "month", "YEAR": "year", "HOUR": "hour"}.get(
            str(value.get("unitText") or "").upper()
        )
    skills = [s.strip() for s in str(posting.get("skills") or "").split(",") if s.strip()]
    ident = posting.get("identifier") or {}
    org = posting.get("hiringOrganization") or {}
    return RawJob(
        source="geekhunter",
        source_id=str(ident.get("value") if isinstance(ident, dict) else "") or url,
        url=url,
        title=str(posting.get("title") or ""),
        company=str(org.get("name") or "") if isinstance(org, dict) else "",
        description=strip_html(str(posting.get("description") or "")),
        posted_at=parse_date(posting.get("datePosted")),
        location=", ".join(p for p in (city, state, country) if p),
        city="" if remote else city,
        state="" if remote else state,
        country="BR" if _brazil_eligible(posting, country) else country,
        workplace_hint="remote" if remote else "",
        contract_hint=contract_hint([str(e) for e in employment]),
        tags=skills[:20],
        salary_min=float(smin) if smin else None,
        salary_max=float(smax) if smax else None,
        salary_currency=str(salary.get("currency") or "BRL") if (smin or smax) else None,
        salary_period=period if (smin or smax) else None,
        brazil_eligible=_brazil_eligible(posting, country),
        origin_hint=Origin.UNKNOWN,
    )


class GeekHunterSource(Source):
    name = "geekhunter"
    homepage = "https://www.geekhunter.com/pt/vagas"
    max_pages: int = MAX_PAGES

    async def _page(self, page: int) -> list[tuple[str, str]]:
        resp = await self.http.get(LIST_URL.format(page=page))
        if resp.status_code != 200:
            return []
        return list_items(resp.text)

    async def _job(self, sem: asyncio.Semaphore, url: str) -> RawJob | None:
        async with sem:
            resp = await self.http.get(url)
        if resp.status_code != 200:
            return None
        postings = json_ld(resp.text, "JobPosting")
        return parse_posting(postings[0], url) if postings else None

    async def fetch(self) -> list[RawJob]:
        items: dict[str, str] = {}
        for page in range(1, self.max_pages + 1):
            found = await self._page(page)
            if not found:
                break
            new = {u: t for u, t in found if u not in items}
            if not new:  # past the last page some sites repeat it
                break
            items.update(new)
        if not items:
            raise RuntimeError("no job found on the GeekHunter listing")
        dev = [u for u, t in items.items() if is_dev_job(t)]
        sem = asyncio.Semaphore(CONCURRENCY)
        results = await asyncio.gather(*(self._job(sem, u) for u in dev), return_exceptions=True)
        jobs = [r for r in results if isinstance(r, RawJob)]
        errors = sum(isinstance(r, BaseException) for r in results)
        if dev and errors > len(dev) // 2:
            raise RuntimeError(f"{errors}/{len(dev)} GeekHunter job pages failed")
        return jobs
