from datetime import date

import pytest

from radar.classify import (
    classify_area,
    classify_contract,
    classify_english,
    classify_level,
    classify_workplace,
    extract_techs,
    is_dev_job,
    location_is_brazil_eligible,
)
from radar.models import Area, Contract, Level, Tri, Workplace
from radar.sources.base import parse_date, strip_html


@pytest.mark.parametrize("text", ["Node", "NodeJS", "Node.js", "node js backend"])
def test_node_synonyms(text: str) -> None:
    assert "Node.js" in extract_techs(text)


def test_java_is_not_javascript() -> None:
    assert extract_techs("Desenvolvedor JavaScript") == ["JavaScript"]
    assert extract_techs("Desenvolvedor Java Spring Boot") == ["Java", "Spring"]


def test_symbols_and_short_names() -> None:
    techs = extract_techs("Experiência com C#, .NET Core, C++ e Golang; React Native e ReactJS")
    for t in ["C#", ".NET", "C++", "Go", "React Native", "React"]:
        assert t in techs


def test_go_word_is_not_golang() -> None:
    assert "Go" not in extract_techs("We go above and beyond to ship")


def test_tags_are_mapped() -> None:
    assert extract_techs(tags=["nodejs", "golang", "k8s"]) == ["Go", "Kubernetes", "Node.js"]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Desenvolvedor(a) Back-end Pleno", True),
        ("Pessoa Engenheira de Software Sênior", True),
        ("Senior Software Engineer, Payments", True),
        ("SRE Pleno", True),
        ("Analista de Dados Jr", True),
        ("Engenheiro Civil", False),
        ("Sales Engineer", False),
        ("Solutions Engineer - LATAM", False),
        ("Product Manager - Mobile Experience", False),
        ("Desenvolvedor de Negócios", False),
        ("Recepcionista de Clínica", False),
    ],
)
def test_is_dev_job(title: str, expected: bool) -> None:
    assert is_dev_job(title) is expected


@pytest.mark.parametrize(
    ("title", "hint", "expected"),
    [
        ("Desenvolvedor Python Sênior", "", Level.SENIOR),
        ("Dev Front-end Pleno", "", Level.MID),
        ("Estágio em Desenvolvimento", "", Level.INTERN),
        ("Software Engineer II", "", Level.MID),
        ("Staff Engineer", "", Level.LEAD),
        ("Desenvolvedor Java", "", Level.UNKNOWN),
        ("Backend Engineer", "Mid-level", Level.MID),
        ("Backend Engineer", "", Level.UNKNOWN),
        ("Backend Engineer", "mid", Level.MID),
    ],
)
def test_level(title: str, hint: str, expected: Level) -> None:
    assert classify_level(title, hint) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Desenvolvedor Full Stack", Area.FULLSTACK),
        ("Desenvolvedor Back-End Senior (AI Engineer)", Area.BACKEND),
        ("Engenheiro de Dados", Area.DATA),
        ("Machine Learning Engineer", Area.AI_ML),
        ("Desenvolvedor Flutter", Area.MOBILE),
        ("Analista de QA", Area.QA),
        ("DevOps Engineer", Area.DEVOPS),
        ("Desenvolvedor React", Area.FRONTEND),
        ("Desenvolvedor Java", Area.BACKEND),
        ("Software Engineer", Area.UNKNOWN),
    ],
)
def test_area(title: str, expected: Area) -> None:
    assert classify_area(title) == expected


def test_workplace_label_and_text_override() -> None:
    assert classify_workplace("remote") == Workplace.REMOTE
    assert classify_workplace("Híbrido") == Workplace.HYBRID
    assert classify_workplace("on-site") == Workplace.ONSITE
    assert classify_workplace("") == Workplace.UNKNOWN
    # board says remote, text says hybrid: trust the text
    text = "Atuar em modelo híbrido, com rituais de time bem estruturados."
    assert classify_workplace("remote", text) == Workplace.HYBRID


def test_contract() -> None:
    assert classify_contract("vacancy_legal_entity") == Contract.PJ
    assert classify_contract("pj") == Contract.PJ
    assert classify_contract("CLT") == Contract.CLT
    assert classify_contract("CLT ou PJ") == Contract.UNKNOWN
    assert classify_contract("Contractor") == Contract.CONTRACTOR
    assert classify_contract("", "We hire as an independent contractor.") == Contract.CONTRACTOR
    # "contract" in the text alone (e.g. smart contracts) is not enough
    assert classify_contract("", "Write smart contract code") == Contract.UNKNOWN
    assert classify_contract("", "", "Estágio em TI") == Contract.INTERNSHIP


def test_english() -> None:
    assert classify_english("", "Requisitos: inglês avançado para reuniões") == Tri.YES
    assert classify_english("", "Inglês será um diferencial") == Tri.NO
    english_text = " ".join(["We are looking for an engineer who will work with our team."] * 6)
    assert classify_english("", english_text) == Tri.YES
    assert classify_english("", "") == Tri.UNKNOWN


@pytest.mark.parametrize(
    ("location", "ok"),
    [
        ("Remote - Brazil", True),
        ("São Paulo, SP, BR", True),
        ("LATAM", True),
        ("NAMER and LatAm", True),
        ("Home Based - Americas; Home based - EMEA", True),
        ("Worldwide", True),
        ("Remote, Global", True),
        ("Remote (US only)", False),
        ("Ukraine Anywhere", False),
        ("Europe, EMEA, Germany", False),
        ("", False),
    ],
)
def test_brazil_eligibility(location: str, ok: bool) -> None:
    assert location_is_brazil_eligible(location) is ok


def test_parse_date_formats() -> None:
    assert parse_date("2026-11-27T20:36:39.071Z") == date(2026, 11, 27)
    assert parse_date("19/11/2026 15:39:36") == date(2026, 11, 19)
    assert parse_date(1795631195) == date(2026, 11, 25)
    assert parse_date(1795631195000) == date(2026, 11, 25)
    assert parse_date("") is None


def test_strip_html() -> None:
    assert strip_html("<p>Olá&nbsp;<b>mundo</b></p>") == "Olá mundo"
