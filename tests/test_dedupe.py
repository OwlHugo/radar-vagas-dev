"""Duplicate detection, with cases taken from the real run of 2026-11-29."""

from __future__ import annotations

from datetime import date

import pytest

from radar.dedupe import dedupe, same_opening
from radar.models import RawJob
from radar.normalize import Job, normalize

TODAY = date(2026, 11, 29)


def job(source: str, title: str, company: str, url: str | None = None, **kw: object) -> Job:
    raw = RawJob(
        source=source,
        source_id=url or f"{source}:{title}",
        url=url or f"https://example.test/{source}/{abs(hash((title, company)))}",
        title=title,
        company=company,
        brazil_eligible=True,
        **kw,
    )
    out = normalize(raw, TODAY)
    assert out is not None, title
    return out


# (source A, title A, company A), (source B, title B, company B) — same opening, seen live
REAL_DUPLICATES = [
    (
        ("vagas123", "Desenvolvedor(a) Front-end Angular SR", "Grupo SysMap"),
        ("himalayas", "Desenvolvedor(a) Front-end Angular SR", "Grupo SysMap"),
    ),
    (
        (
            "lever",
            "[Job - 32602] Senior Martech (Adobe Experience Platform) Developer, Brazil",
            "CI&T",
        ),
        (
            "himalayas",
            "[Job - 32602] Senior Martech (Adobe Experience Platform) Developer, Brazil",
            "CI&T",
        ),
    ),
    (
        ("vagas123", "Senior Data Engineer", "bees"),
        ("greenhouse", "Senior Data Engineer", "BEES"),
    ),
    (
        ("vagas123", "Senior Software Engineer, Product", "brex"),
        ("greenhouse", "Senior Software Engineer, Product", "Brex"),
    ),
    (
        ("vagas123", "Analista Desenvolvedor Frontend Sênior", "Deal Group"),
        ("inhire", "Analista Desenvolvedor Frontend Sênior", "Deal Group"),
    ),
    (
        ("vagas123", "Software Engineer II, Identity and Access Management", "brex"),
        ("greenhouse", "Software Engineer II, Identity and Access Management", "Brex"),
    ),
    (
        (
            "himalayas",
            "Software Architect (AWS, NodeJS) - Latin America, Remote",
            "Bluelight Consulting",
        ),
        (
            "himalayas",
            "Software Architect (AWS, NodeJS) - Remote, Latin America",
            "Bluelight Consulting",
        ),
    ),
    (
        ("vagas123", "Senior Data Engineer - Real Estate - Brazil", "Truelogic"),
        ("ashby", "Senior Data Engineer - Real Estate", "Truelogic"),
    ),
    (
        ("vagas123", "Machine Learning Development Intern", "HP"),
        ("vagas123", "Machine Learning Development Intern", "HP"),
    ),
]

# look alike, but are different openings (also seen live)
REAL_DIFFERENT = [
    (
        ("greenhouse", "Machine Learning Engineer, CX Intelligence", "Coinbase"),
        ("greenhouse", "Senior Machine Learning Engineer, CX Intelligence", "Coinbase"),
    ),
    (
        ("himalayas", "Forward Deployed Engineer (PCS932)", "Hire Overseas"),
        ("himalayas", "Forward Deployed Engineer (PCS847)", "Hire Overseas"),
    ),
    (
        (
            "vagas123",
            "[ job - 32719] Senior Fullstack Developer ( Java + Angular ), Brazil",
            "ciandt",
        ),
        (
            "vagas123",
            "[ job - 32032] Senior Fullstack Developer ( Java + Angular ), Brazil",
            "ciandt",
        ),
    ),
    (
        ("vagas123", "Desenvolvedor React Sênior", "Framework"),
        ("vagas123", "Desenvolvedor(a) Java - Sênior", "Framework"),
    ),
    (
        ("greenhouse", "Senior Software Engineer", "QuintoAndar"),
        ("greenhouse", "Senior Software Engineer - Endpoint Security", "QuintoAndar"),
    ),
    (
        ("greenhouse", "Senior Data Engineer", "Stone"),
        ("greenhouse", "Senior Data Engineer", "Nubank"),
    ),
]


@pytest.mark.parametrize(("a", "b"), REAL_DUPLICATES)
def test_real_duplicates_merge(a: tuple[str, str, str], b: tuple[str, str, str]) -> None:
    out = dedupe([job(*a), job(*b)])
    assert len(out) == 1
    assert sorted(out[0].sources) == sorted({a[0], b[0]})


@pytest.mark.parametrize(("a", "b"), REAL_DIFFERENT)
def test_real_lookalikes_stay_apart(a: tuple[str, str, str], b: tuple[str, str, str]) -> None:
    assert len(dedupe([job(*a), job(*b)])) == 2


def test_merge_keeps_employer_url_and_all_source_urls() -> None:
    agg = job("vagas123", "Senior Data Engineer", "bees", url="https://agg.test/1")
    ats = job("greenhouse", "Senior Data Engineer", "BEES", url="https://ats.test/1")
    (merged,) = dedupe([agg, ats])
    assert merged.url == "https://ats.test/1"  # employer ATS wins
    assert merged.urls == {"greenhouse": "https://ats.test/1", "vagas123": "https://agg.test/1"}


def test_merge_fills_unknown_fields_from_other_sources() -> None:
    a = job("greenhouse", "Backend Engineer", "Acme", workplace_hint="")
    b = job(
        "vagas123",
        "Backend Engineer",
        "Acme",
        workplace_hint="remote",
        contract_hint="clt",
        salary_min=9000,
        salary_currency="BRL",
        salary_period="month",
    )
    (merged,) = dedupe([a, b])
    assert merged.workplace.value == "remote"
    assert merged.contract.value == "clt"
    assert merged.salary_min == 9000


def test_same_url_is_always_a_duplicate() -> None:
    a = job("github", "Dev Backend", "Acme", url="https://x.test/1")
    b = job("github", "Back-end developer", "Acme Corp", url="https://x.test/1/")
    assert len(dedupe([a, b])) == 1


def test_same_opening_direct() -> None:
    a = job("lever", "Desenvolvedor(a) Back-end Pleno", "Acme")
    b = job("vagas123", "Pessoa Desenvolvedora Back-end Pleno", "ACME LTDA")
    assert same_opening(a, b)


def test_ids_are_unique_even_when_kept_apart() -> None:
    a = job("himalayas", "ML Engineer, Remote- Contract", "Xperteez", level_hint="senior")
    b = job(
        "himalayas",
        "ML Engineer, Remote- Contract",
        "Xperteez",
        level_hint="mid",
        url="https://example.test/other",
    )
    out = dedupe([a, b])
    assert len(out) == 2
    assert len({j.id for j in out}) == 2
