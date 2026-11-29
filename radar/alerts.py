"""Job alerts: one GitHub issue and one RSS feed per profile in ``config/alerts.yaml``."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import httpx
import yaml

from radar.models import Job

ISSUE_PREFIX = "Vagas novas: "


@dataclass
class Profile:
    slug: str
    name: str
    titles: list[re.Pattern[str]]
    workplace: list[str] = field(default_factory=list)

    def matches(self, job: Job) -> bool:
        if self.workplace and job.workplace.value not in self.workplace:
            return False
        return any(p.search(job.title) for p in self.titles)


def load_profiles(path: Path) -> list[Profile]:
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [
        Profile(
            slug=str(p["slug"]),
            name=str(p.get("name") or p["slug"]),
            titles=[re.compile(str(t), re.IGNORECASE) for t in p.get("titles") or []],
            workplace=[str(w) for w in p.get("workplace") or []],
        )
        for p in data.get("profiles") or []
    ]


def salary_text(job: Job) -> str:
    if not (job.salary_min or job.salary_max) or not job.salary_currency:
        return ""
    vals = [f"{v:,.0f}".replace(",", ".") for v in (job.salary_min, job.salary_max) if v]
    per = {"month": "/mês", "year": "/ano", "hour": "/hora"}.get(job.salary_period or "", "")
    return f"{job.salary_currency} {'–'.join(vals)}{per}"


def select(jobs: list[Job], profile: Profile) -> list[Job]:
    """Matching jobs, newest first."""
    hits = [j for j in jobs if profile.matches(j)]
    return sorted(hits, key=lambda j: (j.first_seen, j.posted_at or j.first_seen), reverse=True)


def issue_body(profile: Profile, jobs: list[Job], today: date, new_days: int = 7) -> str:
    since = today - timedelta(days=new_days)
    new = [j for j in jobs if j.first_seen > since]
    lines = [
        f"Perfil **{profile.name}** — atualizado em {today.isoformat()} pela coleta semanal.",
        f"{len(new)} vagas novas nos últimos {new_days} dias, {len(jobs)} abertas no total.",
        "",
        "| nova | título | empresa | salário | link |",
        "|---|---|---|---|---|",
    ]
    for j in jobs:
        title = j.title.replace("|", "/")
        company = j.company.replace("|", "/")
        flag = "🆕" if j.first_seen > since else ""
        lines.append(f"| {flag} | {title} | {company} | {salary_text(j)} | [abrir]({j.url}) |")
    if not jobs:
        lines.append("| | nenhuma vaga casou com o perfil nesta semana | | | |")
    lines += ["", "_Perfil e regras em `config/alerts.yaml`._"]
    return "\n".join(lines) + "\n"


def rss(profile: Profile, jobs: list[Job], site_url: str) -> str:
    items = []
    for j in jobs:
        when = datetime.combine(j.first_seen, time(9), tzinfo=UTC)
        desc = " · ".join(x for x in (j.company, salary_text(j), j.workplace.value) if x)
        items.append(
            "<item>"
            f"<title>{escape(j.title)} — {escape(j.company)}</title>"
            f"<link>{escape(j.url)}</link>"
            f'<guid isPermaLink="false">{escape(j.id)}</guid>'
            f"<pubDate>{format_datetime(when)}</pubDate>"
            f"<description>{escape(desc)}</description>"
            "</item>"
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
        f"<title>Radar de vagas dev — {escape(profile.name)}</title>"
        f"<link>{escape(site_url)}</link>"
        f"<description>Vagas que casam com o perfil {escape(profile.name)}</description>"
        + "".join(items)
        + "</channel></rss>\n"
    )


def write_feeds(root: Path, jobs: list[Job], out_dir: Path, site_url: str = "") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for profile in load_profiles(root / "config" / "alerts.yaml"):
        path = out_dir / f"{profile.slug}.xml"
        path.write_text(rss(profile, select(jobs, profile), site_url), encoding="utf-8")
        written.append(path)
    return written


def upsert_issue(client: httpx.Client, repo: str, title: str, body: str) -> tuple[str, int]:
    """Create the issue with this exact title, or edit the open/closed one that has it."""
    api = f"https://api.github.com/repos/{repo}/issues"
    found: dict[str, Any] | None = None
    page = 1
    while found is None:
        resp = client.get(api, params={"state": "all", "per_page": 100, "page": page})
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        found = next(
            (i for i in batch if i.get("title") == title and "pull_request" not in i), None
        )
        page += 1
    if found is None:
        resp = client.post(api, json={"title": title, "body": body})
        resp.raise_for_status()
        return "created", int(resp.json()["number"])
    resp = client.patch(f"{api}/{found['number']}", json={"body": body, "state": "open"})
    resp.raise_for_status()
    return "updated", int(found["number"])


def run_alerts(
    root: Path, jobs: list[Job], today: date, repo: str | None, token: str | None
) -> list[str]:
    out = []
    profiles = load_profiles(root / "config" / "alerts.yaml")
    client = None
    if repo and token:
        client = httpx.Client(
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "radar-vagas-dev",
            },
            timeout=30,
        )
    try:
        for profile in profiles:
            hits = select(jobs, profile)
            title = ISSUE_PREFIX + profile.name
            if client is None or repo is None:
                out.append(
                    f"{profile.slug}: {len(hits)} jobs (no GITHUB_TOKEN/REPOSITORY: no issue)"
                )
                continue
            action, number = upsert_issue(client, repo, title, issue_body(profile, hits, today))
            out.append(f"{profile.slug}: {len(hits)} jobs, issue #{number} {action}")
    finally:
        if client is not None:
            client.close()
    return out
