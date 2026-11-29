"""Phase 2: company aliases in dedupe (#5), page helpers (#7, #10), AI merge (#3), eval."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from radar.ai import (
    Provider,
    ai_fields,
    apply_ai,
    classify_jobs,
    job_payload,
    parse_answer,
    providers_from_env,
)
from radar.dedupe import Aliases, dedupe, load_aliases
from radar.evaluation import score
from radar.models import Contract, Level, RawJob, Workplace
from radar.normalize import normalize

TODAY = date(2026, 11, 29)
ROOT = Path(__file__).resolve().parents[1]


def raw(source: str, title: str, company: str, **kw: object) -> RawJob:
    defaults: dict[str, object] = {
        "source_id": f"{source}:{title}:{company}",
        "url": f"https://example.test/{source}/{abs(hash((title, company)))}",
        "brazil_eligible": True,
    }
    defaults.update(kw)
    return RawJob(source=source, title=title, company=company, **defaults)


# ---------------------------------------------------------------- #5 aliases
def test_alias_groups_merge_brands_of_one_employer() -> None:
    aliases = load_aliases(ROOT / "config" / "company_aliases.yaml")
    a = normalize(raw("vagas123", "Desenvolvedor PHP Pleno", "HostGator"), TODAY)
    b = normalize(raw("himalayas", "Desenvolvedor PHP Pleno", "Newfold Digital"), TODAY)
    assert a and b
    out = dedupe([a, b], aliases)
    assert len(out) == 1
    assert out[0].company == "Newfold Digital"


def test_company_that_only_adds_words_is_the_same() -> None:
    a = normalize(raw("vagas123", "Analista Desenvolvedor Java", "Stefanini"), TODAY)
    b = normalize(raw("recrutei", "Analista Desenvolvedor Java", "Stefanini Latam"), TODAY)
    assert a and b
    assert len(dedupe([a, b], Aliases())) == 1


def test_short_names_do_not_swallow_other_companies() -> None:
    a = normalize(raw("vagas123", "Desenvolvedor Java", "Inter"), TODAY)
    b = normalize(raw("vagas123", "Desenvolvedor Java", "Intera Tech"), TODAY)
    assert a and b
    assert len(dedupe([a, b], Aliases())) == 2


def test_same_text_under_two_company_names_merges() -> None:
    text = " ".join(f"palavra{i} requisito{i} detalhe{i}" for i in range(80))
    a = normalize(
        raw("vagas123", "Dev Backend Python Sênior", "Agência X", description=text), TODAY
    )
    b = normalize(
        raw("himalayas", "Dev Backend Python Sênior", "Cliente Y", description=text), TODAY
    )
    c = normalize(
        raw("himalayas", "Dev Backend Python Sênior", "Outra Z", description="outro"), TODAY
    )
    assert a and b and c
    assert len(dedupe([a, b, c], Aliases())) == 2


# ---------------------------------------------------------------- #7 / #10 page helpers
NODE = shutil.which("node")


def run_logic(expr: str) -> object:
    logic = ROOT / "radar" / "site_template" / "logic.js"
    script = f"const L = require({json.dumps(str(logic))}); console.log(JSON.stringify({expr}));"
    out = subprocess.run([NODE or "node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_cap_per_company_keeps_order_and_counts_hidden() -> None:
    jobs = [{"company": c} for c in ["Agência A", "agencia a", "B", "Agência A", "AGENCIA A", "B"]]
    result = run_logic(
        f"(() => {{ const r = L.capPerCompany({json.dumps(jobs)}, 2);"
        " return [r.shown.map((j) => j.company), [...r.hidden]]; })()"
    )
    assert result == [["Agência A", "agencia a", "B", "B"], [["agencia a", 2]]]


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_cap_off_and_expanded_company_show_everything() -> None:
    jobs = [{"company": "A"}] * 5
    assert run_logic(f"L.capPerCompany({json.dumps(jobs)}, 0).shown.length") == 5
    assert run_logic(f"L.capPerCompany({json.dumps(jobs)}, 2, new Set(['a'])).shown.length") == 5


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_redundant_chart_is_hidden_when_filter_fixes_it() -> None:
    jobs = [
        {"workplace": "remote", "contract": "clt"},
        {"workplace": "remote", "contract": "pj"},
    ]
    picked = "{workplace: new Set(['remote']), contract: new Set()}"
    assert run_logic(f"[...L.redundantCharts({picked}, {json.dumps(jobs)})]") == ["workplace"]
    none = "{workplace: new Set(), contract: new Set()}"
    mixed = [*jobs, {"workplace": "hybrid", "contract": "unknown"}]
    assert run_logic(f"[...L.redundantCharts({none}, {json.dumps(mixed)})]") == []


# ---------------------------------------------------------------- #3 AI
def test_no_provider_without_keys_and_ai_off() -> None:
    assert providers_from_env({}) == []
    assert providers_from_env({"GITHUB_TOKEN": "t", "RADAR_AI": "off"}) == []
    names = [p.name for p in providers_from_env({"GITHUB_TOKEN": "t", "DEEPSEEK_API_KEY": "k"})]
    assert names == ["github-models", "deepseek"]


def test_parse_answer_validates_and_maps_aliases() -> None:
    content = json.dumps(
        {
            "jobs": [
                {"id": "a", "contract": "PJ", "level": "pleno", "area": "sre",
                 "workplace": "remoto", "english": "sim", "origin": "brasil",
                 "techs": ["python", "Postgres", "bogus-tech"]},
                {"id": "zzz", "contract": "clt"},
                {"id": "b", "contract": "weird"},
            ]
        }
    )  # fmt: skip
    out = parse_answer("```json\n" + content + "\n```", ["a", "b"])
    assert set(out) == {"a", "b"}
    a = out["a"].fields()
    assert a["contract"] == "pj" and a["level"] == "mid" and a["area"] == "devops"
    assert a["workplace"] == "remote" and a["english"] == "yes" and a["origin"] == "br"
    assert a["techs"] == ["PostgreSQL", "Python"]
    assert out["b"].contract == Contract.UNKNOWN


def test_structured_source_field_beats_ai_and_unknown_never_wins() -> None:
    job = normalize(
        raw("programathor", "Dev Python", "Acme", contract_hint="CLT", workplace_hint="remote"),
        TODAY,
    )
    assert job is not None and job.contract == Contract.CLT
    every = frozenset({"contract", "workplace", "level", "area", "techs"})
    apply_ai(job, {"contract": "pj", "workplace": "unknown", "level": "senior"}, "m", every)
    assert job.contract == Contract.CLT  # the board states it
    assert job.workplace == Workplace.REMOTE
    assert job.level == Level.SENIOR
    assert job.classified_by == "ai:m"


def test_ai_only_fills_allowed_fields_the_rules_left_unknown() -> None:
    job = normalize(
        raw("vagas123", "Desenvolvedor Backend Pleno", "Acme", description="Python"), TODAY
    )
    assert job is not None and job.level == Level.MID and job.area == "backend"
    answer = {"level": "senior", "area": "data", "origin": "br", "contract": "pj", "techs": ["Go"]}
    apply_ai(job, answer, "m")  # default fields: area and origin only
    assert job.level == Level.MID and job.area == "backend"  # rule answers stay
    assert job.origin == "br"  # was unknown, allowed
    assert job.contract == Contract.UNKNOWN  # not allowed by default (eval/report.md)
    assert job.techs == ["Python"]
    assert ai_fields({"RADAR_AI_FIELDS": "all"}) >= {"contract", "techs"}
    assert ai_fields({"RADAR_AI_FIELDS": "contract, level"}) == {"contract", "level"}


def test_classify_jobs_uses_cache_and_survives_a_dead_provider(tmp_path: Path) -> None:
    r = raw("vagas123", "Desenvolvedor Pleno", "Acme", description="Vaga PJ, remoto. Python.")
    job = normalize(r, TODAY)
    assert job is not None
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        body = json.loads(request.content)
        ids = [j["id"] for j in json.loads(body["messages"][1]["content"])["jobs"]]
        answer = {"jobs": [{"id": i, "contract": "pj", "techs": ["Python"]} for i in ids]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    env = {
        "RADAR_LLM_BASE_URL": "http://llm.test/v1",
        "RADAR_LLM_MODEL": "m",
        "RADAR_AI_RPM": "600",
    }
    cache = tmp_path / "ai-cache.json"

    async def go(transport: httpx.MockTransport) -> object:
        async with httpx.AsyncClient(transport=transport) as client:
            return await classify_jobs([job], lambda _j: r, cache, env=env, client=client)

    stats = asyncio.run(go(httpx.MockTransport(handler)))
    assert stats.classified == 1 and len(calls) == 1  # type: ignore[attr-defined]
    assert job.contract == Contract.PJ

    # second run: same text, answer comes from the cache, the provider is not called
    job2 = normalize(r, TODAY)
    assert job2 is not None
    stats2 = asyncio.run(go(httpx.MockTransport(handler)))
    assert len(calls) == 1 and stats2.cached == 1  # type: ignore[attr-defined]

    # a retired endpoint answering 200 "OK" in plain text leaves the rules in place
    cache.unlink()
    job3 = normalize(r, TODAY)
    assert job3 is not None

    async def dead() -> object:
        transport = httpx.MockTransport(lambda _req: httpx.Response(200, text="OK"))
        async with httpx.AsyncClient(transport=transport) as client:
            return await classify_jobs([job3], lambda _j: r, cache, env=env, client=client)

    stats3 = asyncio.run(dead())
    assert stats3.status == "unavailable"  # type: ignore[attr-defined]
    assert "not an API answer" in stats3.note  # type: ignore[attr-defined]
    assert job3.contract == Contract.PJ  # from the rules ("Vaga PJ")


def test_payload_carries_board_fields_and_a_short_excerpt() -> None:
    long_text = "Sobre nós\n" + "texto " * 2000 + "\nRequisitos\n- Python\n- Inglês avançado"
    p = job_payload("x", raw("lever", "Dev", "Acme", description=long_text, contract_hint="CLT"))
    assert p["board_fields"] == {"contract": "CLT"}
    assert len(p["text"]) <= 1500
    assert "- Python" in p["text"]


def test_github_models_provider_defaults() -> None:
    (p,) = providers_from_env({"GITHUB_TOKEN": "t"})
    assert isinstance(p, Provider)
    assert p.url.startswith("https://models.github.ai/")
    assert p.model == "openai/gpt-4.1-mini"


# ---------------------------------------------------------------- eval
def test_score_per_field_and_techs_f1() -> None:
    gold: list[dict[str, Any]] = [
        {"id": "1", "contract": "clt", "level": "senior", "area": "backend", "workplace": "remote",
         "english": "no", "origin": "br", "techs": ["Python", "SQL"]},
        {"id": "2", "contract": "unknown", "level": "mid", "area": "data", "workplace": "hybrid",
         "english": "yes", "origin": "foreign", "techs": []},
        {"id": "3", "dev": False, "contract": "clt", "level": "mid", "area": "qa",
         "workplace": "onsite", "english": "no", "origin": "br", "techs": []},
    ]  # fmt: skip
    pred: dict[str, dict[str, Any]] = {
        "1": {"contract": "clt", "level": "unknown", "area": "backend", "workplace": "remote",
              "english": "unknown", "origin": "br", "techs": ["Python", "Java"]},
        "2": {"contract": "unknown", "level": "mid", "area": "data", "workplace": "remote",
              "english": "yes", "origin": "br", "techs": []},
        "3": {"contract": "pj"},
    }  # fmt: skip
    s = score(gold, pred)
    assert s["n"] == 2  # the non-dev entry is left out
    assert s["accuracy"]["contract"] == 1.0
    assert s["accuracy"]["level"] == 0.5
    assert s["accuracy"]["english"] == 1.0  # "unknown" counts as "not asked"
    assert s["accuracy"]["workplace"] == 0.5
    assert s["techs"] == {"precision": 0.5, "recall": 0.5, "f1": 0.5, "exact": 0.5}
    assert s["unknown_share"]["level"] == 0.5
    assert s["coverage"]["level"] == 0.5 and s["coverage"]["contract"] == 0.5


def test_gold_file_is_well_formed() -> None:
    lines = (ROOT / "eval" / "gold.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    assert 150 <= len(rows) <= 250
    assert len({r["id"] for r in rows}) == len(rows)
    allowed = {"id", "url", "source", "dev", "brazil_eligible", "contract", "level", "area",
               "workplace", "english", "origin", "techs"}  # fmt: skip
    for r in rows:
        assert set(r) == allowed  # ids, urls and fields only: never the posting text
        assert r["url"].startswith("http")


def test_eval_columns_share_the_same_jobs_and_ignore_radar_ai_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: the old report measured rules on 190 jobs and rules + AI on 182, and a
    RADAR_AI_FIELDS=all left in the shell let the AI overwrite the contract."""
    import gzip

    from radar.ai import text_hash
    from radar.evaluation import run_eval
    from radar.normalize import job_key

    raws = [
        raw("lever", "Dev Backend", "Acme", description="Contrato CLT. Remoto. Python."),
        raw("lever", "Dev Frontend", "Beta", description="Contrato CLT. Remoto. React."),
    ]
    gold: list[dict[str, Any]] = []
    items: dict[str, Any] = {}
    for r in raws:
        gid = job_key(r.company, r.title)
        gold.append(
            {
                "id": gid,
                "contract": "clt",
                "level": "unknown",
                "area": "backend",
                "workplace": "remote",
                "english": "no",
                "origin": "br",
                "techs": [],
            }
        )
        items[gid] = {"h": text_hash(r), "m": "m", "f": {"contract": "pj", "area": "backend"}}
    del items[gold[1]["id"]]  # the AI answered only one job
    (tmp_path / "eval").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "eval" / "gold.jsonl").write_text(
        "\n".join(json.dumps(g) for g in gold), encoding="utf-8"
    )
    dump = tmp_path / "raw.jsonl.gz"
    with gzip.open(dump, "wt", encoding="utf-8") as fh:
        fh.write("\n".join(r.model_dump_json() for r in raws))
    (tmp_path / "data" / "ai-eval-cache.json").write_text(
        json.dumps({"items": items}), encoding="utf-8"
    )
    monkeypatch.setenv("RADAR_AI_FIELDS", "all")
    for k in ("GITHUB_TOKEN", "RADAR_LLM_BASE_URL", "DEEPSEEK_API_KEY", "RADAR_AI"):
        monkeypatch.delenv(k, raising=False)
    s = run_eval(tmp_path, raw_path=dump, today=TODAY)
    assert s["rules"]["n"] == 2
    assert s["rules_same"]["n"] == s["ai"]["n"] == s["ai_alone"]["n"] == 1
    assert s["ai"]["accuracy"]["contract"] == s["rules_same"]["accuracy"]["contract"] == 1.0
    assert s["ai_alone"]["accuracy"]["contract"] == 0.0
    assert s["ai"]["coverage"]["contract"] == 1.0
    report = (tmp_path / "eval" / "report.md").read_text(encoding="utf-8")
    assert "cobertura" in report and "mesmas vagas" in report
