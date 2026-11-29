"""Leads: Brazilian companies with continuous demand, never written inside the repo."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from radar.analysis.leads import REPO_ROOT, find_leads, render, write_leads
from radar.models import Job, Origin

TODAY = date(2026, 11, 29)


def job(i: int, company: str, age_days: int, origin: Origin = Origin.BR, uf: str = "") -> Job:
    return Job(
        id=f"j{i}",
        sources=["lever"],
        urls={"lever": f"https://x/{i}"},
        url=f"https://x/{i}",
        title=f"Dev {i}",
        company=company,
        first_seen=TODAY - timedelta(days=age_days),
        origin=origin,
        state=uf,
        techs=["Python"],
    )


JOBS = [
    *[job(i, "Acme", 20) for i in range(3)],
    *[job(10 + i, "Nova", 2) for i in range(5)],  # many jobs, but new
    *[job(20 + i, "Gringa", 30, Origin.FOREIGN) for i in range(4)],
    *[job(30 + i, "Jobgether", 30) for i in range(4)],
    *[job(40 + i, "Cuiaba Tech", 15, uf="MT") for i in range(3)],
    job(50, "Pequena", 30),
]


def test_find_leads_rules() -> None:
    leads = find_leads(JOBS, {}, TODAY, aggregators=["jobgether"])
    assert [lead.company for lead in leads] == ["Acme", "Cuiaba Tech"]
    assert leads[0].weeks_open == 2 and leads[0].techs == ["Python"]


def test_held_state_comes_first_with_its_note() -> None:
    leads = find_leads(JOBS, {}, TODAY, aggregators=["jobgether"])
    text = render(leads, TODAY, "MT", "needs OK")
    assert text.index("Cuiaba Tech") < text.index("## Acme")
    assert "## Cuiaba Tech — **needs OK**" in text


def test_refuses_to_write_inside_the_repo(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="inside the repository"):
        write_leads(tmp_path, REPO_ROOT / "leads.md", TODAY)
    assert write_leads(tmp_path, tmp_path / "out" / "leads.md", TODAY) == 0
