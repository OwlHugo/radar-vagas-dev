"""123Vagas public search API (``/api/jobs/search``, documented in their llms.txt).

The list labels (``workModel``) are not always right, so for dev titles we also read the
per-job Markdown page the site publishes for agents, whose description lets the text rules
correct the work model and find technologies.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from radar.classify import is_dev_job
from radar.models import Origin, RawJob
from radar.sources.base import DEV_TERMS_PT, Source, parse_date

API = "https://www.123vagas.com.br/api/jobs/search"
MAX_DETAILS = 400
_FIELD = re.compile(r"^\*\*(?P<k>[^*:]+):\*\*\s*(?P<v>.+)$", re.M)
_LEVELS = {"entry": "junior", "mid": "pleno", "senior": "senior", "lead": "lead"}


def parse_markdown(md: str) -> tuple[dict[str, str], str]:
    fields = {m.group("k").strip().lower(): m.group("v").strip() for m in _FIELD.finditer(md)}
    desc = md.split("## Descrição", 1)[1] if "## Descrição" in md else ""
    desc = desc.split("**Página original:**", 1)[0]
    return fields, desc.strip()


def parse_item(item: dict[str, Any], md: str | None = None) -> RawJob:
    fields, desc = parse_markdown(md) if md else ({}, "")
    salary = item.get("salary")
    smin = float(salary) if salary not in (None, "", "0.00") else None
    workplace = f"{item.get('workModel') or ''} {fields.get('modalidade', '')}"
    contract = f"{item.get('employmentType') or ''} {fields.get('contrato', '')}"
    return RawJob(
        source="vagas123",
        source_id=str(item["id"]),
        url=str(item.get("url") or ""),
        title=str(item.get("title") or ""),
        company=str(item.get("company") or ""),
        description=desc,
        posted_at=parse_date(item.get("postedAt") or fields.get("publicada em")),
        location=str(item.get("location") or ""),
        country="BR",
        workplace_hint=workplace,
        contract_hint=contract,
        level_hint=_LEVELS.get(str(item.get("experienceLevel") or ""), ""),
        salary_min=smin,
        salary_max=None,
        salary_currency=(item.get("salaryCurrency") or "BRL") if smin else None,
        salary_period="month" if smin else None,
        brazil_eligible=True,
        origin_hint=Origin.BR,
    )


class Vagas123Source(Source):
    name = "vagas123"
    homepage = "https://www.123vagas.com.br"

    async def _search(self, term: str) -> list[dict[str, Any]]:
        data = await self.http.get_json(API, params={"q": term, "limit": 50})
        return list(data.get("jobs") or [])

    async def _searches(self) -> list[list[dict[str, Any]]]:
        """Every search term; one slow term is dropped, all of them failing is a failure."""
        results = await asyncio.gather(
            *(self._search(t) for t in DEV_TERMS_PT), return_exceptions=True
        )
        batches = [r for r in results if not isinstance(r, BaseException)]
        if not batches:
            first = next(r for r in results if isinstance(r, BaseException))
            raise first
        return batches

    async def _markdown(self, item: dict[str, Any]) -> str | None:
        url = item.get("markdownUrl")
        if not url:
            return None
        resp = await self.http.get(str(url))
        return resp.text if resp.status_code == 200 else None

    async def fetch(self) -> list[RawJob]:
        items: dict[str, dict[str, Any]] = {}
        for batch in await self._searches():
            for item in batch:
                if is_dev_job(str(item.get("title") or "")):
                    items.setdefault(str(item["id"]), item)
        chosen = sorted(items.values(), key=lambda i: str(i.get("postedAt")), reverse=True)
        detail_items = chosen[:MAX_DETAILS]
        mds = await asyncio.gather(
            *(self._markdown(i) for i in detail_items), return_exceptions=True
        )
        out = [
            parse_item(i, md if isinstance(md, str) else None)
            for i, md in zip(detail_items, mds, strict=True)
        ]
        out.extend(parse_item(i) for i in chosen[MAX_DETAILS:])
        return out
