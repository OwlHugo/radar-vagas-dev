"""GeekHunter collector against a trimmed real listing page and job page (Nov/2026)."""

from __future__ import annotations

import respx

from radar.net import Http
from radar.normalize import normalize
from radar.sources.base import RunContext
from radar.sources.geekhunter import GeekHunterSource, contract_hint, list_items
from tests.conftest import TODAY, fixture_text

JOB_URL = (
    "https://www.geekhunter.com/pt/locaweb/jobs/bling---desenvolvedor-pleno---golang---remoto-1"
)


def test_listing_page_items() -> None:
    items = list_items(fixture_text("geekhunter_list.html"))
    assert len(items) == 25
    assert (JOB_URL, "Bling | Desenvolvedor Pleno | Golang | Remoto") in items


@respx.mock
async def test_geekhunter_fetch_only_dev_job_pages(http: Http) -> None:
    respx.get("https://www.geekhunter.com/pt/vagas?page=1").respond(
        text=fixture_text("geekhunter_list.html")
    )
    respx.get("https://www.geekhunter.com/pt/vagas?page=2").respond(text="<html></html>")
    job_route = respx.get(JOB_URL).respond(text=fixture_text("geekhunter_job.html"))
    other = respx.get(url__regex=r"https://www\.geekhunter\.com/pt/.+/jobs/.+").respond(404)
    raws = await GeekHunterSource(http, RunContext(today=TODAY, state={})).fetch()
    assert job_route.called
    # "ADVOGADO(A) JÚNIOR", "ASSISTENTE ADMINISTRATIVO"... are never requested
    asked = {str(c.request.url) for c in other.calls}
    assert not any("advogado" in u or "assistente-administrativo" in u for u in asked)
    (raw,) = [r for r in raws if r.url == JOB_URL]
    assert raw.company == "LWSA"
    assert raw.brazil_eligible is True
    job = normalize(raw, TODAY)
    assert job is not None
    assert job.workplace.value == "remote"
    assert job.level.value == "mid"
    assert {"Go", "PHP"} <= set(job.techs)


def test_employment_types_map_to_brazilian_contracts() -> None:
    assert contract_hint(["FULL_TIME"]) == "CLT"
    assert contract_hint(["CONTRACTOR"]) == "PJ"
    assert contract_hint(["FULL_TIME", "CONTRACTOR"]) == "CLT ou PJ"
    assert contract_hint(["INTERN"]) == "estágio"
