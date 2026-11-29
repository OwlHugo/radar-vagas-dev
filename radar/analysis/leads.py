"""Companies with continuous demand: many open dev jobs, open for weeks.

Generic analysis (who keeps hiring). The generated file is meant for private use and is
never written inside the repository by default (``write_leads`` refuses paths in it).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from radar.analysis.companies import is_aggregator, load_aggregators, streaks
from radar.analysis.trends import load_weeks
from radar.models import Job, Origin

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Lead:
    company: str
    jobs: list[Job] = field(default_factory=list)
    weeks_open: int = 0
    states: set[str] = field(default_factory=set)

    @property
    def techs(self) -> list[str]:
        count: dict[str, int] = defaultdict(int)
        for j in self.jobs:
            for t in j.techs:
                count[t] += 1
        return [t for t, _ in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))]


def weeks_since(job: Job, today: date) -> int:
    start = min(d for d in (job.posted_at, job.first_seen) if d is not None)
    return max(0, (today - start).days) // 7


def find_leads(
    jobs: list[Job],
    weeks: dict[str, dict[str, object]],
    today: date,
    min_jobs: int = 3,
    min_weeks: int = 2,
    aggregators: list[str] | None = None,
) -> list[Lead]:
    """Brazilian companies (not aggregators/agencies) with >= min_jobs open jobs and demand
    open for >= min_weeks: the oldest job is that old, or the company had jobs in that many
    weeks in a row."""
    terms = load_aggregators() if aggregators is None else aggregators
    runs = streaks(weeks)
    by_company: dict[str, Lead] = {}
    for j in jobs:
        if j.origin != Origin.BR or not j.company or is_aggregator(j.company, terms):
            continue
        lead = by_company.setdefault(j.company, Lead(j.company))
        lead.jobs.append(j)
        if j.state:
            lead.states.add(j.state)
    out = []
    for lead in by_company.values():
        oldest = max(weeks_since(j, today) for j in lead.jobs)
        lead.weeks_open = max(oldest, runs.get(lead.company, 0))
        if len(lead.jobs) >= min_jobs and lead.weeks_open >= min_weeks:
            out.append(lead)
    return sorted(out, key=lambda lead: (-len(lead.jobs), -lead.weeks_open, lead.company))


def render(leads: list[Lead], today: date, hold_state: str = "", hold_note: str = "") -> str:
    held = [lead for lead in leads if hold_state and hold_state in lead.states]
    rest = [lead for lead in leads if lead not in held]
    lines = [
        f"# Empresas com demanda contínua — {today.isoformat()}",
        "",
        f"{len(leads)} empresas brasileiras com várias vagas de dev abertas há semanas.",
        "",
    ]

    def block(lead: Lead, note: str = "") -> None:
        suffix = f" — **{note}**" if note else ""
        lines.append(f"## {lead.company}{suffix}")
        lines.append(
            f"- vagas: {len(lead.jobs)} · semanas abertas: {lead.weeks_open}"
            f" · estados: {', '.join(sorted(lead.states)) or '—'}"
        )
        lines.append(f"- tecnologias: {', '.join(lead.techs[:12]) or '—'}")
        for j in lead.jobs[:10]:
            title = j.title.replace("[", "(").replace("]", ")")
            lines.append(f"  - [{title}]({j.url})")
        if len(lead.jobs) > 10:
            lines.append(f"  - … e mais {len(lead.jobs) - 10}")
        lines.append("")

    if held:
        lines += [f"# {hold_state}: {hold_note}", ""]
        for lead in held:
            block(lead, hold_note)
        lines += ["# Demais empresas", ""]
    elif hold_state:
        lines += [f"_{hold_state} ({hold_note}): nenhuma empresa nesta lista._", ""]
    for lead in rest:
        block(lead)
    return "\n".join(lines)


def write_leads(
    data_dir: Path,
    out: Path,
    today: date,
    min_jobs: int = 3,
    min_weeks: int = 2,
    hold_state: str = "",
    hold_note: str = "",
) -> int:
    from radar.analysis.publish import load_jobs

    target = out.expanduser().resolve()
    if target.is_relative_to(REPO_ROOT):
        raise ValueError(f"refusing to write leads inside the repository: {target}")
    leads = find_leads(
        load_jobs(data_dir), load_weeks(data_dir / "history"), today, min_jobs, min_weeks
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(leads, today, hold_state, hold_note), encoding="utf-8")
    return len(leads)
