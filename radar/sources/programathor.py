"""ProgramaThor (programathor.com.br): server-rendered HTML job list + JSON-LD on job pages.

robots.txt allows /jobs; their terms have no clause against automated access. The site answers
"Retry later"/429 when hit fast, so the host limiter is 1 request every 3 seconds and a
list page that keeps failing ends pagination with what was already read.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from radar.classify import is_dev_job
from radar.models import Origin, RawJob
from radar.net import RetryableStatus
from radar.sources.base import Source, parse_date, strip_html

log = logging.getLogger("radar")

BASE = "https://programathor.com.br"
LIST_PAGES = ("/jobs-city/remoto", "/jobs")
MAX_PAGES = 10
_SALARY = re.compile(
    r"sal[áa]rio:?\s*(?:de\s*|até\s*)?R\$\s*([\d.]+)(?:,\d+)?"
    r"(?:\s*(?:a|-|até)\s*R\$\s*([\d.]+))?",
    re.I,
)


def parse_list(page_html: str) -> tuple[list[dict[str, Any]], bool]:
    tree = HTMLParser(page_html)
    items: list[dict[str, Any]] = []
    for cell in tree.css("div.cell-list"):
        link = cell.css_first("a[href^='/jobs/']")
        title = cell.css_first("h3")
        if link is None or title is None:
            continue
        href = str(link.attributes.get("href") or "")
        m = re.match(r"^/jobs/(\d+)", href)
        if not m:
            continue
        spans = [s.text(strip=True) for s in cell.css(".cell-list-content-icon span")]
        tags = [s.text(strip=True) for s in cell.css("span.tag-list")]
        items.append(
            {
                "id": m.group(1),
                "url": BASE + href,
                "title": title.text(strip=True),
                "company": spans[0] if spans else "",
                "location": spans[1] if len(spans) > 1 else "",
                "info": " ".join(spans[2:]),
                "tags": tags,
            }
        )
    has_next = tree.css_first("a[rel='Próx']") is not None
    return items, has_next


def parse_detail(page_html: str) -> dict[str, Any]:
    tree = HTMLParser(page_html)
    for script in tree.css("script[type='application/ld+json']"):
        try:
            data = json.loads(script.text())
        except json.JSONDecodeError:
            continue
        nodes = data.get("@graph", [data]) if isinstance(data, dict) else []
        for node in nodes:
            if isinstance(node, dict) and node.get("@type") == "JobPosting":
                text = tree.body.text(separator=" ") if tree.body else ""
                m = _SALARY.search(text)
                if m:
                    node["_salary"] = [
                        float(g.replace(".", "")) for g in m.groups() if g is not None
                    ]
                return node
    return {}


def build(item: dict[str, Any], detail: dict[str, Any]) -> RawJob:
    employment = detail.get("employmentType") or []
    if isinstance(employment, str):
        employment = [employment]
    remote = detail.get("jobLocationType") == "TELECOMMUTE" or "remoto" in item["location"].lower()
    salary = detail.get("_salary") or []
    location = "" if remote else item["location"]
    return RawJob(
        source="programathor",
        source_id=str(item["id"]),
        url=item["url"],
        title=item["title"],
        company=item["company"],
        description=strip_html(detail.get("description")),
        posted_at=parse_date(detail.get("datePosted")),
        city=location,
        country="BR",
        workplace_hint="remote" if remote else "",
        contract_hint=f"{item['info']} {' '.join(str(e) for e in employment)}",
        level_hint=item["info"],
        tags=item["tags"],
        salary_min=min(salary) if salary else None,
        salary_max=max(salary) if salary else None,
        salary_currency="BRL" if salary else None,
        salary_period="month" if salary else None,
        brazil_eligible=True,
        origin_hint=Origin.BR,
    )


class ProgramathorSource(Source):
    name = "programathor"
    homepage = BASE

    async def _list(self, path: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            url = f"{BASE}{path}" if page == 1 else f"{BASE}{path}?page={page}"
            try:
                text = await self.http.get_text(url)
            except (httpx.HTTPError, RetryableStatus) as exc:
                if not out:
                    raise
                log.warning("programathor: stopped at %s (%r); keeping %d", url, exc, len(out))
                break
            items, has_next = parse_list(text)
            out.extend(items)
            if not has_next or not items:
                break
        return out

    async def _detail(self, item: dict[str, Any]) -> dict[str, Any]:
        resp = await self.http.get(item["url"])
        return parse_detail(resp.text) if resp.status_code == 200 else {}

    async def fetch(self) -> list[RawJob]:
        items: dict[str, dict[str, Any]] = {}
        errors: list[BaseException] = []
        for path in LIST_PAGES:
            try:
                listed = await self._list(path)
            except (httpx.HTTPError, RetryableStatus) as exc:
                errors.append(exc)
                continue
            for item in listed:
                if is_dev_job(item["title"]):
                    items.setdefault(item["id"], item)
        if len(errors) == len(LIST_PAGES):
            raise errors[0]
        chosen = list(items.values())
        details = await asyncio.gather(*(self._detail(i) for i in chosen), return_exceptions=True)
        return [
            build(i, d if isinstance(d, dict) else {}) for i, d in zip(chosen, details, strict=True)
        ]
