"""Jooble REST API (Brazil). Off unless JOOBLE_KEY is set.

Docs: https://jooble.org/api/about — POST https://br.jooble.org/api/<key>
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

API = "https://br.jooble.org/api/{key}"
TERMS = ("desenvolvedor", "programador", "engenheiro de software", "devops", "analista de dados")
_MONEY = re.compile(r"R\$\s*([\d.]+)")


def parse_salary(text: str) -> tuple[float | None, float | None]:
    values = [float(v.replace(".", "")) for v in _MONEY.findall(text or "")]
    if not values:
        return None, None
    return min(values), max(values)


def parse_item(item: dict[str, Any]) -> RawJob:
    smin, smax = parse_salary(str(item.get("salary") or ""))
    return RawJob(
        source="jooble",
        source_id=str(item.get("id")),
        url=str(item.get("link") or ""),
        title=strip_html(item.get("title")),
        company=str(item.get("company") or ""),
        description=strip_html(item.get("snippet")),
        posted_at=parse_date(item.get("updated")),
        location=str(item.get("location") or ""),
        country="BR",
        workplace_hint=f"{item.get('title') or ''} {item.get('location') or ''}",
        contract_hint=str(item.get("type") or ""),
        salary_min=smin,
        salary_max=smax,
        salary_currency="BRL" if (smin or smax) else None,
        salary_period="month" if (smin or smax) else None,
        brazil_eligible=True,
        origin_hint=Origin.UNKNOWN,
    )


class JoobleSource(Source):
    name = "jooble"
    homepage = "https://br.jooble.org"
    attribution = "Jooble"
    required_env = ("JOOBLE_KEY",)

    async def _term(self, term: str) -> list[dict[str, Any]]:
        resp = await self.http.request(
            "POST",
            API.format(key=self.ctx.env["JOOBLE_KEY"]),
            json={"keywords": term, "location": "Brasil", "page": 1},
        )
        resp.raise_for_status()
        return list(resp.json().get("jobs") or [])

    async def fetch(self) -> list[RawJob]:
        seen: dict[str, RawJob] = {}
        for batch in await asyncio.gather(*(self._term(t) for t in TERMS)):
            for item in batch:
                seen.setdefault(str(item.get("id")), parse_item(item))
        return list(seen.values())
