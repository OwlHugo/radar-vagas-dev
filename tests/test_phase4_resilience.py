"""Issue #11: slow 123Vagas, a failed source keeps its jobs of the week, aggregators."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from radar.analysis.companies import build_companies, is_aggregator, load_aggregators
from radar.collect import carry_over
from radar.models import Job
from radar.net import HOST_ATTEMPTS, HOST_TIMEOUTS, Http
from radar.sources.base import RunContext
from radar.sources.vagas123 import Vagas123Source


def _row(i: int, sources: list[str], company: str = "Acme") -> dict[str, Any]:
    return Job(
        id=f"id{i}",
        sources=sources,
        urls=dict.fromkeys(sources, f"https://x/{i}"),
        url=f"https://x/{i}",
        title=f"Dev {i}",
        company=company,
        first_seen=date(2026, 11, 23),
    ).model_dump(mode="json")


def test_failed_source_keeps_its_jobs_from_the_same_week() -> None:
    prev = {
        "generated_at": "2026-11-29T10:00:00+00:00",
        "jobs": [_row(1, ["vagas123"]), _row(2, ["lever"]), _row(3, ["vagas123", "inhire"])],
    }
    kept = carry_over(prev, {"vagas123"}, "2026-48")
    assert sorted(j.id for j in kept) == ["id1", "id3"]


def test_carry_over_ignores_other_weeks_and_no_failures() -> None:
    prev = {"generated_at": "2026-11-20T10:00:00+00:00", "jobs": [_row(1, ["vagas123"])]}
    assert carry_over(prev, {"vagas123"}, "2026-48") == []
    prev["generated_at"] = "2026-11-29T10:00:00+00:00"
    assert carry_over(prev, set(), "2026-48") == []
    assert carry_over({}, {"vagas123"}, "2026-48") == []


def test_123vagas_is_given_more_time_and_attempts() -> None:
    assert HOST_TIMEOUTS["www.123vagas.com.br"] >= 60
    assert HOST_ATTEMPTS["www.123vagas.com.br"] >= 4


async def test_123vagas_survives_one_timeout_and_retries() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"jobs": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        http = Http(client, attempts=1, rate_limit=False)
        src = Vagas123Source(http, RunContext(today=date(2026, 11, 29)))
        assert await src._search("python") == []
    assert calls["n"] == 2


def test_aggregators_are_out_of_the_ranking() -> None:
    terms = load_aggregators()
    assert is_aggregator("Jobgether", terms)
    assert not is_aggregator("Nubank", terms)
    jobs = [Job(**_row(i, ["lever"], "Jobgether")) for i in range(5)]
    jobs += [Job(**_row(9, ["lever"], "Nubank"))]
    out = build_companies(jobs, {}, aggregators=terms)
    assert [c["company"] for c in out["by_open"]] == ["Nubank"]
    assert out["aggregators_excluded"] == {"Jobgether": 5}
