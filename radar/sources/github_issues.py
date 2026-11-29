"""Open issues of Brazilian community job repositories on GitHub.

Repos: backend-br/vagas, frontendbr/vagas, react-brasil/vagas. Labels carry model, contract and
level (e.g. "Remoto", "PJ", "Pleno"). Uses GITHUB_TOKEN when present (higher rate limit).
"""

from __future__ import annotations

import asyncio
import re
from datetime import timedelta
from typing import Any

from radar.models import Origin, RawJob
from radar.sources.base import Source, parse_date, strip_html

REPOS = ("backend-br/vagas", "frontendbr/vagas", "react-brasil/vagas")
API = "https://api.github.com/repos/{repo}/issues"
MAX_AGE_DAYS = 60
_PREFIX = re.compile(r"^\s*(?:\[[^\]]*\]\s*)+")
_COMPANY_SPLIT = re.compile(r"\s+(?:na|no|at|@|em|-|–|\|)\s+(?=[^-–|@]+$)", re.I)


def split_title(title: str) -> tuple[str, str]:
    """'[Remoto] Dev Backend Pleno na Acme' -> ('Dev Backend Pleno', 'Acme')."""
    clean = _PREFIX.sub("", title).strip()
    parts = _COMPANY_SPLIT.split(clean, maxsplit=1)
    if len(parts) == 2 and 1 < len(parts[1]) < 60:
        return parts[0].strip(" -–|"), parts[1].strip(" -–|")
    return clean, ""


def parse_issue(issue: dict[str, Any], repo: str) -> RawJob | None:
    if "pull_request" in issue:
        return None
    labels = [str(lab.get("name") or "") for lab in issue.get("labels") or []]
    label_text = " ".join(labels)
    prefix = " ".join(re.findall(r"\[([^\]]*)\]", str(issue.get("title") or "")))
    title, company = split_title(str(issue.get("title") or ""))
    return RawJob(
        source="github",
        source_id=f"{repo}#{issue['number']}",
        url=str(issue.get("html_url") or ""),
        title=title,
        company=company,
        description=strip_html(str(issue.get("body") or "")),  # bodies mix markdown and HTML
        posted_at=parse_date(issue.get("created_at")),
        country="BR",
        workplace_hint=f"{label_text} {prefix}",
        contract_hint=label_text,
        level_hint=label_text.lower(),
        tags=labels,
        brazil_eligible=True,
        origin_hint=Origin.UNKNOWN,
    )


class GithubIssuesSource(Source):
    name = "github"
    homepage = "https://github.com"

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json"}
        token = self.ctx.env.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def _repo(self, repo: str) -> list[RawJob]:
        since = (self.ctx.today - timedelta(days=MAX_AGE_DAYS)).isoformat()
        out: list[RawJob] = []
        for page in range(1, 6):
            issues = await self.http.get_json(
                API.format(repo=repo),
                params={"state": "open", "per_page": 100, "page": page, "since": since},
                headers=self._headers(),
            )
            for issue in issues:
                raw = parse_issue(issue, repo)
                if raw is not None and raw.posted_at and str(raw.posted_at) >= since:
                    out.append(raw)
            if len(issues) < 100:
                break
        return out

    async def fetch(self) -> list[RawJob]:
        results = await asyncio.gather(*(self._repo(r) for r in REPOS))
        return [r for batch in results for r in batch]
