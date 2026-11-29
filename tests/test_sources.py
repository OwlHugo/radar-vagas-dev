"""Each collector against recorded (trimmed) real responses, HTTP mocked with respx."""

from __future__ import annotations

import re

import httpx
import respx

from radar.models import Origin, RawJob
from radar.net import Http
from radar.normalize import normalize
from radar.sources.adzuna import AdzunaSource
from radar.sources.ashby import AshbySource
from radar.sources.base import RunContext
from radar.sources.github_issues import GithubIssuesSource, split_title
from radar.sources.greenhouse import GreenhouseSource
from radar.sources.gupy import GupySource
from radar.sources.hackernews import HackerNewsSource
from radar.sources.himalayas import HimalayasSource
from radar.sources.inhire import InhireSource, enrich
from radar.sources.jooble import JoobleSource
from radar.sources.lever import LeverSource
from radar.sources.programathor import ProgramathorSource, parse_detail
from radar.sources.recrutei import RecruteiSource, extract_vacancy, parse_vacancy
from radar.sources.remotar import RemotarSource
from radar.sources.remoteok import RemoteOkSource
from radar.sources.remotive import RemotiveSource
from radar.sources.vagas123 import Vagas123Source, parse_markdown
from tests.conftest import TODAY, fixture_json, fixture_text


def by_title(raws: list[RawJob]) -> dict[str, RawJob]:
    return {r.title.strip(): r for r in raws}


@respx.mock
async def test_gupy(http: Http, ctx: RunContext) -> None:
    respx.get(url__startswith="https://portal.gupy.io/api/job-search/jobs").respond(
        json=fixture_json("gupy_search.json")
    )
    raws = await GupySource(http, ctx).fetch()
    assert len(raws) == 4  # same 4 ids for every term/workplace: deduplicated by id
    jobs = by_title(raws)
    assert jobs["Desenvolvedor(a) Fullstack Sênior"].contract_hint == "clt"
    assert all(r.brazil_eligible and r.origin_hint == Origin.BR for r in raws)


@respx.mock
async def test_remotar(http: Http, ctx: RunContext) -> None:
    respx.get(url__startswith="https://api.remotar.com.br/jobs").respond(
        json=fixture_json("remotar_jobs.json")
    )
    raws = await RemotarSource(http, ctx).fetch()
    assert len(raws) == 3
    job = normalize(by_title(raws)["Analista de Testes Automatizados - Senior"], TODAY)
    assert job is not None
    assert (job.workplace.value, job.contract.value, job.level.value) == ("remote", "clt", "senior")
    assert job.url.startswith("https://www.geekhunter.com/")  # externalLink is the original


@respx.mock
async def test_recrutei_window_and_state(http: Http) -> None:
    page = fixture_text("recrutei_vacancy.html")
    ctx = RunContext(today=TODAY, state={"recrutei_max_id": 167118})
    src = RecruteiSource(http, ctx)
    src.back = src.ahead = 3
    low, high = src.window()
    assert low < 167118 < high
    respx.get("https://jobs.recrutei.com.br/x/vacancy/167118").respond(text=page)
    respx.get(url__regex=r"https://jobs\.recrutei\.com\.br/x/vacancy/\d+").respond(404)
    raws = await src.fetch()
    assert [r.source_id for r in raws] == ["167118"]
    assert ctx.state["recrutei_max_id"] == 167118
    job = normalize(raws[0], TODAY)
    assert job is not None
    assert job.workplace.value == "hybrid"  # remote code 3 = "<city> e Híbrido"
    assert job.contract.value == "clt"
    assert (job.city, job.state) == ("Brasília", "DF")
    assert {"Java", "Angular"} <= set(job.techs)


def test_recrutei_closed_page_is_ignored() -> None:
    page = fixture_text("recrutei_vacancy.html").replace('"error": false', '"error": true')
    assert extract_vacancy(page) is None
    vacancy = extract_vacancy(fixture_text("recrutei_vacancy.html"))
    assert vacancy is not None
    assert parse_vacancy(vacancy).company


@respx.mock
async def test_vagas123_uses_markdown_fields(http: Http, ctx: RunContext) -> None:
    respx.get(url__startswith="https://www.123vagas.com.br/api/jobs/search").respond(
        json=fixture_json("vagas123_search.json")
    )
    md = fixture_text("vagas123_job.md")
    respx.get(url__regex=r".*\.md$").respond(text=md)
    raws = await Vagas123Source(http, ctx).fetch()
    assert len(raws) == 5
    fields, desc = parse_markdown(md)
    assert fields["contrato"] == "CLT"
    assert "Python" in desc
    first = by_title(raws)["Desenvolvedor Python Sênior / Backend Engineer_100% Remoto"]
    job = normalize(first, TODAY)
    assert job is not None
    # the list says "remote" but the text asks for "modelo híbrido": the text wins
    assert job.workplace.value == "hybrid"
    assert job.techs == ["Python"]
    assert job.contract.value == "clt"


@respx.mock
async def test_himalayas(http: Http, ctx: RunContext) -> None:
    respx.get(url__startswith="https://himalayas.app/jobs/api/search").respond(
        json=fixture_json("himalayas_search.json")
    )
    raws = await HimalayasSource(http, ctx).fetch()
    titles = {r.title for r in raws}
    assert "Senior React Full-stack Developer" in titles  # restrictions include Brazil
    assert "Ubuntu Software Engineer" in titles  # no restriction = worldwide
    assert all(r.url.startswith("https://himalayas.app/") for r in raws)  # applicationLink


@respx.mock
async def test_remoteok_filters_location_and_non_tech(http: Http, ctx: RunContext) -> None:
    respx.get("https://remoteok.com/api").respond(json=fixture_json("remoteok_api.json"))
    raws = await RemoteOkSource(http, ctx).fetch()
    assert raws, "expected the LATAM postings"
    assert all(r.location == "Latin America" for r in raws)
    assert all(r.url.lower().startswith("https://remoteok.com/") for r in raws)


@respx.mock
async def test_remotive(http: Http, ctx: RunContext) -> None:
    respx.get(url__startswith="https://remotive.com/api/remote-jobs").respond(
        json=fixture_json("remotive_jobs.json")
    )
    raws = await RemotiveSource(http, ctx).fetch()
    titles = by_title(raws)
    assert "WordPress Theme & Plugin Developer" in titles  # Americas/LATAM
    assert "Content Reviewer - United States" not in titles
    wp = titles["WordPress Theme & Plugin Developer"]
    assert (wp.salary_min, wp.salary_max, wp.salary_currency) == (57000, 67000, "USD")


@respx.mock
async def test_hackernews(http: Http, ctx: RunContext) -> None:
    respx.get(url__startswith="https://hn.algolia.com/api/v1/search_by_date").respond(
        json=fixture_json("hn_search.json")
    )
    respx.get(url__regex=r"https://hn\.algolia\.com/api/v1/items/\d+").respond(
        json=fixture_json("hn_item.json")
    )
    raws = await HackerNewsSource(http, ctx).fetch()
    companies = {r.company for r in raws}
    assert "Simple Analytics" in companies  # REMOTE (worldwide, any timezone)
    assert "Synteq" not in companies  # REMOTE (US)
    assert "Juro" not in companies  # REMOTE (UK)
    assert all(r.url.startswith("https://news.ycombinator.com/item?id=") for r in raws)


def test_github_title_split() -> None:
    assert split_title("[Remote] Product Engineer na JotPsych") == ("Product Engineer", "JotPsych")
    title, company = split_title(
        "[Remoto] Desenvolvedor(a) Backend Pleno - White Label e Plataforma - Mimix AI"
    )
    assert company == "Mimix AI"
    assert title.startswith("Desenvolvedor(a) Backend Pleno")


@respx.mock
async def test_github_issues(http: Http, ctx: RunContext) -> None:
    respx.get(url__regex=r"https://api\.github\.com/repos/.+/issues").respond(
        json=fixture_json("github_issues.json")
    )
    raws = await GithubIssuesSource(http, ctx).fetch()
    assert raws
    job = normalize(next(r for r in raws if r.company == "MKdigital"), TODAY)
    assert job is not None
    assert (job.contract.value, job.level.value, job.workplace.value) == ("pj", "junior", "remote")
    assert {"Python", "FastAPI"} <= set(job.techs)


@respx.mock
async def test_programathor(http: Http, ctx: RunContext) -> None:
    respx.get(url__regex=r"https://programathor\.com\.br/jobs/\d+.*").respond(
        text=fixture_text("programathor_job.html")
    )
    respx.get("https://programathor.com.br/jobs-city/remoto").respond(
        text=fixture_text("programathor_list.html")
    )
    respx.get(url__regex=r"https://programathor\.com\.br/jobs.*").respond(
        text="<html><body></body></html>"
    )
    raws = await ProgramathorSource(http, ctx).fetch()
    assert len(raws) == 5  # "AI Trainer (Life Sciences)" is not a dev job
    first = by_title(raws)["Desenvolvedor Back-End Senior (AI Engineer)"]
    assert str(first.posted_at) == "2026-07-25"
    job = normalize(first, TODAY)
    assert job is not None
    assert (job.workplace.value, job.contract.value) == ("remote", "pj")
    assert "Python" in job.techs


def test_programathor_salary_regex() -> None:
    page = "<html><body><span>Salário: R$ 8.000 a R$ 12.000</span></body></html>"
    page = page.replace(
        "<body>",
        '<head><script type="application/ld+json">'
        '{"@type": "JobPosting", "title": "x"}</script></head><body>',
    )
    assert parse_detail(page)["_salary"] == [8000.0, 12000.0]


@respx.mock
async def test_greenhouse(http: Http) -> None:
    ctx = RunContext(
        today=TODAY,
        config={"companies": {"greenhouse": [{"slug": "vtex", "name": "VTEX", "origin": "br"}]}},
    )
    respx.get(url__startswith="https://boards-api.greenhouse.io/v1/boards/vtex/jobs").respond(
        json=fixture_json("greenhouse_vtex.json")
    )
    raws = await GreenhouseSource(http, ctx).fetch()
    titles = {r.title for r in raws}
    assert "Associate Field Software Engineer" in titles
    assert "Commerce Engineer EMEA-APAC" not in titles  # Barcelona
    assert "Commercial Contracts Specialist - Legal Ops" not in titles  # not dev
    assert all(r.origin_hint == Origin.BR for r in raws)


@respx.mock
async def test_lever(http: Http) -> None:
    ctx = RunContext(
        today=TODAY, config={"companies": {"lever": [{"slug": "ciandt", "origin": "br"}]}}
    )
    respx.get(url__startswith="https://api.lever.co/v0/postings/ciandt").respond(
        json=fixture_json("lever_ciandt.json")
    )
    raws = await LeverSource(http, ctx).fetch()
    titles = {r.title for r in raws}
    assert any("Sr Java Backend Developer" in t for t in titles)
    assert not any("London" in r.location for r in raws)
    assert all(r.workplace_hint == "remote" for r in raws)


@respx.mock
async def test_ashby(http: Http) -> None:
    ctx = RunContext(
        today=TODAY, config={"companies": {"ashby": [{"slug": "supabase", "origin": "foreign"}]}}
    )
    respx.get(url__startswith="https://api.ashbyhq.com/posting-api/job-board/supabase").respond(
        json=fixture_json("ashby_supabase.json")
    )
    raws = await AshbySource(http, ctx).fetch()
    assert [r.title for r in raws] == ["AI Platform Engineer"]  # Remote, Global
    assert raws[0].origin_hint == Origin.FOREIGN


@respx.mock
async def test_ats_one_board_failing_does_not_fail_source(http: Http) -> None:
    ctx = RunContext(
        today=TODAY,
        config={"companies": {"ashby": [{"slug": "supabase"}, {"slug": "gone-company"}]}},
    )
    respx.get(url__startswith="https://api.ashbyhq.com/posting-api/job-board/supabase").respond(
        json=fixture_json("ashby_supabase.json")
    )
    respx.get(url__startswith="https://api.ashbyhq.com/posting-api/job-board/gone").respond(404)
    raws = await AshbySource(http, ctx).fetch()
    assert len(raws) == 1


@respx.mock
async def test_inhire_tenant_listing(http: Http) -> None:
    ctx = RunContext(today=TODAY, config={"companies": {"inhire": [{"slug": "dock"}]}})
    respx.get("https://api.inhire.app/job-posts/public/pages").respond(
        json=fixture_json("inhire_list.json")
    )
    job = fixture_json("inhire_job.json")
    respx.get(url__regex=r"https://api\.inhire\.app/job-posts/public/pages/.+").respond(
        json={**job, "displayName": "Analista de Dados Pleno"}
    )
    raws = await InhireSource(http, ctx).fetch()
    # only dev titles get their detail fetched: "Analista de Dados Pleno", "Analytics Engineer"
    assert len(raws) == 2
    assert raws[0].url.startswith("https://dock.inhire.app/vagas/")


@respx.mock
async def test_inhire_enrich_drops_closed_and_fills_fields(http: Http) -> None:
    job = fixture_json("inhire_job.json")
    url_open = f"https://dock.inhire.app/vagas/{job['jobId']}/software-engineer-junior"
    url_closed = "https://dock.inhire.app/vagas/00000000-0000-0000-0000-000000000000/x"
    respx.get(f"https://api.inhire.app/job-posts/public/pages/{job['jobId']}").respond(json=job)
    respx.get(
        "https://api.inhire.app/job-posts/public/pages/00000000-0000-0000-0000-000000000000"
    ).respond(json={**job, "status": "closed"})
    raws = [
        RawJob(source="vagas123", source_id="1", url=url_open, title="Software Engineer Junior"),
        RawJob(source="vagas123", source_id="2", url=url_closed, title="Dev"),
    ]
    out = await enrich(http, raws)
    assert [r.source_id for r in out] == ["1"]
    assert out[0].workplace_hint == "Hybrid"


@respx.mock
async def test_adzuna_off_without_key_and_parses_fixture(http: Http, ctx: RunContext) -> None:
    assert AdzunaSource(http, ctx).missing_env() == ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]
    keyed = RunContext(today=TODAY, env={"ADZUNA_APP_ID": "id", "ADZUNA_APP_KEY": "key"})
    route = respx.get(url__regex=r"https://api\.adzuna\.com/v1/api/jobs/br/search/\d+").respond(
        json=fixture_json("adzuna_search.json")
    )
    raws = await AdzunaSource(http, keyed).fetch()
    assert route.called
    assert "app_key=key" in str(route.calls[0].request.url)
    job = normalize(by_title(raws)["Desenvolvedor Python Pleno"], TODAY)
    assert job is not None
    assert (job.contract.value, job.salary_period, job.salary_currency) == ("clt", "year", "BRL")
    assert normalize(by_title(raws)["Gerente Comercial"], TODAY) is None


@respx.mock
async def test_jooble_off_without_key_and_parses_fixture(http: Http, ctx: RunContext) -> None:
    assert JoobleSource(http, ctx).missing_env() == ["JOOBLE_KEY"]
    keyed = RunContext(today=TODAY, env={"JOOBLE_KEY": "k"})
    respx.post("https://br.jooble.org/api/k").respond(json=fixture_json("jooble_search.json"))
    raws = await JoobleSource(http, keyed).fetch()
    job = normalize(by_title(raws)["Desenvolvedor Front-end React Sênior - Remoto"], TODAY)
    assert job is not None
    assert (job.workplace.value, job.contract.value, job.level.value) == ("remote", "pj", "senior")
    assert (job.salary_min, job.salary_max) == (12000, 15000)


@respx.mock
async def test_http_retries_on_429_with_retry_after(http: Http) -> None:
    route = respx.get("https://example.test/x")
    route.side_effect = [
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(200, json={"ok": True}),
    ]
    assert await http.get_json("https://example.test/x") == {"ok": True}
    assert route.call_count == 2


def test_fixtures_hold_no_full_job_text() -> None:
    """Fixtures are trimmed: no description longer than ~400 chars is stored in the repo."""
    for name in ("gupy_search.json", "remotar_jobs.json", "greenhouse_vtex.json"):
        text = fixture_text(name)
        for m in re.finditer(r'"(?:description|content)": "((?:[^"\\]|\\.)*)"', text):
            assert len(m.group(1)) < 900, name
