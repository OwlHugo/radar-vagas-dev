"""Phase 2 quality fixes: unknown contract (#4), required techs only (#6), clean titles (#8)."""

from __future__ import annotations

import pytest

from radar.classify import (
    classify_contract,
    clean_title,
    extract_required_techs,
    requirements_text,
)
from radar.models import Contract
from radar.sources.base import strip_html


# ---------------------------------------------------------------- #4 contract
@pytest.mark.parametrize(
    ("hint", "text", "employer_br", "expected"),
    [
        ("Efetivo", "", False, Contract.CLT),
        ("Pessoa Jurídica", "", False, Contract.PJ),
        ("CLT PJ", "", False, Contract.UNKNOWN),  # both offered: no single answer
        ("", "Contratação: PJ, valor por hora.", False, Contract.PJ),
        ("", "Regime CLT com benefícios.", False, Contract.CLT),
        ("", "Contrato CLT ou PJ, a combinar.", False, Contract.UNKNOWN),
        ("Contractor", "", False, Contract.CONTRACTOR),
        ("", "This is a 6-month contract role, paid in USD.", False, Contract.CONTRACTOR),
        ("Full-time", "", True, Contract.CLT),  # a Brazilian company's own board
        ("Full-time", "", False, Contract.UNKNOWN),  # a foreign company's "full-time"
        ("", "Vaga de estágio", False, Contract.UNKNOWN),
    ],
)
def test_contract_sources(hint: str, text: str, employer_br: bool, expected: Contract) -> None:
    assert classify_contract(hint, text, "Dev", employer_br=employer_br) == expected


# ---------------------------------------------------------------- #6 required techs
POSTING = """Sobre nós
Nossa stack: Ruby, Elixir, Kubernetes e Kafka.
Requisitos
- Experiência com Python e Django.
- AWS e GCP (diferencial)
- Conhecimento em Go. Node.js ou Rust são diferenciais;
- PostgreSQL. São diferenciais para essa vaga: Redis e Terraform
- (a list after "São diferenciais:" is nice-to-have too) Java
Diferenciais
- React
Benefícios
- Vale refeição, Gympass
"""


def test_required_techs_skip_about_us_benefits_and_nice_to_have() -> None:
    techs = extract_required_techs("Backend Developer", POSTING)
    assert techs == ["Django", "Go", "PostgreSQL", "Python"]


def test_title_techs_count_even_without_requirements() -> None:
    assert extract_required_techs("Dev Java Pleno", "Sobre nós\nUsamos Ruby.") == ["Java"]


@pytest.mark.parametrize(
    "header",
    [
        "YOU WILL BE A GREAT FIT IF YOU...",
        "Quem buscamos?",
        "Habilidades mandatórias:",
        "Conhecimento Técnico Mínimo",
        "What you'll need",
    ],
)
def test_requirement_headers(header: str) -> None:
    assert requirements_text(f"Intro\n{header}\n- Python\n") == "- Python"


@pytest.mark.parametrize(
    "header",
    [
        "YOU WILL BE AN EXCEPTIONAL FIT IF YOU ALSO...",
        "You will stand out if:",
        "Vai ser incrível se você souber ou tiver vontade de aprender:",
        "Conta pontos:",
        "Bonus Points For:",
        "Desejáveis:",
    ],
)
def test_nice_to_have_headers(header: str) -> None:
    text = f"Requirements\n- Python\n{header}\n- Rust\n"
    assert requirements_text(text) == "- Python"


def test_deveria_is_not_a_requirements_header() -> None:
    text = "Você deveria fazer parte do time\nTexto sobre a empresa com Java.\nRequisitos\n- SQL"
    assert requirements_text(text) == "- SQL"


def test_html_list_headers_are_lines() -> None:
    body = "<h3>Minimum qualifications:</h3><ul><li>Python</li></ul><h3>Preferred:</h3>"
    assert strip_html(body).splitlines()[:2] == ["Minimum qualifications:", "Python"]


# ---------------------------------------------------------------- #8 titles
@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("12952884 -PESSOA DESENVOLVEDORA BACKEND", "Pessoa Desenvolvedora Backend"),
        ("🚀 Dev Python Sênior 🔥", "Dev Python Sênior"),
        ("[Job 32400] Tech Lead AI Engineer", "Tech Lead AI Engineer"),
        ("JR-227337 Data Engineer Lead", "Data Engineer Lead"),
        ("Analista de Sistemas (SPS0002416)", "Analista de Sistemas (SPS0002416)"),
        ("DESENVOLVEDOR JAVA SR", "Desenvolvedor Java SR"),
        ("Engenheiro de Dados - 2025", "Engenheiro de Dados - 2025"),
        ("Backend Engineer (Go)", "Backend Engineer (Go)"),
    ],
)
def test_clean_title(raw: str, clean: str) -> None:
    assert clean_title(raw) == clean


def test_work_model_stated_in_text_when_the_board_has_no_label() -> None:
    from radar.classify import classify_workplace

    assert classify_workplace("", "Modelo de trabalho: Híbrido, 3 dias presenciais.") == "hybrid"
    assert classify_workplace("", "Atuação: 100% PRESENCIAL EM RECIFE/PE") == "onsite"
    assert classify_workplace("", "We are a fully remote, distributed team.") == "remote"
    # a perk is not the work model
    assert classify_workplace("", "Up to four weeks per year of fully remote work!") == "unknown"
    # a board label still wins over the text
    assert classify_workplace("remote", "Disponibilidade para trabalho presencial") == "remote"
