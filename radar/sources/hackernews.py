"""Hacker News "Ask HN: Who is hiring?" (monthly thread) via the Algolia HN API.

Keeps top-level comments that say REMOTE and are open to Brazil / LATAM / worldwide.
The first line of a post is usually ``Company | Role | Location | ...``.
"""

from __future__ import annotations

import re
from typing import Any

from radar.classify import fold, is_dev_job, location_is_brazil_eligible
from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

SEARCH = (
    "https://hn.algolia.com/api/v1/search_by_date"
    "?query=%22who%20is%20hiring%22&tags=story,author_whoishiring"
)
ITEM = "https://hn.algolia.com/api/v1/items/{id}"
HN_URL = "https://news.ycombinator.com/item?id={id}"

_REMOTE = re.compile(r"\bremote\b", re.I)
_RESTRICTED = re.compile(
    r"remote\s*\((?:us|usa|u\.s\.|eu|uk|canada|europe|emea|us/canada|us only|north america)"
    r"[^)]*\)|remote[\s-]+(?:us|usa|eu|uk)\b(?!\s*/)|\bus[\s-]only\b|\busa[\s-]only\b",
    re.I,
)
_ROLE_HINT = re.compile(
    r"engineer|developer|programmer|devops|sre|data|ml|frontend|backend|full[\s-]?stack", re.I
)
_SALARY = re.compile(r"\$\s?(\d{2,3})\s?k\s*(?:-|–|to)\s*\$?\s?(\d{2,3})\s?k", re.I)


def find_thread(hits: list[dict[str, Any]]) -> dict[str, Any] | None:
    for hit in hits:
        if str(hit.get("title", "")).lower().startswith("ask hn: who is hiring"):
            return hit
    return None


def parse_comment(comment: dict[str, Any]) -> RawJob | None:
    text = strip_html(comment.get("text"))
    if not text:
        return None
    first = text.split("\n", 1)[0]
    if not _REMOTE.search(first) or _RESTRICTED.search(first):
        return None
    if not location_is_brazil_eligible(first):
        return None
    parts = [p.strip() for p in first.split("|")]
    company = parts[0] if parts else ""
    roles = [p for p in parts[1:] if _ROLE_HINT.search(p) and len(p) < 120]
    title = roles[0] if roles else ""
    if not title or not is_dev_job(title):
        return None
    m = _SALARY.search(text)
    smin = float(m.group(1)) * 1000 if m else None
    smax = float(m.group(2)) * 1000 if m else None
    contract = "contractor" if re.search(r"\bcontract(?:or)?\b", fold(first)) else ""
    return RawJob(
        source="hackernews",
        source_id=str(comment["id"]),
        url=HN_URL.format(id=comment["id"]),
        title=title,
        company=re.sub(r"\s*\(.*?\)\s*", " ", company).strip(),
        description=text,
        posted_at=parse_date(comment.get("created_at")),
        location=first,
        workplace_hint="remote",
        contract_hint=contract,
        salary_min=smin,
        salary_max=smax,
        salary_currency="USD" if m else None,
        salary_period="year" if m else None,
        brazil_eligible=True,
        origin_hint=Origin.FOREIGN,
    )


class HackerNewsSource(Source):
    name = "hackernews"
    homepage = "https://news.ycombinator.com"

    async def fetch(self) -> list[RawJob]:
        search = await self.http.get_json(SEARCH)
        thread = find_thread(list(search.get("hits") or []))
        if thread is None:
            raise RuntimeError("no 'Who is hiring?' thread found")
        item = await self.http.get_json(ITEM.format(id=thread["objectID"]))
        out: list[RawJob] = []
        for comment in item.get("children") or []:
            raw = parse_comment(comment)
            if raw is not None:
                out.append(raw)
        return out
